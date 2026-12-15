# Ingest pipeline

The worker runs `ingest_file` for every uploaded PDF version (`sqa_papers/ingest/`).

1. **PDFium** ([PDF engine](#pdf-engine)) — page count, page sizes, text-layer check.
2. **GROBID** (`processFulltextDocument`, `segmentSentences=1`,
   `teiCoordinates=s,head,ref,biblStruct,figure,formula`, consolidation **off** so nothing
   is sent to Crossref) — header metadata, abstract, section heads, sentences with
   coordinates, bibliography, in-text citation callouts (`cites` links).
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
`processing` for good — nothing re-ingests a paper on its own.

Re-running the pipeline replaces the items of that file version in one transaction. The sources used, any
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
the other file's paper. Guard: `test_an_upload_lands_on_the_projects_own_row_and_reuses_only_identical_analysis.py`.

## Validation

The GROBID parsing was validated against `lfoppiano/grobid:0.8.2` (CRF, CPU) on
“Attention Is All You Need”: 37 s, 392 items (207 sentences with coordinates, 26 sections,
5 figures, 4 tables with cells, 12 equations, 40 references, 58 `cites` and 14 `refers_to`
links). GROBID took the arXiv attribution notice as the title of that paper — metadata
resolution corrects such headers. Docling is not installed in CI; its tests skip.
