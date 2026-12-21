# Ingest pipeline

The worker runs `ingest_file` for every uploaded PDF version (`sqa_papers/ingest/`).

1. **PDFium** ([PDF engine](#pdf-engine)) — page count, page sizes, text-layer check.
2. **GROBID** (`processFulltextDocument`, `segmentSentences=1`,
   `teiCoordinates=s,head,ref,biblStruct,figure,formula`, consolidation **off** so nothing
   is sent to Crossref) — header metadata, abstract, section heads, sentences with
   coordinates, bibliography, in-text citation callouts (`cites` links). If GROBID cannot be asked,
   the job retries before the analysis goes on without it ([When GROBID is unreachable](#when-grobid-is-unreachable));
   a paper analysed without it is [partial](#a-partial-analysis) and says so.
3. **Docling** (standard CPU pipeline; optional extra `ingest`) — section tree, figures and
   tables with boxes and captions, table cells (TableFormer), formulas as LaTeX, OCR for
   pages without a text layer. Without Docling the pipeline runs on GROBID + PDFium only; without GROBID too, the text layer
   gives paragraphs and located sentences (`ingest/textlayer.py`).
4. **Align** — GROBID sentences and Docling items are merged by page and box overlap into
   one item list with the keys of the [data model](./data-model). Where both find the same
   figure or table, Docling's box replaces GROBID's.
5. **Index** — section-aware chunks (~1500 characters) with `tsvector`; embeddings if
   `EMBED_MODEL` is set (see [Embeddings](#embeddings)).
6. **Figure descriptions** (optional, `LLM_VISION_MODEL`) — stored in the figure's `data`,
   never in place of extracted text.

## PDF engine

Every PDF the backend reads goes through `sqa_papers/pdf.py` (PDFium via pypdfium2; why this engine:
[Licensing](./licensing#pdf-engine)).

- **Frame.** Positions are PDF points on the page as shown — crop box and page rotation applied,
  top-left origin — the frame of pdf.js and of every locator. Crops (`Page.png`) take boxes in the
  same frame. PDFium reports boxes bottom-up in unrotated page space; `_viewer` maps them.
- **One lock.** PDFium is not thread-safe, not even across documents: every `open_pdf`/`open_pdfs`
  holds one process-wide lock for as long as the documents are open (Docling's own PDFium lock when
  Docling is installed, so the worker never runs both at once). Keep the `with` blocks short.
- **Characters, lines, words.** `Page.chars()` reads each character with its loose box (the font's
  bounds, so a box's bottom sits a fixed descent below the baseline — what the
  [layout check](./compile#position-builds-exact-pdf-marks) compares). A line ends at PDFium's line
  break and where the next character does not continue it (its middle outside the line's height,
  or it ends left of where the previous character began): after a hyphen PDFium found at a line
  end it writes no break, and it reports that hyphen as code 0x02 (U+FFFE in its text).
- **Search.** `Chars.find` compares a search key — no whitespace, no hyphens (hard, soft,
  line-end), ligatures spelled out — and returns one box per line. PDFium's own search misses
  sentences across hyphenated line ends; this one does not.
- **Paragraphs** (only for the text-layer fallback): consecutive lines in reading order form a
  paragraph while the next starts at most 0.6 line heights below the last and overlaps it
  horizontally.

## Embeddings

`ingest/embed.py` sends the chunks in batches of 32 to the llm-proxy's `/v1/embeddings`. One bad
input must not cost the whole paper its vectors, so failures are sorted by what helps:

- **Transient** (timeout, connection error, 408, 429, 5xx): up to 3 retries with exponential
  backoff (1, 2, 4 s); a `Retry-After` header wins, capped at 60 s.
- **Refused** (any other 4xx, a malformed answer, an empty or non-finite vector): the batch is
  split in halves until the refused inputs are isolated. Each of those is cleaned (NFKC, control,
  NUL and invisible characters removed, whitespace collapsed, cut to `EMBED_MAX_CHARS`, default
  2000 ≈ 500 tokens) and tried once more; if that fails too, the chunk stays without vector.
- **Fatal** (401/403) or a service still down after the retries: the run stops; the remaining
  chunks stay without vector. The paper becomes ready either way.

Every vector that worked is stored. The outcome lands in `papers.metadata.ingest.embedding` as
`{embedded, total, failed: [chunk positions, at most 50], retries?, stopped?}`, a missing vector
adds a warning, and the reader's *Processing* tab shows “n of N passages searchable”. Search
still finds the chunks without vector: the dense arm only ranks chunks that have one, the
keyword arms cover all (`access/search.py`). Error messages keep only the HTTP status, since a
response body may echo paper text.

### Interactive turns first

Embeddings, figure descriptions and queued `verify_claim` jobs run in the worker and share the
llm-proxy with the chat. Before each of their model requests they call
`llm_priority.yield_to_turns()`: while a chat turn streams they wait (polling once a second) for
at most `LLM_BACKGROUND_MAX_WAIT` (300 s) per request, then proceed (and the following requests
go as one 60 s burst), so ingest is slowed but never stalled. The worker also runs due jobs of the
model it used last before jobs of another model ([model calls and switches](./llm-calls)). The
chat's side is described in the [architecture](./architecture#built-in-chat).

## Coordinates

Docling boxes declare their origin (often bottom-left); GROBID reports `page,x,y,w,h`
top-left. Everything is normalised to **PDF points, top-left origin, 1-based page** before
storing. A sentence spanning lines has several rectangles. Figure and table images are
not stored: they are rendered on demand from the box at 150 dpi and cached under
`DATA_DIR/crops`.

**What Postgres cannot hold is taken out of the text** (`ingest.store.pg_safe`, guard
`test_ingest_text_postgres_cannot_store_never_reaches_it.py`). `text` and `jsonb` are UTF-8, so they
hold neither a NUL character nor an unpaired UTF-16 surrogate, and some PDFs' text layers carry both —
a surrogate where a font's encoding maps a glyph to half a pair. Every item label, item text, chunk
text, jsonb payload and header field passes through `pg_safe`, which drops NUL and replaces a lone
surrogate with `U+FFFD`, so it keeps the text's length and an item's offsets still line up. Same rule
as the audit log's `clean_text` ([Agent API](./agent-api)), without its 300-character cap. Left in,
psycopg raises while encoding the statement and the whole ingest job fails, which leaves the paper in
`processing` for good — nothing re-ingests a paper on its own ([Re-analysing a file](#re-analysing-a-file)
does it on request).

Re-running the pipeline replaces the items of that file version in one transaction, and the claim
evidence citing them follows its sentences in that transaction ([below](#re-analysing-a-file)). The sources used, any
warnings and the embedding outcome are stored in `papers.metadata.ingest`; empty paper fields (title, authors, year,
venue, abstract) are filled from the GROBID header, but aliases and `ref`
are changed only by `resolve_metadata`. A DOI or arXiv id in the header (or on the first two pages, read at
upload) is only a suggestion (`papers.metadata.suggested`): it never fills `doi`/`arxiv_id`, never binds the
upload to an existing row and never counts as a confirmed public identifier, so the upload starts
confidential. Template DOIs (`10.1145/nnnnnnn.nnnnnnn`, the acmart sample DOI) are dropped
(`identifiers.is_placeholder_doi`; guard `test_placeholder_dois_in_a_pdf_are_ignored.py`).

**Identical files share their analysis** (ADR 3 §2). Before running the pipeline, `ingest_file` looks
for an analysed file version with the same sha256 (any project) and copies its items, links, chunks and
embeddings to the new version (`sqa_copy_file_analysis`, migration 020; `ingest.handlers.reuse_analysis`).
That reveals nothing: the uploader holds the same bytes. The paper row's metadata is never taken from
the other file's paper: GROBID reads the header off the new file itself (`pipeline.read_header`,
`processHeaderDocument`, about a second) and fills the row's empty fields as after a full run; it is not
asked when none is empty. Unreachable, it is retried [as below](#when-grobid-is-unreachable); on the last
attempt the paper gets its analysis without those fields. Guards:
`test_an_upload_lands_on_the_projects_own_row_and_reuses_only_identical_analysis.py`,
`test_a_paper_with_a_reused_analysis_gets_its_title_from_its_own_pdf.py`.

## The confidential flag at the start

How a paper enters a project decides its `project_papers.confidential` (CLAUDE.md invariants; the flag
itself: [Data model](./data-model#the-confidential-flag)). Afterwards only members flip it.

| How it enters | Starts |
|---|---|
| A member adds it by DOI, arXiv id or title (search, BibTeX import, the references quick fix) | open |
| Anyone uploads a PDF as a new paper (`project_papers.starts_confidential`, the upload rule) | confidential unless the row has a confirmed DOI/arXiv id; ids found in the file are suggestions, so a new upload is confidential |
| An agent token adds it without its PDF (`register_paper`, `POST …/papers`, `import_bibtex`, `assign_citation_key` with an identifier; decision 2026-12-18) | confidential |

**Why agents' papers start confidential.** An agent that registers a paper without its PDF cannot vouch
for the PDF that arrives later: usually a member uploads it, often a licensed publisher copy, and an
open paper would then go to every agent token whole. So such a link carries `awaits_agent_pdf`
(migration 035) while the paper has no PDF, and the first PDF settles it
(`project_papers.settle_awaited_pdf`):

- **The agent uploads it itself** (`upload_paper_pdf` with `paper`, or `POST …/papers/upload` with
  `paper_id` from a token): the upload rule decides, as if the paper had come in one step. With the
  DOI or arXiv id the agent registered it by the paper opens; with only a title it stays confidential.
- **A member uploads it**: it stays confidential until a member flips it (confirmed and audited).
- **A member flips the flag** (either way) before that: the person's decision stands, a later agent
  upload changes nothing.
- **A member adds the same paper again**: nothing changes (the project holds it already); adding is no
  flip.

There is no automatic open-access fetch: a PDF arrives only by an upload (a member's or an agent's). If
one is ever added, the worker is not an agent that vouches for the bytes, so it must leave the flag as
it is (like a member's upload). Existing links kept their flag when the rule came in. Guards:
`test_a_paper_an_agent_adds_without_its_pdf_starts_confidential.py`,
`test_an_agent_that_uploads_the_pdf_itself_gets_the_upload_rule.py`.

## When GROBID is unreachable

GROBID runs before Docling, so retrying costs little. `ingest.grobid` tells two failures apart:

| Failure | Raised as | What the job does |
|---|---|---|
| Connection refused, the server gone mid-request (killed for memory), a connect timeout, `503` (its engine pool is full) | `GrobidUnavailable` | Before the job's last attempt: fails, and the worker retries it with backoff (10 s, 60 s); the paper stays as it is (`processing`, or `ready` in a re-analysis). On the last attempt (`jobs.last_attempt()`): waits up to `GROBID_WAIT` (180 s) for `/api/isalive`, asks once more, then goes on without GROBID |
| An error status (e.g. `500` when pdfalto gives up on a PDF), a read timeout (300 s) | `GrobidFailed` | Goes on without GROBID at once: asking again would not help |

The warning in `papers.metadata.ingest.warnings` says which: `grobid: unreachable: …` or `grobid: failed: …`
(older analyses: `grobid: …`). Operators can alert on the first. Why retry rather than degrade at once: on
cluster4 GROBID was OOM-killed six times in 22 h during an ingest backlog and came back within a minute
each time; every paper it was working on ended up `ready` without references. Guard:
`test_an_unreachable_grobid_is_retried_before_the_paper_degrades.py`.

## A partial analysis

A paper analysed without GROBID is still `ready` (its sentences, Docling's figures, tables and equations
are there), but it has no section structure, parsed references or in-text citations, so related-work
analysis and claims that would cite its bibliography find nothing, for no visible reason. `ingest.gaps`
derives the gap from the sources the analysis recorded (`papers.metadata.ingest.sources` without
`grobid`), so analyses from before the rule are covered and a re-analysis with GROBID clears it:

- project paper rows and the reader's structure carry `missing_layers` (`["sections", "references",
  "citations"]`); the literature list shows a *Partial* pill, the structure panel a notice;
- the agent tools `find_paper`, `paper_status`, `paper_overview` and `list_references` add
  `missing_layers` and a `note` saying what is missing and why, `list_project_papers` the
  `missing_layers`.

`sqa-papers reanalyse --partial [--dry-run]` lists every such paper and queues a re-analysis of each
([Re-analysing a file](#re-analysing-a-file)); `PARTIAL_SQL` is the SQL twin of `missing_layers`. Guard:
`test_a_paper_whose_grobid_run_failed_is_not_presented_as_complete.py`.

## Citations

A marker like "[34]" or "(Smith et al., 2020)" in a paper's text names an entry of its reference list
(ADR 12). GROBID links each bibliographic `<ref>` of a sentence to a `<biblStruct>`; two things come of
it:

- the sentence-level `cites` link in `item_links` (sentence `s:N` → reference `ref:M`), as before;
- one `item_citations` row per marker and reference it names (migration 039): the printed `marker`,
  `start_offset`/`end_offset` in the sentence's text (so a text view can wrap it), and its boxes as a
  `locator` (the TEI asks for `ref` coordinates). A range "[3–5]" GROBID links to several entries gives
  one row per entry. `_Builder._markers` finds each marker in the sentence's normalised text near the
  raw text before it, so "2" as a marker is not taken from "in 2 studies" earlier on.

A `<ref>` without a target, or whose text is not in the sentence, is only counted:
`papers.metadata.ingest.citations = {markers, unresolved}` says how often GROBID linked nothing (mostly
author-year styles). Docling-only (`partial`) papers have neither. `ref:<n>` stays the list position;
the marker keeps the paper's own printed number.

The rows belong to the file version's analysis: they go with its items (`ON DELETE CASCADE`, so a
re-analysis replaces them through `save_analysis`), `sqa_copy_file_analysis` copies them to a
byte-identical file of another project, and the project archive carries them (`item_citations` in
`projects/archive/tables.py`). Item responses carry them: `GET /papers/{id}/items/{key}` for a sentence
and every sentence of the reading text (`/text`) have `citations: [{start, end, marker, ref_key}]`
(`access/items.citations_of`).

**Papers analysed before** get their markers once from the worker job `citations`
(`ingest/citations.py`), queued by migration 039 for the current file of every analysed paper with a
reference list, ten minutes after the upgrade. It runs GROBID's full text again on the stored PDF and
writes only the markers: each marker's sentence by key when its text is the stored one, else by
identical text within its section, its reference by key and text, else by text; what finds neither is
skipped and counted (`metadata.ingest.citations.skipped`). Items, keys, chunks and evidence do not
change. An unreachable GROBID fails the attempt (the worker retries); a paper GROBID cannot read keeps
only its `cites` links.

Guards: `test_a_sentences_citation_markers_keep_their_text_offsets_and_boxes_and_name_their_references.py`,
`test_the_backfill_gives_an_analysed_paper_its_markers_without_changing_its_items_or_evidence.py`.

**Which work a marker means** (`access/references.py`). `GET /api/projects/{id}/papers/{paper}/citations`
(members) gives a paper's markers with their boxes (`markers_of`: sentence, `ref_key`, printed
`marker`, `label` as it reads alone — "[43," of a list is "[43]") and its reference list, each entry
with `match`: the project paper it is, found by DOI, then arXiv id, then normalised title (at least 12
characters) with the year within one or missing (`ProjectPapers`). The match is computed on request
from the project's own papers (one query), not stored as ADR 12 §5 first planned: it cannot go stale
when papers are added or removed, and nothing is looked up outside. The same match is in the agent
tools (`list_references`, `get_reference` → `in_project`). Claim evidence carries the sentence's
markers (`writing/evidence.for_claims`: `citations` beside `text`), so the evidence lists draw pills
without another call. The screens: docs/develop/architecture.md, "Reference cards". Guard:
`test_a_reference_matches_a_project_paper_by_doi_arxiv_or_title_and_nothing_is_sent_outside.py`.

**What a citation backs** (ADR 12 §6, `writing/cited_quotes.py`). `POST …/papers/{paper}/references/
{ref}/quotes` (editors; agent tool `find_cited_quotes`) takes the citing sentence's key and optionally a
claim. The cited work is the project paper the reference matches, else it is added (DOI, arXiv id or
title, like the add flow; only identifiers and titles leave the house). A row in `cited_quote_searches`
records the search: `running` as a `cited_quotes` worker job when the work is analysed, else `waiting`
(`waited`), and the ingest's end (`handlers._analysed`, which also refreshes the bibliographies) wakes
the searches waiting for that paper. The job strips the markers from the sentence, searches the work
with the claim's text plus the sentence (`verify.search_candidates`, 12 candidates) and asks the
verify judge which candidates back it; supported or partly supported passages are the result (best
first). For a claim they become `evidence_proposals` (one row per claim and item; not one already
linked; dismissed ones are kept and never proposed again); linking the item as evidence deletes its
proposal. A search that waited notifies its requester (`quotes.found`, docs/develop/notifications.md),
leading to the claim or to the reader at the best passage. `GET …/quote-searches/{id}` (members,
`get_cited_quotes`) reads a search; agent tokens get passages as addresses, the text through the paper
tools (capped when confidential). Guests can do none of it. Searches are not in a project archive
(they are transient; proposals are, without their search). Guards:
`test_adding_a_cited_work_from_a_claims_evidence_proposes_passages_from_it_for_that_claim.py`,
`test_a_quote_search_for_a_work_without_a_pdf_waits_for_it_and_notifies_the_requester.py`,
`test_agents_can_find_cited_quotes_and_read_a_confidential_target_only_in_capped_excerpts.py`.

## Re-analysing a file

An operator re-analyses a paper's current file to repair a thin analysis — a run while GROBID was
unreachable leaves a paper `ready` without its reference layer, and a fixed extractor may segment
better: `sqa-papers reanalyse <paper id | ref> [--wait]` (`--partial` for every [partial](#a-partial-analysis)
paper), or `POST /api/admin/papers/{paper_id}/reanalyse`
(`require_admin`; `GET /api/admin/papers/reanalyses/{job_id}` for the outcome). Both queue an
`ingest_file` job with `reanalysis: true` (`ingest.reanalysis`); an analysis of that file already queued
or running is answered instead of a second one, and a ref that several projects hold their own row of
is refused with the list of paper ids. The job runs the pipeline even when another project holds the same
bytes (a twin's analysis may be the thin one being repaired), leaves the paper `ready` and readable until
the new items replace the old in one transaction, and a failed run keeps the old analysis
(`paper_files.error` says why). Answers carry ids, states and counts, never a title or text, like the
other admin routes. It is not a project capability: members and agent tokens cannot start it (it costs
GROBID and Docling time and can send verified claims back to `changed`), so it has no row in the
[agent-parity](./agent-parity) table, whose rows are project routes.

**Evidence follows its sentence** (`writing.evidence_follow`, guards
`test_reanalysing_a_file_moves_evidence_to_the_same_sentence.py`,
`test_reanalysis_never_leaves_evidence_pointing_at_another_sentence.py`,
`test_evidence_whose_sentence_a_reanalysis_drops_is_lost_and_its_claim_changed.py`). Item keys are
positional — `s:173` is the 173rd sentence whichever producer (GROBID TEI, the Docling alignment, the
text layer) found it — and the same PDF analysed once with and once without GROBID gave 1729 and 1239
items with a different key set on the deployment. Keys alone would silently cite another sentence after
a re-analysis, with every check still passing. So a paper evidence row stores the text and locator of its
item when it is attached (`claim_evidence.quote`, `locator`; migration 029 backfilled them from the item
each key named, and from the checker's decisive item where a key no longer resolved), and every
replacement of a file's items — a re-analysis, or a twin's analysis copied in — matches the file's
evidence rows to the new items by that text:

| Match | Evidence afterwards | Its claim |
|---|---|---|
| same text (letters and digits compared, so spacing, hyphenation and quote marks do not count) | the item with that text, whatever its key | as before: the review and check fingerprints and a signed group's sign-off move along, nobody verifies the same sentence again |
| similar (`difflib` ratio ≥ 0.9, or a new item that contains the whole quote and is at most twice as long) | that item; quote and locator updated | `changed` since its review |
| none | `state = 'lost'`, key `lost:<old key>` (an address naming no item), pinned to the stored quote and locator | `changed`; the checker answers `cannot_judge` until the evidence is re-attached |

Each new item takes at most one cited sentence; among repeated texts the old key wins, then the nearest
page, then reading order. A lost row whose text comes back in a later analysis is current again (and
its claim verified again when the key is the one that was verified). A git push of the exported claims
file keeps a lost row; nobody can attach a lost address that is not there. The job result counts
`unchanged`, `moved`, `similar`, `restored`, `lost`, `still_lost` and lists each row that did not stay
(claim id, key before and after); `--wait` prints it.

Why a remap and not content-derived keys (`s:<hash of the text>`): it needs no change to the public
item-key contract, and content keys alone would not be enough — a sentence that a new segmentation cut
differently gets a new hash too, so the text match is needed either way.

## Validation

The GROBID parsing was validated against `lfoppiano/grobid:0.8.2` (CRF, CPU) on
“Attention Is All You Need”: 37 s, 392 items (207 sentences with coordinates, 26 sections,
5 figures, 4 tables with cells, 12 equations, 40 references, 58 `cites` and 14 `refers_to`
links). GROBID took the arXiv attribution notice as the title of that paper — metadata
resolution corrects such headers. Docling is not installed in CI; its tests skip.
