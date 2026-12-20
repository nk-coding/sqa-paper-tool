# ADR 11: Review in a side panel of the project rail

Status: accepted (2026-12-20); built the same day (all three phases); amended the same night (§2a,
built: aligned cards in *This file* and in the *PDF* layout). The choices under "Decided by the user"
were made that day, in answer to "comments in the middle are annoying; put them in the left side
panel, similar to Overleaf", and the user accepted the record with the defaults of its open points.
This record replaces ADR 5's rail column (§5 there) and its "Not on the left" (ADR 5, decided 2);
ADR 5's whole-document listing, item placement, PDF marks and, since the amendment, its PDF alignment
(§1, §2 there) carry over (§2a, §3 here). Where the code
lives and how it works: docs/develop/architecture.md, "Review panel"; user guide:
docs/guide/writing-review.md.

The click change in §6 was built ahead of this record (2026-12-20). It does not depend on where the
list lives.

## Context

Comments, claims and suggestions live in the **review margin** (`ReviewMargin.vue`): a column of cards,
each level with its line. In *Source* and *Both* it sits right of the editor; in *PDF* it sits right of
the PDF (ADR 5). In *Both* that puts it **between the editor and the PDF**, where it takes 18 rem from
the editor. The editor then drops to about 40 characters per line, and Monaco's find widget folds into
its narrow form. The user finds this column in the middle annoying.

Overleaf lists review items in a panel that does not compete with the text. The project shell already
has the right place: the **project rail** opens resizable side panels on the left (Files, Search,
Literature, Sources, Git, Share), and the phone shell already lists review items as rows in reading
order (`mobile/review/ReviewList.vue`, `reviewList.ts`, ADR 7 §3), each opening the margin's card body.

ADR 5 rejected the left because "a left panel would lose the alignment and compete with the file tree".
The user now weighs it the other way. The editor's highlights, gutter dots and review marks, and the
PDF's item marks, already show *where* an item is. The panel only needs to show *what* it is and let
you act on it. A side panel replaces the file tree only while it is chosen, as Search already does.

## Decided by the user (2026-12-20)

1. **A Review item in the project rail opens a side panel** with a list of rows in document order,
   not aligned to lines. The margin column beside the editor goes, and so does the rail beside the
   PDF: the editor and the PDF get their full width back.
2. **The panel lists everything**: comments, suggestions (tracked changes included) and claims, with
   the existing kind filters and the validation-group filter. The Verify view (ADR 9) stays the place
   to walk the claim queue.
3. **Scope**: a toggle in the panel header, *Document* or *This file*. It shows only in *Source* and
   *Both*; the *PDF* layout always lists the whole document. With *Document*, rows are grouped by file
   in document order, and the active file's group is expanded and scrolled to.
4. **A row expands in place.** Rows are compact. The focused row expands into the full card (replies,
   reply box, accept/reject, evidence and checker), as the focused margin card does now.
5. **New items from a selection**: *Comment* and *Suggest edit* open a small form at the selection, so
   the side panel stays as it is (the file tree, for example). *Link claim…* and *Needs evidence* need
   room for the evidence picker, so they open their form in the panel.
6. **Clicks**: a plain click in highlighted text only places the cursor. Ctrl/Cmd+click on the
   highlight, a click on its gutter dot or review mark, or the hover card's link opens the item. While
   the panel is open, the row of the item under the cursor is marked, without taking focus or moving
   anything.
7. **ADR first**, then build (as for ADR 5, 9 and 10).

### Amendment (decided by the user, 2026-12-20)

After using the list, the user asked that "even in the left panel the comments should still be at
their appropriate positions like it was before", "of course only feasible for the current file mode",
and "for pdf mode only when the pdf is the only open thing". Asked about the open points, the user chose:

8. ***This file* shows cards level with their lines** in the editor, the old margin cards (folded
   cards, stacking downward, the focused one expanded on its line), now in the side panel.
   *Document* stays the list of rows by file. This replaces "not aligned to lines" in 1 for *This file*.
9. **The *PDF* layout** (the PDF the only pane) **shows cards level with the PDF**, as ADR 5's rail did.
   *Both* aligns to the editor (with *This file*), never to the PDF.
10. ***This file* is the default scope** and comes first in the toggle.

## Decision

### 1. The Review section

A new project section `review` in `nav.ts`: `panel: true`, `view: false`, `manuscript: true`,
`guest: true`, icon `MessagesSquare`. It sits directly after Search, because Files, Search and Review
all work on the manuscript beside the editor. Like every rail item it is an icon only, with its name as
a tooltip. It carries a small **count badge** (open threads, pending suggestions, and claims that need
work, in the current scope; "need work" = rejected, changed since the review, orphaned, or the checker
disagrees: unverified claims are the Claims area's queue, not a call for attention). The badge replaces the count pill of `ReviewToggle`, which leaves the
top bar. Clicking the active item collapses the panel, as for every panel (VS Code).

`reviewMargin.open` becomes "the Review panel is the open side panel": one remembered state per
project, as the side panel already remembers which section it shows. Nothing opens the panel by
itself any more (`autoOpen` goes). It would push the file tree away unasked, and the badge already
says there is something to see.

### 2. The list

**Header** (a `--panel-header` band, one line at any width, `BarItem`/`BarAction`, "Bars fit"):
*This file | Document* (`Segmented`, hidden in the *PDF* layout), the kind filter chips (folding into
one menu when narrow, as `MarginFilterBar` does now), the validation-group filter, previous/next, and
the review-all menu (accept or reject all, per file; with *Document*, in each file group's header).

**Rows** follow the list rules (`useRowListKeys`, `row-focus`, `data-row`): kind icon (`KindIcon`), the
author or the claim's status pill, the quoted passage and the first words of the text, when, and hover
actions overlaid at the end (resolve, accept/reject). Built without a line number: it needs each
file's text, and the group header and the quote already place the row. A claim's row takes paper
items and source spans dragged from the literature as evidence, as the margin's claim cards did. Rows are in **reading order**: by file in document order
(the order the build typesets the files, from the position build; files it does not typeset come after,
by path), then by offset. This is the order of `reviewList.ts`, which the phone's Review tab already
uses, so both shells share it.

**Groups**: with *Document*, one collapsible group per file (its path and count). The active file's
group is expanded and scrolled to when the active tab changes. *This file* and the *PDF* layout show
cards instead of rows (§2a).
A pinned group at the top collects what has no place: orphaned items, and, in the *PDF* layout, items
the PDF does not show (ADR 5 §2.3, carried over).

**The focused row expands** into the margin's card body (`ThreadCard`, `SuggestionCard`, `ClaimRow`,
`ReattachForm`). These are the same components the phone's `ReviewItemSheet` uses, so a feature lands in
all three places. Only one row is expanded at a time. Escape or a click on the empty list folds it.

### 2a. Cards level with their passages (amendment)

`reviewMode(scope, pdfLayout, pdfHere)` (lib/annotations/reviewPanel.ts) picks how the panel shows its
items: `editor` (*This file* in *Source* or *Both*), `pdf` (the *PDF* layout with the PDF in this tab),
or `list` (*Document*, and the *PDF* layout while the PDF is in its own window: nothing to line up with).
`AlignedCards` draws the cards for both aligned modes with the old margin's layout code
(`marginLayout.ts`: stacking, the focused card on its line; `marginWindow.ts`: only the cards near the
view are rendered; `useCardHeights`) and its geometry (`margin/geometry.ts`: the editor's line tops
through `useMarginGeometry`, or the PDF's places at its zoom through `usePdfGeometry`, which the PDF pane
hands over as `pdfRail`). Positions are measured on screen (the editor's or the PDF scroller's rect
against the cards' box), so the cards line up although the panel sits left of the editor, below its
own header. A card is the item body the rows expand into (`ReviewItemBody`, folded until focused).
The pinned group (orphaned items; in *PDF* also items the PDF does not show) stays rows, above the
cards. A wheel over the cards scrolls the editor or the PDF. Drafts are unchanged: comments and
suggested edits in the popover (§4), claims and needs-evidence marks at the top of the panel.

### 3. Between the list, the editor and the PDF

| Action | Effect |
|---|---|
| Click a row | Focus and expand it. Reveal its passage: in *Source*/*Both* the file opens (or its tab activates) and the editor scrolls to the range. In *PDF* the PDF scrolls to the item's position (ADR 5 §2.1). Keyboard focus stays in the list. |
| Ctrl/Cmd+click a highlight, click its gutter dot or review mark, or the hover card's link | The side panel switches to Review (opening it if needed), and the row is focused, expanded and scrolled into view. In *This file*, an item of another file opens that file beside the editor (its card then sits at its line). |
| Plain click or cursor movement in the text | Places the cursor only. With the panel open, the row under the cursor gets the hover ring (`caretItem`). |
| Hover a highlight or a PDF item mark | Panel closed: the hover card (as now). Panel open: the row gets the hover ring (`hoveredItem`). |
| Click a PDF item mark | As Ctrl/Cmd+click on a highlight. The faint marks over every listed item (ADR 5 §6.1) are drawn while the panel is open, in every layout. |

The editor's highlights, gutter dots, review marks and the focused-item mark in the PDF are unchanged.

### 4. New items from a selection

*Comment* and *Suggest edit* from the editor's selection menu open a **popover anchored at the
selection**: the draft form of the panel (`DraftCard`) in an app popover (`--z-popover`), placed below
the passage or above it when there is no room, following the editor while it scrolls and hidden while
the passage is out of view. Built as one `DraftPopover` teleported to the page, not a Monaco content
widget, so the PDF uses the same popover: the draft carries a function that tells where its passage is
on screen (`Draft.at`). Ctrl+Enter saves and Escape cancels; the keyboard goes back to the editor. Once
saved, the item is in the list, and if the panel is open its row is focused. The same goes for a
selection in the PDF: the popover sits at the selection, and the source file opens in the background as
ADR 5 §6.2 describes. A draft started without a place on screen (the PDF window) opens in the panel. *Link claim…* and
*Needs evidence* switch the side panel to Review and open the draft row at the item's place in the
list, with the evidence picker (`ClaimDraft`, `NeedsEvidenceDraft`).

### 5. What goes

- The margin column in `EditorArea.vue`, `MarginResizeHandle`, `marginWidth`, and the rail beside the
  PDF in `PdfPane.vue`.
- The geometry and layout of aligned cards: `useMarginGeometry`, `margin/geometry.ts`, `marginLayout.ts`,
  `marginWindow.ts`, `useCardHeights`, and the PDF geometry of ADR 5 §1. The list renders rows. A
  virtual list is only needed beyond a few hundred rows, and the expanded row is one element.
  (Removed in phase 3, restored by the amendment for §2a; their guards came back with them.)
- `ReviewToggle` in the top bar. Its count moves to the rail badge.
- The guards of the aligned layout (cards level with their line, stacking, banding, heights kept
  apart, the PDF rail following zoom). They are replaced by the guards below, in the same commits.

The anchors, positions, focus store, card bodies, filters, navigation order and the phone shell stay.

### 6. Clicks in the editor (built 2026-12-20)

`editor/layer.ts`: a mouse-down in text opens an item only with Ctrl or Cmd held. The gutter dot, the
review mark and the accept/reject buttons are unchanged. `editor/hover.ts` adds `caretItem`, the item
under the focused editor's cursor while the margin is open; the margin marks its card with the hover
ring. Guard: `aPlainClickInAHighlightOnlyPlacesTheCaret.test.ts`. User guide:
docs/guide/writing-review.md, "Focus". When the panel replaces the margin, the same signals mark the row.

### 7. Phone and guests

The phone shell is unchanged: its Review tab is this list (shared `reviewList.ts` and row component), and
an item opens in a sheet. Share-link guests get the Review item like the other guest sections. Their
rights decide what a row offers, and nothing names an item they cannot already see.

## Phases

1. Review section with badge; the list (scope toggle, file groups, pinned group, filters,
   previous/next); rows expanding in place; the table in §3; the margin column, the PDF rail and
   the top-bar toggle removed. Drafts open in the panel (at its top) for now. **Built 2026-12-20.**
2. Popover drafts for *Comment* and *Suggest edit*, from the editor and from the PDF (§4). **Built
   2026-12-20.**
3. Remove the aligned-layout code and its guards that phase 1 left unused (§5). **Built 2026-12-20.**
4. Amendment: cards level with their passages in *This file* and the *PDF* layout (§2a), *This file*
   the default. **Built 2026-12-20.**

## Guards (tests named as sentences)

- The project rail has a Review panel after Search, with a badge counting what needs attention.
- The Review panel lists the document's items by file in reading order, and the active file's group is open.
- The scope toggle shows only in the source layouts, and the PDF layout always lists the whole document.
- Clicking a review row expands it and reveals its passage in the editor, or in the PDF in the PDF layout.
- Ctrl+clicking a highlight switches the side panel to Review and expands its row.
- The editor and the PDF keep their full width while review items are listed.
- A comment from a selection is written in a popover, and the side panel stays as it was.
- A plain click in a highlight only places the caret (built, §6).
- In *This file* the cards line up with their lines, in the *PDF* layout with the PDF; *Document* lists rows.

## Open points

Accepted with the defaults (2026-12-20): the Review item sits **after Search**; the badge is a
**count**; the scope starts at ***Document*** and is remembered per project. The amendment changed
the start to ***This file*** (decided 10).

Still open: a **keyboard shortcut** that toggles the Review panel. Ctrl+Shift+M is taken on macOS
(Monaco's tab-focus mode); none is bound yet.
