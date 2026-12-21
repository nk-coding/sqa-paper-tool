# ADR 12: Citation markers in analysed papers say which work they mean

Status: accepted (2026-12-21); built (docs/develop/ingest.md, "Citations" and "What a citation
backs"; docs/develop/architecture.md, "Reference cards"; docs/develop/claim-verification.md, "The
checker", secondary citations). §5's match is computed on request, not stored; the quote search's
proposals are their own table (`evidence_proposals`), apart from the checker's single proposal. Proposed
2026-12-20. The choices under "Decided by the user" were made that day, in answer
to "the paper often uses some short thing (e.g. [34]) for a citation; it is very hard to tell which
of the references this is". Where the code lives once built: docs/develop/ingest.md ("Citations")
and docs/develop/architecture.md; user guide: docs/guide/related-work.md and
docs/guide/verifying-claims.md.

## Context

Reading an analysed paper, in the Literature reader or in the Claims area's evidence and sentence
panes, a marker like "[34]" or "(Smith et al., 2020)" points at an entry of the paper's reference
list, and nothing helps you find which. What exists today:

- **Ingest knows the links, at sentence level.** GROBID is asked for `ref` coordinates
  (`ingest/grobid.py`, `TEI_COORDINATES`), and every `<ref type="bibr">` inside a sentence becomes a
  `cites` row in `item_links` (sentence `s:N` → reference `ref:M`, `resolve_refs`). The marker's own
  text and its boxes on the page are dropped; `item_links` has no column for them. Docling-only
  (`partial`) papers have no references and no citations.
- **References are parsed** (`parse_reference`: authors, title, venue, year, DOI, arXiv, raw) and keyed
  `ref:<n>` in list order, with a generated label `[n]` that need not be the paper's own number;
  author-year styles have no label at all.
- **Nothing reads `cites`.** No route, tool, checker prompt or screen uses it. The readers' PDF viewers
  follow a publisher PDF's own link annotations when it has them, and show no card; the citation hover
  card (`editor/pdf/citeHover.ts`) exists only for the manuscript's own PDF and its `.bib`.
- **Matching a reference to a project paper** happens only in the MCP tool `list_references`, by DOI,
  and is not stored. Reference metadata is never looked up outside (consolidation is off, by design).
- *Suggest evidence* (`claim_check.suggest`, `POST /claims/{id}/suggest-evidence`) finds candidate
  passages for a claim on demand and returns them; they are not stored.

## Decided by the user (2026-12-20)

1. **Where markers are resolved**: a **hover card on the marker in every paper PDF** (Literature
   reader, the Claims area's evidence and sentence panes, the phone reader), and **in evidence text**
   (evidence sentences in the Claims area and claim cards, the reader's text view): the marker becomes
   a pill with the same card. Not now: a "cited from" list in the References tab; marker data in
   agent tools beyond what parity requires (§7).
2. **The card offers open or add.** A cited work that is a paper of the project opens in the reader
   (a plain open, at its start). One that is not can be added to Literature from the card, and adding
   it **asks the internal agent to find the passages** in it that back what the citing sentence says.
3. **What the found passages become**: if the card was opened from a claim's evidence, they are
   **evidence proposals for that claim** (accept or dismiss each, as with *Suggest evidence*).
   Otherwise the cited paper's reader opens at the best passage with the others marked.
4. **No PDF yet** (closed access, added by identifier): the search **waits for the PDF**; once someone
   uploads it and the analysis is done it runs, and the person who asked gets a notification.
5. **The claim checker flags secondary citations as a hint**: when an evidence sentence itself cites
   another work ("[34] showed X"), the check result names it; it does not change the verdict.
6. **Existing papers get marker positions from a background re-run**, once; new papers at analysis.
7. **ADR first**, then build.

## Decision

### 1. Markers as data

A new table `item_citations` (one row per marker occurrence, per reference it names):
`sentence_id` → `items`, `ref_id` → `items` (the reference), `marker` (the printed text, "[34]",
"(Smith et al., 2020)"; a range "[3–5]" names each reference it covers), `start`, `end` (character
offsets in the sentence's text, so text views can wrap the marker), `page`, `rects` (PDF points,
top-left origin, as every locator). `_Builder.sentence` keeps the `<ref>`'s text, coordinates and its
offset in the sentence; `resolve_refs` writes both the `cites` link (unchanged) and the rows. The
table is project-owned like the items (ADR 3 §2: copied with the paper's rows), listed in the project
archive's tables (ADR 8), and its rows go with re-analysis like the items'.

### 2. Backfill for papers already analysed

A worker job kind `citations` per paper with GROBID layers: GROBID's full text again on the stored
PDF, then only the citation step. Sentence keys are positional, so the job maps the TEI's sentences
onto the stored ones by key and checks their text; a sentence whose text differs is matched by text
within its section (as evidence follows a sentence through a re-analysis), else its markers are
skipped and counted. Items, keys and evidence do not change. One job per paper, queued once after the
migration, at low priority, budgeted like analysis; a paper GROBID cannot read stays without markers
and its readers fall back to the sentence-level `cites` (pills in text, §4; no PDF hover).

### 3. The reference card

`ReferenceCard` (one component, popover on the desktop, a bottom sheet on the phone): authors, title,
venue, year, DOI / arXiv (links out), the raw entry when parsing was thin, and *Show in the reference
list* (the entry's own locator). Plus, by match (§5):

- *Open*: the project's paper, in the Literature reader at its start (plain open, decided 2).
- *Add to Literature*: the existing add flow with the reference's DOI, else arXiv id, else title
  (only identifiers and titles leave the house, the invariant's lookups). Adding starts the quote
  search (§6).

In the PDF, `PdfPage` hit-tests the markers' boxes as it does item marks (`markKeyAt`): hover shows the
card after the usual delay, a click pins it; text stays selectable. A publisher PDF's own link on the
same spot still follows on click; the card is the hover. Every paper viewer gets it: Literature reader
(`RelatedPaperView`, `ReaderColumn`), the Claims area (`EvidencePane`, `SentencePane` for a paper
sentence), the phone reader (long press opens the sheet).

### 4. Markers in evidence text

Evidence sentences render their markers as pills (`CiteMarker`) from `item_citations` offsets, with the
same card on hover or tap: in the Claims area's evidence list, claim cards (`ClaimRow`), the reader's
text view (`PaperText`) and the item text a hover shows. The data rides along with the item text the
UI already loads (`items` responses gain `citations: [{start, end, marker, ref_key}]`), so no extra
call per sentence; the card's reference is fetched once per paper and cached. Papers without marker
rows but with `cites` links show one pill per cited reference after the sentence.

### 5. Matching references to project papers

On demand when a card or the checker needs it, and stored per reference (`ref_matches`: reference item
→ project paper, how): DOI, then arXiv id, then normalised title plus year. Recomputed when papers are
added or removed (a project event), never sent outside.

### 6. Finding the passages in an added work

`cited_quotes` jobs: `(project, requester, citing sentence, reference, target paper, claim or null)`.
The job waits until the target paper is analysed: with no PDF it stays *waiting for the PDF*
(decided 4) and runs when a PDF is uploaded and analysed. It then runs the *Suggest evidence* search
restricted to the target paper (`verify.search_candidates` on its file) with the citing sentence
(marker stripped) and, with a claim, the claim's statement, and the same judge prompt; at most five
passages.

- From a claim's evidence: stored as **evidence proposals** (`evidence_proposals`: claim, item, score,
  reason, by job, dismissed), shown on the claim's card and in the Claims area under the evidence with
  accept / dismiss; accepting adds the evidence as dragging it would.
- Without a claim: the Literature reader opens the paper at the best passage with the others marked
  (the reader's evidence marks); if the job had to wait, the notification links there.
- The requester gets a notification (ADR 6, in-app bell; mail only by their settings) when a waiting
  job finishes. Model calls are budgeted and audited as *Suggest evidence* is.

### 7. Agents (parity)

Adding a cited work and proposing its passages is a writing capability, so it ships with a tool
(`find_cited_quotes(reference, claim?)`, MCP and REST from `access/tools.py`), its row in the parity
matrix and its guard. `get_reference` gains the stored match. Confidential papers (ADR 10): the card's
reference metadata is visible like other metadata; the passages a job proposes from a confidential
target are excerpts under the existing caps when a token reads them; guests see no cards (they read no
paper content).

### 8. The checker's hint

`claim_check` gives the judge the evidence sentence's resolved markers ("[34] → Smith et al., 2020,
*Title*; in the project: yes/no") and stores them with the result; the check shows "This evidence
cites Smith et al., 2020" with the card. The verdict rules do not change.

## Phases

1. Marker data at ingest and the backfill job (§1, §2); `items` responses carry `citations`.
2. The reference card in every paper PDF and the pills in evidence text (§3, §4); matching (§5).
3. Add from the card with the quote search, proposals and notifications; the agent tool (§6, §7).
4. The checker's hint (§8).

## Guards (tests named as sentences)

- A sentence's citation markers keep their text, offsets and boxes, and name their references.
- The backfill gives an analysed paper its markers without changing its items or evidence.
- Hovering a marker in a paper PDF shows its reference; a publisher link there still follows on click.
- An evidence sentence shows its markers as pills with the same reference card.
- A reference matches a project paper by DOI, arXiv id, or title and year, and nothing is sent outside.
- Adding a cited work from a claim's evidence proposes passages from it for that claim.
- A quote search for a work without a PDF waits for it and notifies the requester when done.
- Agents can find cited quotes (parity), and a confidential target is read only in capped excerpts.
- The checker names the works an evidence sentence cites, without changing its verdict.

## Open points

- **Printed numbers vs list order.** `ref:<n>` stays the list position; the card shows the printed
  marker, so a paper numbering its list differently still resolves through GROBID's link. Worth a
  check on a few real papers in phase 1.
- **Author-year markers** GROBID did not link (`<ref>` without target) get no card; counted per paper
  so we see how often.
- **The PDF window** (manuscript only) is out of scope: it shows the manuscript, not analysed papers.
