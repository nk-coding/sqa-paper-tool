# ADR 9: Every claim marked on Verify's PDF

Status: proposed (2026-12-20). The user chose the placement and the marks that day (below) and
asked for the build to start right after this record; the choices under "Decision" are open to
change until the user accepts it. **Built** (2026-12-20): `components/verify/useDocumentMarks.ts`,
`DocumentLegend.vue`, `SentencePane.vue`; how it looks to people is in docs/guide/verifying-claims.md.
**Revised** (2026-12-20, by the user): the third view became a layer of the PDF view (§1), as the
switch *LaTeX | PDF | Document* read oddly: claims also sit in files that are not LaTeX, and
"Document" and "PDF" showed the same manuscript.

## Context

Verify (docs/guide/verifying-claims.md) walks the claims one by one: the queue on the left, the
current sentence in the middle (its LaTeX source, or with *LaTeX | PDF* the compiled manuscript at
that sentence), the evidence on the right. That answers "is this claim right?". It does not answer
"where are claims missing?": the queue lists what exists, and a paragraph without any claim simply
does not appear. Coverage is read on the typeset document, a page at a time.

What we have to build on:

- **Every item placed in the PDF.** The editor's PDF layout already marks every review-rail item
  faintly and clickably (ADR 5 §6.1): `useManuscriptPdf` (the shown build, its PDF, SyncTeX and
  position URLs, every file's text through `useDocumentTexts`), `useItemMarks` (exact from the
  build's positions by anchor id, else SyncTeX over the anchor's lines and its words), and
  `PdfViewer`'s `items` prop with `itemHover` / `itemClick`.
- **The sentence's PDF view in Verify** (`SentencePane`, `useSentenceMark`) already shows the
  compiled manuscript with the current claim's strong mark, scrolls to it as the queue moves and
  offers comment / link claim / suggest edit on a text selection (`useVerifyPdfDrafts`). Since
  2026-12-20 it fills the middle column, with the claim's details in a strip below.
- **One colour per claim state** (`markerLook` in `lib/annotations/review.ts`): the queue's pills,
  the editor's underlines and the review margin already use it.

Three placements were drawn (canvas "Claim coverage view: three placements"): A, a third view in
Verify; B, a claims-only mode of the editor's PDF rail; C, a separate Coverage page with numbers
per section.

## Decided by the user (2026-12-20)

1. **A: Verify gets a Document view.** The queue and the evidence stay; the middle shows the whole
   manuscript instead of one sentence.
2. **What has a claim is highlighted**, in its state's colour; text without a claim stays plain, so
   gaps show by eye. No separate "missing" marks (no guessing which sentences need a claim).
3. **ADR first, then build** right after it.
4. **Revision, the same day:** the switch is *Source | PDF*, the PDF view has a **Mark all claims**
   switch (on by default, remembered in this browser), and a sentence the PDF does not show falls
   back to its source with a note saying why.

## Decision

### 1. *Source | PDF*, and "Mark all claims" in the PDF

The switch in the middle pane's header is *Source | PDF* (`SentenceView` = `source | pdf`, the same
per-browser storage key; the values stored before, `latex` and `document`, read as `source` and
`pdf`, `sentenceViewOf`). *Source* names the sentence's file whatever its type (LaTeX, Markdown, a
text file). *PDF* shows the manuscript scrolled to the current sentence; the line above the page
holds the switch **Mark all claims** (`useMarkAllClaims`, its own storage key, on by default). On,
every listed item is marked as below and the current one is ringed; off, only the current sentence
is marked, as before this ADR. When the sentence has no place in the PDF (no build yet, or a file the
build does not typeset), the pane shows the source with a note naming the reason instead of an
empty PDF. Desktop only: the phone's Verify (ADR 7, `MobileVerify`) keeps its own view, as a page
with dozens of marks needs the width.

### 2. The middle column

The compiled manuscript of the shown build (`useShownBuild` over the session's PDF build, as the
editor's PDF pane and the PDF view use it) fills the column; the claim's details sit in the strip
below it. Without a build that has a PDF and SyncTeX the pane says so and shows the source (§1).

### 3. Every listed item is marked in its state's colour

- **Which items**: exactly those the queue lists (its filter and group switch), so the page and
  the list always agree. With the filter *All* the page shows every claim: full coverage. With *To
  verify* it shows only the work that is left.
- **Colour**: the item's marker state (`markerState`) through `markerLook(...).cssVar`, as its pill
  in the queue: verified green, unverified grey, changed blue, rejected red, the checker disagreeing
  amber. Unsupported statements (agent sentences without evidence) are amber with a dashed underline,
  like their queue badge but distinct from "checker disagrees".
- **Strength**: faint, as ADR 5's item marks; the current item gets a ring around its own colour
  (tone `current`), and the PDF scrolls to it whenever the queue moves (←, →, S, a decision, a click in the list).
- **Colour is not the only signal**: a legend above the page names each state with its icon and
  the number of listed items in it, and hovering a mark highlights its row in the queue (which shows
  the state's icon and label).

### 4. A mark is a way into the queue

Clicking a mark selects its item, exactly like clicking its queue row: the queue scrolls to it, the
details strip and the evidence pane follow, and V / R / S / A / D / G act on it. Where marks overlap
(a short claim inside another's sentence) the smaller one wins (`markKeyAt`).

### 5. "Not in the PDF"

The legend also counts the listed items that have no place in the shown PDF: written after the
build, orphaned, or in a file this build does not typeset. They stay reachable in the queue.

### 6. Linking a claim where one is missing

A text selection in the PDF offers the PDF view's actions (comment, link claim, suggest
edit; `useVerifyPdfDrafts`), so a gap found on the page is closed on the spot. The new claim enters
the queue (its event refreshes it) and is marked as soon as it is placed (SyncTeX and the file's
text at once, its exact position with the next build).

### 7. No backend change

Placing and marking run in the browser from what the queue and the build already serve; the view
adds no route and no writing capability, so agent parity has nothing to add (the writes it offers
are the existing comment, claim and suggestion drafts). Share-link guests see only the items their
queue lists, which is already their view.

### 8. Code

`useManuscriptPdf`'s parts are reused, not copied: Verify builds its own `usePdfSources` /
`useItemMarks` over the session's shown build (enabled only in the PDF view with "Mark all claims" on), with the queue's
listed items as `listed` and a colour per item. `ItemMark` gains an optional colour (a CSS colour
or variable) that `PdfPage` sets as the mark's `--pdf-mark-tone`, and a `statement` look. Guards:
a unit test that every listed item is marked in its state's colour and that a click selects it,
and an e2e spec that walks the marked PDF and switches the marks off.

## Alternatives

- **B, a claims-only mode of the editor's PDF rail.** Smallest, but deciding still happens in
  Verify, so coverage and verifying stay two places.
- **C, a Coverage page with numbers per section.** Gives an overview A lacks, but adds a page and
  repeats most of Verify. Numbers per section can be added to A's legend later if they are missed.
