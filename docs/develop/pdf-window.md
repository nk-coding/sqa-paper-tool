# The PDF in a window of its own

The manuscript's compiled PDF can leave the editor for a window of its own, for a second screen
(user guide: [Writing projects](../guide/writing#the-pdf-in-a-separate-window)). The window is
live: it follows new builds by itself and stays in step with the project's editor tabs (SyncTeX
both ways, the review mark, drafts from a selection). The literature reader is not affected.

## Pieces

| Where | What |
|---|---|
| `lib/writing/pdfWindow.ts` | The protocol: typed messages, timing, `WindowsSeen` (an editor tab's view of the windows) and `EditorsSeen` (the window's view of the editor tabs), the channel wrapper. Pure apart from the channel. |
| `components/editor/pdf/pdfWindowEditor.ts` | `PdfWindowEditor`, the editor tab's end, part of the editor session (`session.pdfWindow`): opens the window, `detached`, sends marks, forward-search boxes and notices, receives double-clicks and drafts. |
| `components/editor/pdf/pdfWindowBridge.ts` | The PDF pane's part: answers the window with the pane's own inverse search and selection drafts, sends the pane's mark. |
| `components/editor/pdf/pdfWindowLink.ts` | `PdfWindowLink`, the window's end. |
| `components/editor/pdf/PdfWindow.vue`, `pdfWindowProject.ts`, `views/PdfWindowView.vue` | The window: routes `/p/:projectId/pdf` (members) and `/s/:token/pdf` (share-link guests, who see the compiled PDF in the shell too), the project row, the builds and the project events. |

## Opening and the editor's layout

*Open the PDF in a separate window* sits at the right end of the PDF pane's bar. It calls
`window.open(url, "pdf-window-<projectId>", "popup,…")`: a window about one A4 page wide and as tall
as the screen, ready to be moved to the second screen. The name is per project, so opening it again
reuses the window. The URL carries `?from=<editor tab id>` so the window knows which tab opened it
(only that one can be brought to the front, through `window.opener`). A blocked pop-up leaves the
pane as it was and says so.

While a window is open, the session's `shownLayout` is *Source*: the PDF panel collapses (the
chosen layout is kept and comes back with the PDF), the layout switch in the top bar is replaced
by a notice, *PDF in a separate window*, with **Show here** (`PdfWindowNotice.vue`). The pane stays
mounted without its viewer, so forward search, marks and drafts keep working for the window. A
forward search does not switch the layout then; it tries to bring the window to the front. When
the PDF comes back, the pane's viewer opens at the page the window's reader was on (every window
hello carries its page).

## The window

The window shows only the PDF viewer and its bar (page, zoom, fit, search, download, the build
state at the left end, *Show the PDF in the editor again* at the right end while an editor tab is
connected), on one sheet filling the window, without rails (route meta `detached`). Its tab is
named *PDF · project title*, like the shell's tabs. It loads the project row and the builds itself
(`useBuilds`, the same `useShownBuild` as the pane) and follows the project's event stream, so it
works with no editor tab open and keeps zoom and scroll on a new build (`keep-view`). The document it
shows is the active editor tab's compile target; before a tab answers, the target this browser
chose last, else the main file.

Everything that needs the sources stays in the editor tab: the window has no Yjs documents,
SyncTeX lookups for marks or the annotations store. The editor tab computes the mark (forward
search, the selected review item, the draft being written; `reviewMark.ts`, as for its own pane)
and sends it with the number of the build it was found in; the window shows it only on that
build, so boxes of another build are never painted. A double-click sends the page point and the
text around it; the tab runs its inverse search and opens the source. A text selection offers the
drafts the tab's role allows; the tab places the selection in its source (`useSelectionDrafts`) and
opens the draft in its review margin. Notices the pane would show (no SyncTeX, not found, passage
not found) appear in the window while it shows the PDF.

## Protocol

One `BroadcastChannel` per project, `pdf-window:<projectId>`. It is same-origin, so every message
comes from the app itself; nothing of it leaves the browser. Messages are posted as plain JSON.

| Message | From | Meaning |
|---|---|---|
| `editor` | editor tab | Hello and heartbeat: id, when it was last focused, hidden, whether its PDF pane serves the window, compile target, draft kinds |
| `editor-gone` | editor tab | Goodbye (`pagehide`, session disposed) |
| `mark` | editor tab | Its current mark and the build it belongs to (also sent again to a window that says hello) |
| `reveal` | editor tab | A forward search without a word-matched mark: SyncTeX's box |
| `notice` | editor tab | A notice to show over the PDF |
| `close` | editor tab | *Show here*: every window closes, every editor tab takes the PDF back |
| `window` | window | Hello and heartbeat, with the reader's page (also sent when the page changes) |
| `window-gone` | window | Goodbye; `now` when the window asked to be shown in the editor again |
| `inverse`, `draft` | window | A double-click or a selection draft, addressed to one editor tab |

Liveness: both sides say hello on start and every 2 s. A peer not heard from for 7 s is gone, a
hidden one after 75 s (Chrome throttles a hidden page's timers to once a minute after five
minutes). A goodbye counts after 1.5 s, so a reloaded window says hello again before the pane
comes back and nothing flickers; a window asking for the editor (`now`) and *Show here* count at
once. *Show here* dismisses the window ids it knows, so a late heartbeat of a closing window does
not detach the PDF again. A window just opened counts as open for 15 s before its first hello.
After its goodbye a page says nothing more (`PageLife`): a closing page fires `visibilitychange`
(hidden) after `pagehide`, and a hello then would count it as a hidden page for 75 s, so the editor
would take the PDF back only after a minute. A page the back/forward cache restores speaks again.

**Several editor tabs.** Every editor tab detaches its pane while a window is open and takes it
back on *Show here* from any of them. The window addresses double-clicks and drafts to one tab
only, the one focused last among those whose PDF pane is mounted (a tab showing Chat only has
none), and shows that tab's mark; a forward search moves focus to the tab it starts in, so the
window follows. A tab that is not active answers nothing.

**Focus.** Browsers bring another window to the front only in narrow cases. The editor tab that
opened the window can focus it (`popup.focus()`), and the window can focus that tab
(`window.opener.focus()`) after a double-click or a draft; for other tabs it is best effort and the
window says *Continue in the editor tab* after a draft. A window the user opened by hand (the
address typed into a tab) cannot close itself on *Show here*; it is dismissed and keeps showing the
PDF without talking to the editor.

## Not (yet) in the window

- The review rail beside the PDF (ADR 5) and its faint item marks: in the PDF window, the review
  margin stays beside the editor. A later step could send the rail's cards and places over the
  same channel.
- Clicking the build status opens the Problems panel only in the editor.
- The citation card (`citeHover.ts`, docs/develop/architecture.md, "Zoom and links") shows in the
  window from hyperref's citation links, with the bibliography the window reads itself (again for
  each build); the SyncTeX fallback for documents without hyperref and *Open in Literature* are
  editor-only.

Guards: `aDetachedPdfWindowClosesItsPaneInTheEditorTab.test.ts`,
`thePdfWindowTalksToTheEditorTabFocusedLast.test.ts` (both `lib/writing/`) and
`twoEditorTabsAndAPdfWindowAnswerEachRequestOnce.test.ts` (`components/editor/pdf/`).
