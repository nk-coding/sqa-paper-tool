# ADR 5: The review rail beside the PDF

Status: accepted (2026-12-16). *ADR 11 (accepted and built 2026-12-20) moves the rail (§5) into a side panel of the project rail and replaces decided point 2; the PDF placement and marks carry over, and since ADR 11's amendment (§2a there) so does the alignment to the PDF (§1, §2) in the PDF layout.* The choices in "Decided by the user" were made that day; the user
accepted the whole record the same day. **All three phases are built** (2026-12-16); how they work
is described in docs/develop/architecture.md ("Review margin") and docs/guide/writing-review.md.

## Context

Comments, claims and suggestions live in the **review margin** (`ReviewMargin.vue`), a column right
of the editor whose cards sit level with the lines of their passages (docs/guide/writing-review.md).
The PDF already takes part in review: a text selection in the compiled PDF offers *Comment*, *Link
claim…* and *Suggest edit*, and the focused item is marked over its words in the PDF
(`editor/pdf/reviewMark.ts`).

But the margin only exists beside a text editor. In the *PDF* layout (source collapsed) there is no
margin, and its toggle (`ReviewToggle`, in the editor's tab strip) is hidden. A reviewer who reads the
typeset document cannot see or answer comments without switching to *Both* and finding the file.

The margin is also tied to **one source file**: the active editor tab. A PDF is built from many files
(`\input`), so "the comments of what I am looking at" means something else there.

What we have to build on:

- **Exact positions per item.** The server's position build records where every anchored passage
  starts and ends in the PDF, by anchor id, for every file the build typesets
  (`GET …/builds/{n}/positions` → `items: {<anchor id>: {start, end}}`, `lib/positions/load.ts`,
  docs/develop/compile.md). No source text is needed to place an item. Items newer than the build
  are missing, and SyncTeX on the anchor's source lines is the fallback, as for the mark today.
- **The margin's layout is pure.** `layoutMargin` places cards by an `anchor` pixel per item and
  measured heights; `marginWindow` renders only the band near the view. Only the geometry (where an
  item's line is, the scroll offset, how to scroll) is editor-specific (`useMarginGeometry`).

## Decided by the user (2026-12-16)

1. **In the PDF layout the rail shows the whole document**: one card for every item of every file
   the PDF is built from, level with where its passage is typed in the PDF, scrolling with the PDF.
   Items the PDF does not show sit in a group pinned at the top (see 2.3).
2. **The rail sits beside the leading pane**: right of the editor in *Source* and *Both* (as today),
   right of the PDF in *PDF*. Cards always sit next to the text they belong to. Not on the left: a
   left panel would lose the alignment and compete with the file tree.
3. **The toggle moves to the editor top bar**, next to the *Source / Both / PDF* switch, with its
   count pill. It works in every layout. (CLAUDE.md already says "toggled from the editor
   toolbar"; today it is actually in the tab strip.)
4. **ADR first**, built after this one is accepted.
5. **Clickable item marks in the PDF** while the rail is open: phase 2.
6. **Drafts from a PDF selection open in the PDF rail**: phase 3.
7. **In *Both* the rail stays beside the editor only**; no second rail beside the PDF.
8. **The word count leaves the top bar** for the Compile button's menu.

## Decision

### 1. One rail, two geometries

`ReviewMargin` stays one component. What it is aligned to becomes a **geometry** it is given:

| | Editor geometry (today) | PDF geometry (new) |
|---|---|---|
| Items | the active file's | every file's, except those of 2.3 |
| Item's line (`anchor` px) | `editor.getTopForPosition` of its live range | its start's page top + `(start.y − start.h)` × scale |
| Offset / scroll | Monaco's scroll | the PDF viewer's scroll root |
| `scrollTo(item)` | reveal the range in the editor | scroll the PDF to the item's start (as the mark does) |
| Wheel over the rail | scrolls the editor | scrolls the PDF |
| Re-layout on | edits, decorations, layout | a new build or positions, zoom, page renders, resize |

`useMarginGeometry` becomes an interface with two implementations (`useEditorGeometry`,
`usePdfGeometry`). The PDF one needs the viewer's page tops and scale, which `PdfViewer` already
tracks for its own scrolling; it exposes them (a small read-only API beside `goPage`/`scrollTo`).
Layout, banding, card heights, filters, focus, navigation and the cards themselves are shared.

### 2. What the PDF rail lists

1. **Placement**: the build's item position (exact). Without one (an item newer than the build, or no
   positions yet): SyncTeX of the anchor's source lines, read from the server's raw text when the
   file is not open. Same order of preference as `reviewMark.markOf`.
2. **Order** for previous / next and for ties: page, then y, then x.
3. **Not in the PDF**: items of files the build does not typeset (notes, `.md`, a second root
   document), items the build dropped (commented out, inside a false `\if`), and orphaned items.
   They are listed in a collapsed group pinned at the top, like the orphaned section today, with
   their file name; clicking one switches to *Both* and opens its file.
4. **Which build**: the build the PDF pane shows. A rebuild re-places the cards; a card whose item
   moved stays in the DOM and slides (the existing `margin-card` motion).

### 3. Toggle and counts

`ReviewToggle` moves from `EditorTabs` to `EditorToolbar`, after the layout switch, in all three
layouts. Its pill counts what the rail would show: the active file's items in *Source* and *Both*,
the document's in *PDF*. `reviewMargin.open` stays one remembered value per project, so opening it in
one layout opens it in the others. Auto-open keeps its rule (the first file or document with items).

### 4. Focus between the rail, the editor and the PDF

Unchanged where it works today: focusing a card marks its passage in the PDF and scrolls there. In
the PDF layout the card is focused without opening the source (the editor is collapsed); a reply,
resolve or edit does not need it. *Show in source* on a card switches to *Both* and reveals it.

### 5. Layout

The rail keeps its width (`min(18rem, 40%)`, at least 13 rem). In *PDF* it takes that width from
the PDF pane, and a fit-to-width zoom refits. In *Both* nothing changes. The rail stays mounted
once shown, hidden when toggled off (typed replies survive), also across layout switches.

### 6. Marks, drafts and the *Both* layout

1. **Clickable passages in the PDF (phase 2).** While the rail is open in the PDF layout, every listed
   item gets a faint mark over its words, as the editor highlights them: drawn only on rendered
   pages, clicking one focuses its card, hovering it marks the card. The focused item keeps the
   strong mark of today.
2. **New items from a PDF selection (phase 3).** In the PDF layout the draft card opens in the PDF
   rail at the selection; the source file is opened in the background (the anchor needs its live
   text), the layout stays. Until then the current flow (switch to *Both*, draft in the editor's
   margin) stays.
3. **No second rail in *Both*.** Two rails would show the same cards twice; the rail stays aligned
   to the editor and the focused item is marked in the PDF as today.
4. **Share-link guests** get the PDF layout with the same rail (their rights decide what they can do
   on a card, as today). Nothing in the rail may name an item the guest cannot already see.

### 7. The word count moves to the Compile menu

The top bar gains the review toggle, so it sheds the word count: *Words* (`WordCount.vue`, texcount of
the compile target, run when opened) becomes *Word count…* in the dropdown beside *Compile*, opening
the same numbers. It stays reachable in every layout and out of sight otherwise. Built in phase 1
with the toggle move.

## Phases

1. Toggle in the top bar, word count into the Compile menu; geometry interface; PDF geometry with exact positions and the SyncTeX
   fallback; whole-document entries with the pinned "not in the PDF" group; counts per layout.
2. Faint clickable item marks in the PDF while the rail is open (6.1).
3. Drafts from a PDF selection open in the PDF rail (6.2).

## Guards (tests named as sentences)

- The PDF layout shows the review rail right of the PDF, with every item of the document.
- A PDF rail card sits level with its item's position and follows zoom and scrolling.
- An item newer than the build is placed by SyncTeX; one the PDF lacks is listed as not in the PDF.
- Previous / next in the PDF rail walk the items in PDF order.
- The review toggle sits in the top bar in every layout and counts what its rail shows.
- Focusing a card in the PDF layout marks it in the PDF without opening the source.
- The word count is offered in the Compile menu and no longer in the top bar.
- Every card of the PDF rail is marked faintly in the PDF; the item under the pointer is the smallest
  box there; hovering a mark marks its card, clicking it focuses the card (phase 2).
- A draft from a PDF selection opens in the rail beside the PDF, level with the selection, its source
  in the background, and the layout stays (phase 3).

## Docs on acceptance

docs/guide/writing-review.md ("The review margin", "In the PDF"), docs/develop/architecture.md
("Review margin"), CLAUDE.md's Design line on the review margin, `EditorToolbar.vue`'s and
`EditorTabs.vue`'s header comments.
