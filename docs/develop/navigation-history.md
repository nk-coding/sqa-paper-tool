# Navigation history

Back and forward inside a project, as in VS Code (user guide: [Writing projects](../guide/writing#back-and-forward)).
Checking claims and papers switches between the editor, the literature reader and Verify all the
time; the history brings you back to where you were, down to the file and line.

## Model

`frontend/src/lib/navHistory.ts` (pure) and the pinia store `stores/navHistory.ts`:

- One history per project, in memory for the browser tab (a reload starts afresh), at most 50
  entries. Opening another project keeps the first one's history in the store.
- An entry is a **location**: the route (path + query, the settings dialogs' `?settings=` /
  `?projectSettings=` left out), and in the manuscript area (Files, Search, History, Share: every
  section without a main view of its own, one page `editor`) the active file with its cursor
  (line, column) and the editor PDF's page.
- A main view whose place is more than its route adds its own **view state** (`view`): it calls
  `provideView(path, state)` and every entry recorded at that path carries `state()`; restored, the
  view reads it back with `viewOf(path)`. Entries of other pages never get it, even while the view
  is still mounted during a route change.
- `index` points at the entry the user is at. That entry follows the user: small cursor moves and
  PDF scrolling update it in place. A new entry after going back drops the forward tail.
- How a change is recorded (`RecordMode`):

| Mode | When | Effect |
|---|---|---|
| `auto` | route push, tab switch, cursor move, PDF page change | new entry unless the same page and file and at most 10 lines away |
| `jump` | deliberate jumps | new entry unless the same line and PDF page |
| `track` | edits (typing, paste, undo, a collaborator's change) | updates the current entry if same page and file; never a new one |
| `replace` | `router.replace` | overwrites the current entry |

## Where entries come from

- **The Claims area** (`/claims`, `components/verify/useVerifyHistory.ts`; the old `/verify` address
  redirects with its query): the selected item, a filter other than *To verify* and the narrowing
  when set (the group switch `scope`, the checker's status `checker`, the `file`; `scope`, because
  `?group=` is a notification's one-off link) are in the route query
  (`?item=<id>&filter=<f>&scope=<g>&checker=<s>&file=<id>`, *Citations without claim* too, kept with `router.replace`, so
  walking the queue adds no entries and replaces the current one), the queue's scroll is the entry's
  view state, taken when the area is left (`onBeforeRouteLeave` → `record("track")`; *open in the
  editor* records it as the place left of its jump). Back in the area the queue opens on that item
  (`useVerifyQueue({item, filter, scope, status, file})`) and scroll instead of the first open claim; a link with `?item=`
  opens it too (guards `backToVerifyReopensTheSelectedClaimWhereTheQueueWasScrolled.test.ts`,
  e2e `back-to-verify-reopens-the-selected-claim-where-the-queue-was-scrolled.spec.ts`).

- **Routes**: `router.afterEach` in the shell binding (`components/layout/useNavHistoryBinding.ts`):
  opening a paper or item (`/related/:paperId?item=…`), the Claims area, chat, reports, the rail. A push is
  `auto`, a replace (`history.state.replaced`) is `replace`, so the reader's search query or the
  shell's default-section redirect do not pile up.
- **Tabs and PDF page**: watchers on the active file and on the editor PDF's current page.
- **Cursor**: `editor/monaco/navActions.ts` in every editor; only the active editor reports. A
  cursor event in the same task as a content change is `track`.
- **Jumps**: `session.openFile(id, reveal)` (see *Revealing a place*) wraps the reveal in `useNavHistory().jump(…)`, so
  every caller that reveals a place is a jump without its own code: search results, problems,
  the outline, the references tab, review-margin items, the Claims area's *E open in
  editor* and its citations without claim. Inverse search (`revealFromPdf`) is a jump too; forward search (`revealInPdf`) calls
  `recordJump()`, and the PDF page it lands on becomes the new entry. Opening a paper item is a
  route push. A future go-to-definition inside a file is covered by the cursor rule; one that
  opens another file should go through `openFile` with a reveal.

## Revealing a place

`openFile(id, reveal, { pdf })` (`components/editor/shell/navigation.ts`) works from anywhere in the
project and at any moment, including a cold start (the editor never mounted on this page). A reveal
used to be lost or misplaced on the way: asked before the file list had arrived it was dropped;
asked from a view that covers the editor (the Claims area, the Literature overview) it never brought the
editor forward; and once the editor existed it was applied as soon as the text had synced, while the
editor was still hidden or growing (the workspace appearing, panels opening around it), so Monaco
centred the passage in a box a few pixels high and the editor showed the top of the file. Now the
reveal waits, in order, for the file list (up to 15 s), the editor area (a section with a view of its
own gives way to *Files*, `showEditorArea` in session.ts), the file's editor to be created and its
text synced, and the editor to be on screen with a size that holds for three frames (up to 5 s,
`whenLaidOut` in reveal.ts), then selects and centres the passage and focuses the editor.

The PDF follows in one of two ways. A review item (`useAnnotations().reveal`: the Review panel,
the Claims area's *open in the editor* for a claim) is focused in the annotations
store, and the PDF marks it like an opened review row; the store is held until the file's editor
has placed its items (`holdUntilPlaced`, as for a re-attach), so the focus survives the view that
asked unmounting first, and the mark is computed again once the focused item's list has loaded (a
focus from another view can arrive first). An editor that has not synced yet has an empty text, which
no longer counts as the file's text (the server's is read instead). A plain place with `pdf: true`
(a project search hit, a citation without claim, a references row, a needs-evidence mark in the Claims area) asks for a
quiet forward search of its first line once it is revealed (no layout change, no history entry).
The PDF viewer applies a page jump or a mark only while its pages are on screen (active and with a
size): a mark asked for while the editor is hidden waits for it instead of scrolling an empty box and
counting as done.

Guards: `aRevealAskedForBeforeTheEditorIsThereWaitsForIt.test.ts`, the cold-list case in
`selectingAReviewItemMarksItsPassageInThePdf.test.ts`; e2e
`writing-open-in-editor-reveals-the-passage-in-the-source-and-the-pdf.spec.ts` (the Claims area on a
fresh page, again with the editor mounted but hidden, and through the old `/verify` and
`related?tab=claims` addresses on a fresh page).

## API for other parts

```ts
import { useNavHistory } from "@/stores/navHistory";
const nav = useNavHistory();
await nav.jump(() => revealSomething()); // the place left and the place reached, one entry each
nav.recordJump();                         // the next change of location (within 1.5 s) is a jump
nav.record("auto");                       // the location changed
nav.back(); nav.forward(); nav.canBack; nav.canForward;
```

`jump` records the place left, ignores every change while the action runs (tab opening, route
change, reveal; at most 4 s), then records the place reached. Restoring (`back`/`forward`) routes
there with `router.replace`, opens the tab, sets the cursor (centring the line when it is off screen), and scrolls the
PDF to the page, all without recording.

## Keys and buttons

The buttons (`components/layout/NavHistoryButtons.vue`, Lucide `ArrowLeft`/`ArrowRight`) sit at
the left of the top bar before the project name: above the side panel, or at the start of the main
bar when the side panel is closed (`WorkbenchBar`). Disabled at either end; tooltips name the keys.

- **Alt+← / Alt+→** on Windows and Linux. Chrome and Firefox bind them to the browser's history;
  the shell takes them in the capture phase (window) and cancels the browser's action everywhere
  inside the project, inputs and Monaco included. Monaco binds Alt+←/→ only on macOS (word moves).
- **Ctrl+- / Ctrl+Shift+-** on macOS (VS Code's keys there; Option+← stays a word move).
- **Mouse buttons 4/5** (`button` 3/4): `mousedown` and `mouseup` are cancelled, `mouseup` navigates.
- Monaco gets the actions *Go back* / *Go forward* with the same keys (command palette).

## Browser history (decision)

Inside the project, this history is the source of truth; the browser's history stays usable:

- Route changes stay `router.push`, so the browser's back button still steps through the pages
  and every address stays a deep link.
- Our back/forward restore with `router.replace`: they add no browser entries, and the address
  bar always shows the page you are on.
- The browser's own back/forward (popstate, seen through `router.options.history.listen`) moves our
  index to the nearest entry of the page it lands on in that direction, instead of adding one; in-file
  positions have no browser entries, so browser back skips them.
- Leaving the project (project list, another project) is ordinary browser navigation; the
  history of a project waits in the store until it is opened again.
