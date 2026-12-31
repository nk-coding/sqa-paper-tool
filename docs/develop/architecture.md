# Architecture

```
            ┌──────────── nginx (SPA + /api + /mcp) ────────────┐
 browser ──▶│  Vue 3 SPA                                         │
 ext agent ─┼─▶ FastAPI backend ── /api (session cookie)         │
            │     └─ /mcp  (FastMCP, Streamable HTTP, bearer)    │
            └──────────────┬─────────────────────────────────────┘
                  Postgres + pgvector        llm-proxy (OpenAI-compatible:
                           │                   chat, vision, embeddings, rerank)
                  ingest worker ── GROBID (Java, CPU)
                     Docling + PDFium  
                  blob directory (PDFs, crops)
```

- **One backend image, four commands**: `sqa-papers serve | worker | migrate | create-admin`.
  `serve` runs `migrate` first (`--no-migrate` skips it; `--reload` for development);
  `migrate` waits up to 60 s for the database, applies only pending files and creates the
  first admin from `ADMIN_USERNAME`/`ADMIN_PASSWORD` when no account exists.
- **Jobs** live in the `jobs` table and are claimed with `FOR UPDATE SKIP LOCKED`; no
  Redis or Celery. Job kinds: `ingest_file`, `resolve_metadata`, `describe_figures`,
  `verify_claim`, `claim_check`, `git_snapshot`, `git_apply_push`, `delete_project`. Oldest first, except that due
  jobs of the model the worker used last go before jobs of another model
  ([model calls and switches](./llm-calls)).
- **A job never wedges the worker.** A worker runs one job at a time, so one job stuck in a lock wait
  or on a hung volume would stall every queue (claim checks, ingest, metadata, git snapshots). A
  watchdog thread beside the job renews its `locked_at` every minute; once the job passes its kind's
  deadline (`jobs.handler(deadline=…)`, default one hour, ingest three hours) it logs the stuck stack,
  fails the job (retried with backoff, `failed` after three attempts) and ends the process with status
  70. A blocked thread cannot be interrupted from Python, and exiting closes its database session, so
  Postgres releases its locks; Kubernetes and compose restart the worker (`scripts/dev.sh` does not).
  Every 60 s the worker puts jobs back whose `locked_at` is older than 30 min (their worker died). Every
  job logs its end and duration. Pooled connections set `idle_in_transaction_session_timeout = 10min`
  (a transaction left open by a bug cannot hold its row locks forever); the worker's connections add
  `lock_timeout = 2min`, long enough for the waits it means to make (a snapshot behind a push, an
  automatic build behind a compile). Long work takes one short transaction per unit: the check sweep
  snapshots each project-file source in its own transaction, because a new version marks the project's
  claims changed (`UPDATE projects`), the row every live-editor update writes too.
  Every 60 s the worker also runs the notification delivery sweep (mail, Rocket.Chat;
  [notifications](./notifications)); only the worker sends.
- **A request never waits long for a lock.** The API's pooled connections set `lock_timeout = 10s`
  (`LOCK_TIMEOUT` in `api/app.py`), well below the pool's 30 s checkout wait: requests stuck behind one
  long transaction would otherwise hold all ten connections and stall every other project too. A wait
  that times out rolls back and answers 503 `busy` with `Retry-After` (`api/errors.py`); an agent tool
  call gets the same code and its audit row. A live editor's socket is closed and reconnects, and the
  browser sends its unsaved edits again. Only the git lock may wait longer (`LOCK_WAIT = 2min` in
  `gitrepo/lock.py`): a restore or a second push waits for a running push on purpose. Migrations run
  without a lock timeout.
- **One service layer, two doors**: REST (`/api/v1/agent/*`) and MCP (`/mcp`) call the
  same tool functions in `sqa_papers.access.tools`, so caps, budget and audit apply to both.
- **Models** are reached only through the institute llm-proxy. Every model role other than
  chat (vision, embeddings, rerank) is optional; features degrade instead of failing.
- **Routers** in `sqa_papers/api/routes/` are discovered automatically (a module that fails
  to import breaks app start); each must depend on an auth dependency (closed by default).
- **Responses are gzipped by the API** (`GZipMiddleware` in `api/app.py`, above 1 KB): JSON shrinks
  about 7:1 (the Verify queue of the demo project, 164 KB → 23 KB). An ingress that compresses too
  leaves an encoded response alone; without one (`scripts/dev.sh`, a forwarded port) the browser
  used to wait for the raw bytes. Not compressed (`GZIP_EXCLUDED`): event streams, images, archives,
  git packs, raw downloads and PDFs, which pdf.js loads by byte range only from an unencoded response
  (guard `test_json_responses_are_gzipped_and_pdfs_keep_their_byte_ranges.py`).

## Built-in chat

`sqa_papers/chat/` is a LangGraph loop (agent ⇄ tools) **without a LangGraph
checkpointer**: the full message history lives in `chat_messages` and is handed to the
graph at the start of each turn; the citation registry (stable `[Source n]` / `[Quelle n]`
numbers, addressed `ref#key` with locator) lives in `chat_sources`. All calls into the
access layer go through `chat/scope.py`. After each answer a verification pass turns
citing sentences into claims, downgrades “supported” to “partial” when a number is missing
from the cited text, lets the fast model judge each claim and strikes unsupported
sentences (`~~…~~`).

`POST /api/projects/{id}/chats/{chat_id}/messages` streams Server-Sent Events: `session`, `text`, `reasoning`,
`discard`, `tool`, `subagent`, `sources`, `ask_user`, `report`, `verify`, `answer_patch`,
`done`, `error` (payloads documented in `chat/engine.py`). Limits: `AGENT_MAX_STEPS`,
`AGENT_MAX_SUBAGENTS`, `AGENT_CONTEXT_CHARS`; `CHAT_VERIFY=0` turns the verification pass
off. Reports export as Markdown, BibTeX or a LaTeX zip (`report.tex` with `\cite`,
`references.bib`, `main.tex`; keys from the project's managed keys, else generated). The
export looks papers up only among those the report's project holds (`chat.store.papers_by_id`):
report sources are client-written, so a foreign paper id adds nothing (guard
`test_report_export_names_only_papers_of_the_reports_project.py`).

**Interactive turns first.** A chat turn and the worker's background model calls (embeddings,
figure descriptions, queued `verify_claim` jobs) share the llm-proxy. While a turn runs (its
thread in `chat/engine.py`, verification pass included), `llm_priority.interactive_turn()` holds
a shared Postgres advisory lock on a dedicated connection; background code calls
`llm_priority.yield_to_turns()` before each request and waits while any session of the
database holds that lock, at most `LLM_BACKGROUND_MAX_WAIT` (300 s) per request, then proceeds
and lets its further requests through for a 60 s burst. A lock rather than
in-process state because the API and the worker are separate processes (and pods); a lock
rather than a table row because Postgres releases it when the turn ends or its process dies,
so there is no heartbeat or expiry to maintain. Requests already running are not interrupted;
MCP and REST agent calls are not turns and do not hold the lock. Every database error fails
open (no waiting). Which model each request goes to, why consecutive requests to different models
are expensive and how the chat, the claim checker and the worker group them:
[Model calls and switches](./llm-calls).

## Frontend shell: rails and settings

Two rails (`components/layout/`): the app rail outside projects, the project's activity bar
inside one. Both are 48 px wide with every item a 40 px square and a 20 px icon — VS Code's
activity bar and comparable workbenches use the same proportions; a wider rail only takes room
from the editor. The geometry lives once in `nav.ts` (`RAIL_*`).

**One grid for rail and pages** (2026-12-11). Every shell page — the project workbench and the
global pages — starts 4 px down (the rail's padding, `SHELL_PAD`) with a **top bar** of 36 px
(`TOP_BAR` in `components/layout/topBar.ts`, controls h-7) and leaves the rail's 4 px gap below it.
The rail's logo cell has the bar's height, so logo, page or project title and bar share one
centre line, and the sheets start exactly where the first rail item does (44 px). In the
workbench the bar runs across all columns: the project name above the side panel (a link to the
project settings), the main area's toolbar, the chat toggle above the chat panel.

**Bands and tab strips** share one set of tokens (`index.css`): `--tab-band` (= `--panel-header`)
only slightly darker than the sheet, the active tab in `--tab-active` (the sheet), inactive labels
in `--tab-fg-muted`; no coloured bars on tabs. Editor tabs, PDF and Problems rows, side panel and
chat dock headers, `Tabs` and `Segmented` all use them. **Tabs are floating pills** (`ui/tabs/pill.ts`,
the look of mdeo-cloud's editor tabs): the editor's file tabs and every `Tabs` switch sit as h-7 pills
on their h-10 band, never joined to the sheet below (the band shows between pill and editor); the
active pill is the sheet colour with a hairline `--tab-edge`, an inactive tab is muted text that gets
the same pill at 60 % (`--tab-hover`) on hover. The editor strip is a keyboard tablist (arrows,
Home/End, Delete closes). `Segmented` switches stay segmented.

**Resize handles** are VS Code sashes (`ResizableHandle gap`): a 4 px groove with an 8 px hit
area, invisible at rest, filled in the focus blue after 150 ms of hover and while dragging, and
only along the sheets (`--sash-top` clips handles whose columns start with the top bar).
**Hidden panels collapse, they do not unmount**: the side panel, the chat panel, Source/PDF of the
layout switch and the Review panel keep their content (Monaco editors, outline, PDF zoom and
scroll, the dock's composer); reka's `collapse()`/`expand()` restores the previous split.

Settings are **dialogs, not pages** (2026-12-11): changing a setting should not take the user
away from the manuscript or paper they are working on. The global settings (`SettingsDialog`,
mounted once in `App.vue`) and a project's settings (`ProjectSettingsDialog`, mounted by the
project rail inside the shell, where the project context is) both open over the current page.
Their state is the query (`?settings=<section>`, `?projectSettings=<section>`, see
`components/settings/dialogQuery.ts`), so a dialog stays deep-linkable and survives a reload;
the former page addresses redirect to it. Language and theme sit in the settings (Appearance),
not in the rail.

The **file tree** (`components/editor/tree/`) follows mpa-corpus's project file tree: ONE tree
widget, not recursive self-contained rows. Which row the arrows reach depends on which rows are
drawn, so the tree is flattened as drawn (`visibleRows` in `treeContext.ts`) and every question
about neighbours (arrows, Home/End, type-ahead, the row a new entry is named in) is asked of
that list; each row draws one guide per open folder it hangs in (`guideLeft`: one icon, 14 px,
per level, the guide through the middle of the folder's chevron). State and behaviour live in
`useFileTree.ts`/`treeKeys.ts` and reach the rows by injection (`fileTreeKey`). Folders start closed; the
open ones are kept per project in localStorage with the editor's other view state (`openFolders.ts`,
`lib/writing/prefs.ts`; at most 200 paths, shared with the phone's tree). The active file's
folders open when it becomes active and whenever the tree opens (a reload), so its row is in view. The tree is one
tab stop (roving `tabindex`); focus does not open files, Enter does. Naming (new entries and
renames) happens in the row (`TreeNameInput`), checked like the server's `normalise`; only the
delete confirmation is a dialog. Unlike mpa-corpus the tree is sorted by name, so a drop lands
in a FOLDER (a file row hands it to its folder, which lights up) rather than between rows, and
there is no multi-selection or virtualisation (a manuscript has tens, not thousands, of files).

**Every other list of rows** (Literature, Verify queue, search results, outline, projects, chats,
reports, chat sources, the paper reader's structure lists, history, problems) has ONE keyboard
model, VS Code's: the list is one tab stop (roving `tabindex`), ↑/↓ move the focus row by row,
Home/End jump to the ends, Enter and Space open the row, and the focused row scrolls into view.
`useRowListKeys` (`lib/rowList.ts`) reads the rows from the DOM: a row is marked `data-row`, its
main link `data-row-main` when that sits inside it; other controls in a row (actions, the note
field) keep their keys and leave the tab order in every row but the current one. A focused row
shows `row-focus` (`index.css`): a 1 px line in `--ring` just inside the row's edge, an outline,
so it adds no halo, changes no radius and moves nothing; a row whose main link is focused reads
as focused, the link draws nothing. The 3 px ring belongs to controls (buttons, inputs): on a row
it was a thick grey box inside the row that any arrow key after a click revealed (Chrome's
focus-visible). Hover actions sit over the row's end without re-wrapping the title; in the
focused row they are laid out but transparent until Tab reaches one, so arrowing through a list
never covers a title. The file tree keeps its own model and wears the same look. The literature
list has no hover actions (the user's choice, 2026-12-20): a paper row's actions are a menu, opened
by its "…" button, a right-click or a long press, one set of entries for both (`PaperRowMenuItems`).

**Form controls come from the ui kit, never from the browser** (`components/ui`, after the
same-stack app note): `Select` (reka, a listbox in the `motion-anchored` popover; ↑/↓, type-ahead,
Enter), `NumberInput` (reka `NumberField`: looks like `Input`, an always-drawn stepper inside the
border, ↑/↓ and PageUp/PageDown step, Home/End jump to min/max, a typed value is clamped on commit,
and the wheel scrolls the page instead of changing a focused box), `Checkbox`, `Switch`,
`RadioGroup`, `Input`, `Textarea`. A native `<select>` or `type="number|checkbox|radio|date"`
draws itself in the OS look and ignores the theme. `Select` has no empty value, so a "no filter"
choice is a value of its own (`*`). Triggers and number boxes share sizes: default h-9, `sm` h-8,
`xs` h-7. Every field is a filled box with a darker edge (`bg-field`, `border-input`; tokens `--field`,
`--input` in `index.css`): with a transparent fill and the hairline of `--border`, a select on the grey
desk or a panel band barely read as a box (2026-12-21; `fieldsAreFilledBoxesWithADarkerEdge.test.ts`).
The only native `<input>` left is the hidden file picker
(`noPlainBrowserFormControlsOutsideTheUiKit.test.ts`). reka's `SelectValue` shows the selected
item's text as it was when the item first rendered, so a select whose item labels hold a value (a
count such as "All statuses (23)", loaded after the first render) renders the trigger's label itself:
`<SelectValue>{{ label }}</SelectValue>` (`selectTriggersRenderLabelsThatChangeThemselves.test.ts`).

**Bars that fit** (`components/layout/bar/`, `lib/barFit.ts`). The top bars (`WorkbenchBar` and every
view's bar in it, `AppHeader`), the side panels' headers (`PanelHeader`) and Verify's middle column
(`SentenceBar`) are *fitting bars*: one
line at any width, nothing wraps, spills or overlaps. A bar calls `useFittingBar(el)`; its content
declares itself as `BarItem`s with a priority (higher stays longer), optionally a compact form (the
default slot gets `{ compact }`, so the content stays mounted: Compile without its word, the build
status as its counts, the layout switch as icons with tooltips, Verify's filter tabs as one select,
BibTeX/Cite as icons), optionally a menu form (`#menu`, shown in the bar's "…", `BarMore`) and `flex`
(a title that truncates down to that many px). `BarAction` is the common case: an icon button in the
bar, a menu item in "…". Entries that always live in "…" go in `BarMore`'s slot. Room is made lowest priority first, each item compact before it leaves
(`barSteps`); an item without a menu form leaves only when it is `hideable` (information such as who
else is here, a state pill). The bar measures its content's natural width (direct children; a
`data-bar-group` row counted by its children; `data-bar-min` items at their minimum or whole text)
against its content box (`clientWidth` minus padding, so the transparent borders `v-titlebar-inset`
adds beside the installed app's window controls count as taken) and takes a step while the content
is wider, gives the last one back once the room also holds what that step saved (measured when it
was taken). In `WorkbenchBar` everything that may shrink sits in one `flex-auto min-w-0` group, so
only the `flex` items truncate; "…" and the chat toggle keep the right end. Bars whose content is
fixed and known (the PDF toolbar, the Review panel's filter bar, the Problems head) fold by
container queries instead. Guards: `aBarMakesRoomLowestPriorityFirstCompactBeforeHidden.test.ts`,
`aTopBarKeepsOneLineByFoldingItsLeastImportantItems.test.ts` (measured widths),
`top-bars-stay-one-line-at-every-window-width.spec.ts` (768–1400 px, the desktop shell; no bar spills,
no item outside its bar or overlapping another).

**Find in page** (`components/common/find/`). Monaco and the PDF reader search themselves; every
other viewer with text wraps its content in `Findable`: the web link's text layer, a report, the paper reader's structure panel. Ctrl/Cmd+F opens the shared
`FindBar` (the PDF reader's `PdfSearchBar` is the same bar plus its no-text-layer note) only while the
scope has the keyboard (`useKeyboardOwner`, shared with the PDF reader: focus inside, or the last click
inside and focus on the page; the scope is `tabindex="-1"` so a click on its text focuses it), so
Ctrl+F in the editor, the chat or elsewhere stays theirs, and an inner scope wins over an outer one
(`defaultPrevented`). Matches are searched in the scope's text nodes joined (`lib/findText.ts`), so a
hit may run across a web page's sentence spans; case is ignored, the query is literal. They are drawn
with the CSS Custom Highlight API (`::highlight(find-match)`, `::highlight(find-current)` in
`index.css`, amber like Monaco's find), which leaves the DOM that Vue owns untouched; without the
API the current hit becomes the page's selection. Text that changes under an open bar (a layer that
loads, a re-render) is searched again, the position kept. Not searched: the HTML artefact's frame
(the frame is sandboxed without same origin and nothing comes back from it, `HtmlArtefactViewer.vue`;
the browser's own find reaches into it once it has focus), CSV tables and JSON trees (rows load in
blocks as they scroll and the tree opens lazily: a search there needs the server, not the DOM).
Guards: `ctrlFFindsInsideAViewerAndLeavesTheRestOfThePageAlone.test.ts`,
`findTextMatchesAcrossInlineElementsIgnoringCase.test.ts`.

**Stacking: one scale** (`index.css` `--z-*`, `lib/layers.ts`). Every z-index that decides what
floats over what comes from one ordered list, used as `z-(--z-<layer>)`:

| Layer | Value | What |
|---|---|---|
| `raised` | 10 | a part lifted over its siblings inside one component (row overlay) |
| `sticky` | 20 | sticky headers of a scroller (the Review panel's file groups) |
| `scroll-thumb` | 30 | drawn scrollbars of page boxes (`ScrollThumbLayer`) |
| `panel` | 40 | side panels that overlay the content (drawers) |
| `dialog` | 50 | modal dialogs and their veil |
| `popover` | 60 | popovers, menus, select lists, floating toolbars (editor selection menu, PDF selection popover, chat mention list) |
| `tooltip` | 70 | hints (reka tooltips, the LaTeX math preview) |
| `toast` | 80 | notices that outlive the page under them |

Dialogs sit under popovers and tooltips because a dialog opens selects, menus and tooltips of its
own. The `ScrollThumbLayer` has no box of its own (`display: contents`), so a tooltip next to a
scrolling list is never drawn under the list's thumb: each bar is a fixed element with its own
z-index, `thumbZ(surfaceZ(box))`: the z-index of the box's outermost positioned ancestor that sets
one (the surface it sits on, e.g. reka's popper wrapper or a dialog); page boxes get
`--z-scroll-thumb`, a box on a surface at or above that layer gets surface + 1 (a dialog's list
over the dialog, a select's options over the select, still under the next layer). Because the bars stand outside the dialog or popover whose box they
scroll, the layer keeps a press on such a bar from reaching the document, where reka would take it
for a press outside and close the surface (guard: the browser test
`dragging-a-dialogs-scroll-thumb-scrolls-it-and-keeps-it-open.spec.ts`). A raw z-index
(`z-10`, `z-index: 2`) is fine for ordering siblings inside one component and must stay below
`--z-scroll-thumb`. Guard: `theStackingScaleKeepsTooltipsAndPopoversAboveScrollThumbs.test.ts`
(the scale is complete and ordered, the overlay kit uses it, no raw z-index at or above the
scroll-thumb layer).

**Syntax highlighting** (`editor/monaco/setup.ts`). A file's name decides its language everywhere:
project editor, source viewer, diff, the phone's file viewer (`languageOf`). Most languages use Monaco's
own grammars. For those Monaco lacks (Haskell, Makefile, Nix, Vue, …) `textmateLanguages.ts` lists VS
Code's grammars from `@shikijs/langs`, and `textmate.ts` runs them as Monaco tokenizers, translating
their scopes to the token names of `theme.ts`; Shiki's own themes are not used. TOML, MATLAB and OCaml
have small grammars of our own (`ownGrammars.ts`). A grammar loads with the first file of its language;
Shiki's are in `assets/grammars/`, which the service worker does not precache. A new one needs a line in
the table and a checked licence ([Licensing](./licensing#syntax-grammars)).

**Monaco's own widgets** (`editor/monaco/monaco.css`, `theme.ts`, `hintLayer.ts`). The editor's
themes are built from the app's tokens, and its widgets are drawn like the app's: find/replace and
hovers as popovers, the context menu as a dropdown menu, and button hints (find widget, toggles) as
tooltips. Two placements matter. Monaco's hover service puts its hints into the layout service's
container, which in the standalone editor is the editor's host. That host clips, so a hint at the
editor's top edge was cut off and laid over its own button, and it flickered open and shut as the
pointer moved between them. `setup.ts` points that container at one fixed, pointer-transparent
`monaco-component` layer on `<body>` (`--z-tooltip`). The context menu renders in the page
(`useShadowDOM: false`), not in a shadow root, so the stylesheet reaches it; its colours also come from
the theme's `menu.*` entries. The find and replace boxes are drawn like the app's `Input`
(`--input` border; on focus a `--ring` border and 3 px ring). The annotation selection menu opens only
while the text has the keyboard, so it never covers the find widget whose match it would otherwise
react to (`theSelectionMenuStaysAwayFromTheFindWidgetsMatch.test.ts`). Guard:
`monacoHintsAndMenusRenderOutsideTheClippedEditorInTheAppLook.test.ts`.

## Mobile shell

Below 768 px the app uses a shell of its own (ADR 7, `components/mobile/`); tablets and small
laptops keep the desktop shell. One `matchMedia('(max-width: 767.98px)')` in `lib/viewport.ts`
(`useViewport()`, a shared read-only `phone` ref) decides. While it matches, `<html>` carries the
class `phone`, so the `phone:` Tailwind variant (`index.css`) also reaches sheets and menus portalled
to the body. Routes, stores, API calls and deep links (`?thread=`, `?claim=`, `?item=`) are the same
in both shells. Only the shell and some screens differ; panel *contents* are shared, so a feature
lands in both: the thread card, the claim controls, chat turns, the PDF viewer, Literature and
Sources lists.

**Shell.** `ProjectWorkbench` hands a project to `MobileWorkbench` on a phone. It provides the same
`EditorSession`, editor context and project shell (`createProjectShell`) as the desktop workbench,
so the stores and deep-link handling run unchanged. Each project route shows one screen:

- A phone screen of its own (`SCREENS`): PDF, Review, the paper reader, Chat, Claims (`verify`), Files.
- Otherwise `MobileScreen`: a top bar over the desktop panel (`PANELS`: Literature, Sources,
  Git & history, Share) or the route's own view.

`tabs.ts` maps routes to the five tabs (PDF · Review · Literature · Chat · More). It also redirects
what a phone cannot show:

- `/p/:id` opens the PDF tab, or Literature when the project has no manuscript.
- A notification's `files?thread=` opens the PDF tab with the thread's sheet.
- Search opens the PDF tab.

Review is a child route (`review`); on the desktop it is the rail's Review panel (ADR 11).

- **Top bar** (`MobileTopBar`, 52 px plus the safe area): back (up one level or to the project
  list), title and subtitle, the bell (`MobileBell`), and one context action. Outside a project the
  project list puts the logo and the account (`MobileAccount`) in its place.
- **Tab bar** (`MobileTabBar`): slim, modelled on Note's bottom navigation: a 48 px bar above the
  safe area, 20 px icons, each tab a transparent 44 px target with a small pill behind the icon that
  marks the active tab (its background only). Icons only, with an `aria-label`; the name shows as a
  tooltip on long-press. Review carries the unread badge.
- **Keyboard** (`keyboard.ts`): the bar hides only while the on-screen keyboard is up. No browser
  fires an event for the keyboard; every one takes its height off the screen, either from the visual
  viewport (Safari, Chrome on Android) or from the whole window (browsers that resize the page). So the
  keyboard counts as up while a text field has the focus and the visible height is a keyboard's height
  (`KEYBOARD_MIN_PX`) below the tallest the window has been at its width (browser bars coming and going
  take less; a turn starts over). A tap into a text field alone does not count: in a desktop browser's
  phone emulation, with a mouse in a narrow window or with a hardware keyboard no keyboard comes, and
  the bar has to stay. Focus set by code and checkboxes or buttons do not count either. The
  bar comes back `KEYBOARD_SETTLE_MS` after the field lost the focus, so a tap on a send button under
  the field lands before the bar moves the layout. Guards: `theTabBarHidesOnlyWhileTheKeyboardIsUp.test.ts`,
  `mobile-the-tab-bar-is-slim-and-stays-while-the-chat-opens.spec.ts` (the spec raises the keyboard by
  taking the height off the window, `onScreenKeyboard` in `e2e/mobile.ts`).
- **More** (`MoreSheet`, rows from `SheetRows`) holds Claims, Files, Git & history,
  Share & members, Sources, project settings and settings.

**Sheets** (`ui/sheet`). Threads, review items, citations, figures, menus, the page's review items,
chats and the account open in one bottom sheet on reka Dialog. It has:

- a drag handle; swipe down to close (`sheetDrag.ts`): a sheet let go far enough leaves downwards
  from where the finger left it, it never jumps back up first;
- a focus trap that gives the focus back on close;
- safe-area insets and the `motion-sheet` role;
- `full` for full-height sheets.

A sheet is a dialog on the stacking scale (`--z-dialog`). Settings and project settings
(`SettingsFrame`) open as full sheets with their sections as a scrolling pill strip.

**Screens.**

- **PDF.** `MobilePdfTab` shows the latest build full width (pinch zoom from `usePdfZoom`). Below a
  touch selection the viewer shows its menu: Comment · Claim · Suggest. A draft opens in a sheet.
  The draft reads the source from the server (`readSource.ts`) because no editor is mounted. Faint
  marks follow the Review filter, and tapping one opens its thread. A chip "N on this page" lists
  that page's items in a sheet.
- **Review.** `ReviewTab` lists what waits, in reading order (`reviewList.ts`). One slim band over
  the list holds its filter: the switch Comments & suggestions (default) · Claims · All at the start,
  "open only" as an icon toggle at the end (pressed while on, its name on long-press; it was a lone
  text button in the top bar). A row opens `ReviewItemSheet` with the desktop Review panel's expanded row (`ReviewItemBody`).
- **Literature reader.** `MobilePaperReader` shows **Text** (default) or **PDF**. Text comes from
  `GET /api/projects/{pid}/papers/{paper_id}/text` (members only; `access/items.reading_text`).
  It returns the analysis's sections, paragraphs with their sentences, figures, tables and equations
  in reading order, without the references. `PaperText` reflows them:
  - Every sentence keeps its `data-text-key`, so `?item=` scrolls to it.
  - Figures and tables are placed by page (`readerText.placeFloats`) and open full screen.
  - Sentences that a claim cites get numbered evidence pills (`evidenceMarks`).
  - "Ask the agent" starts a chat scoped to the paper.
  - The Text | PDF switch and "Ask the agent" share one 44 px band above the paper (`ReaderBar` in a
    `MobileBand`): the shared segmented switch and a 28 px outline button, drawn small with full
    targets (**Touch** below), instead of a tall band above and a button bar below.
- **Chat.** `MobileChat` and the desktop `ProjectChatView` share their logic (`useProjectChat`).
  Chats and reports sit behind a button in a sheet, and a citation opens `CitationSheet`. The
  composer has a send button on phones.
- **Claims.** `MobileVerify` shares the queue and history (`useVerifyQueue`, `useVerifyHistory`).
  A tapped claim opens its screen on top (`?open=1`) with one tap: the tap only pushes
  `?item=…&open=1`, and the selection follows the address (a sync watcher). Selecting first made
  `useVerifyHistory` replace the address with the new item, and that later navigation cancelled the
  pending push, so the first tap only selected the row. The queue's filter is a 28 px select in a
  `MobileBand`. `MobileClaim` has the tabs Claim · Evidence · PDF (the segmented switch in a band, as
  in the reader) and the decisions in a 44 px footer of 28 px buttons; on the Claim tab members *Check
  now* (*Checking…*, then the verdict or why it failed) and see the original wording. Validation groups,
  the checker-status and file filters, *Citations without claim*, adding, suggesting and removing
  evidence, deleting and re-attaching stay on the desktop. Share-link guests read the queue (More →
  Claims) without the decisions.
- **Files.** `MobileFiles` shows the project's tree (`MobileFileTree`: `buildTree` and `visibleRows`
  as on the desktop, folders first and indented, a folder row a disclosure button that folds on tap;
  all start closed, the open ones are remembered as on the desktop). A file opens by its kind: text
  read-only with line numbers and find, coloured like the editor (no editor on a phone: Monaco's
  colorizer alone, `editor/monaco/colorize.ts`, tokenizes it in Monaco's lazy chunk and returns
  escaped HTML per line; the text shows plain until it is done), a PDF in the same `PdfViewer` as the
  PDF tab (`touch`, pinch zoom, find), an image as a picture, anything else with its download. All
  of them come from the file's `raw` route, so no endpoint is new.
- **Literature.** The desktop panel across the screen (`RelatedPanel`); its paper count moves into
  the top bar's subtitle (`MobileScreen`), as Verify shows its progress there, and the panel band,
  left without actions on a phone, is not drawn (`PanelHeader`).
- **Projects.** `MobileProjectsHeader` adds a search, the tag chips and an "Archived" chip.
  `ProjectRow` becomes two lines with an unread pill. Its menu opens from "…" or a long-press.

**Touch.** On a phone a control is *drawn* at its compact desktop size (a 28 px segmented switch of
24 px segments, 28–32 px buttons and selects) and *takes* a finger over at least 44 × 44 px. One rule in
`index.css` does it for every control: a transparent `::after` centred on the control, as large as the
control and never smaller than 44 px either way (the control is `position: relative` in the base
layer, so `absolute` and `sticky` utilities still win). A tap on it is a tap on the control, nothing
around it moves, and the focus ring stays on the drawn box.

The box itself does not grow (`min-height`/`min-width: 44px` would make every switch a 56 px band and
every small button a slab), and the hit area needs no markup: `Segmented`, `Button`, `SelectTrigger` and
every hand-made button get it unchanged, and the desktop is untouched (the rule hangs on `.phone`).
Its costs, and how they are kept in check:

- **Room.** The hit area reaches 8–10 px past a compact control. A box that clips (`overflow`, a
  sheet's rounded corner, a scroller's edge) cuts it off, and a later neighbour closer than 44 px
  centre to centre covers it. So compact controls sit in 44 px bands (`MobileBand`; `PanelHeader`
  and the projects' chip row are 44 px on a phone) and icon buttons side by side keep 12 px between
  them on a phone (the PDF toolbar, the add-paper bar, a thread's edit · delete · resolve).
- **Own `::after`.** A control that draws one (a row's stretched link, `after:` classes) is left out.
- **Text fields** cannot carry an `::after` (replaced elements); they keep a 44 px box, as text
  fields on phones do. So does a control that clips its own content (`truncate`, `overflow-*`).
- **Number boxes** drop their stacked 14 px arrows on a phone; its keypad types the number.

Left out of the rule: switches and checkboxes, whose 44 px row is the target; targets inside running
text (`data-inline-target`: citation chips, evidence pills), so a line keeps its height; the PDF's
page layers. The coarse-pointer rule of the base layer (tablets in the desktop shell grow their
controls to 44 px) does not apply on a phone.

Hover-only affordances get a tap equivalent:

- Every reka tooltip opens on long-press on a phone (`ui/tooltip/TooltipTrigger.vue`,
  `lib/longPress.ts`). A hint never hangs: only keyboard focus opens one (the provider's
  `ignoreNonKeyboardFocus`), so the focus a closing sheet or dialog hands back to its trigger, or a
  tap's late focus, does not; any touch closes a hint that is open. Guard:
  `mobile-a-sheet-swiped-away-leaves-downwards-and-its-trigger-shows-no-hint.spec.ts`.
- A row's hover actions are revealed by a "…" button or a long-press on the row
  (`RowActionsToggle`, `data-actions-open`).
- Hover-only buttons elsewhere are shown (`phone:opacity-100`).

Guards:

- `aProjectOpensInTheMobileShellBelow768Px.test.ts`
- `theTabBarShowsIconsOnlyAndNamesEachTabForScreenReaders.test.ts`
- `aSheetTakesTheFocusKeepsItInsideAndGivesItBack.test.ts`
- `theReviewTabListsWhatWaitsInReadingOrder.test.ts`
- `aPaperReadAsTextPlacesFiguresByPageAndNumbersItsEvidence.test.ts`
- `test_a_phone_reads_a_paper_as_text_with_its_sentence_keys.py`
- the Playwright `phone` project (390 × 844, touch), which runs only the `mobile-*` specs. Among them
  is `mobile-every-screen-fits-the-phone-and-every-target-takes-a-finger.spec.ts`: on every screen
  and sheet, no horizontal overflow, nothing outside the viewport, and every control's EFFECTIVE
  target takes a finger: `elementFromPoint` across the 44 px disc around its centre reaches the
  control (so a clipped or covered hit area fails, whatever the drawn size).
  `mobile-switches-and-buttons-are-drawn-compact-and-still-take-a-finger.spec.ts` checks that the
  switches, the Verify filter, the claim's buttons and the reader bar are drawn at most 32 px high in
  bands of at most 48 px, that "open only" sits in the Review band, and that the Literature count is
  the subtitle.

## Installed app

The app can be installed from Chromium-based browsers (`frontend/public/site.webmanifest`, the
service worker in `frontend/src/sw/sw.ts`). The installed app is called **SQA Paper** (the OS's app
name; inside the app the no-product-name rule still holds) and asks for **Window Controls Overlay**
(`display_override`, falling back to a standalone window): the OS's window buttons sit in our own
top row instead of a separate title bar.

- **The top row is the title bar.** `--top-row` (36 px) and `--shell-top` (the 4 px above it) in
  `index.css` become the OS title bar's height and 0 under `@media (display-mode:
  window-controls-overlay)`; `TOP_BAR`, `SHELL_PAD`, the rails and `RailLogo` use the variables, so
  outside the installed app nothing changes.
- **Dragging.** The top bars and the logo's cell carry `titlebar-drag` (`app-region: drag`); their
  links, buttons and inputs stay clickable (`no-drag`).
- **Clear of the buttons** (`components/layout/windowControls.ts`). The top row is several bars (one
  per workbench column), so each bar carries `v-titlebar-inset`: it measures where the bar is and adds
  a transparent border at the end that would run under the buttons (Windows and Linux: the right;
  macOS: the left). On macOS the rail's logo moves right of the buttons (`logoShift`); its cell stays a
  drag area under them. The geometry follows `windowControlsOverlay`'s `geometrychange`; the user
  can still switch the overlay off from the window's menu (then it is a standalone window).
- **Colours.** `theme_color`, `background_color` and `<meta name="theme-color">` are the desk's colour,
  and the meta follows the light/dark choice (`DESK_COLOR` in `stores/settings.ts`), so the window
  frame and the splash match the app instead of the logo's blue.

## Long PDFs and margins

A 400-page PDF, a file with 300 comments or a queue of 1000 claims must not cost more than what is
on screen. Measured on a 400-page PDF (dev server): the viewer used to mount 400 page components
(400 page proxies, observers and text-layer hosts), extract the text of all pages at load and look
for the current page by measuring the pages one by one on every scroll frame; the first page
appeared only after all of that had been set up (seconds), and fast scrolling dropped most frames.

**PDF viewer** (`components/pdf/`). Every page keeps a box in the column, so the scroll height and
the scrollbar (`ScrollThumb`) are those of the whole document from the first frame, but only the
pages within two viewport heights of the view are `PdfPage` components (`pageWindow.ts`,
`usePageWindow.ts`); the others are plain boxes of the same size and look (`data-page`,
`data-page-placeholder`). The window is computed, not measured: page sizes at scale 1 (page 1's
box until a page's own is known: from its proxy when it mounts, or from the search index), the
zoom, the gap and the padding give every page's top (`pageTops`), and a binary search gives the
window and the current page on each scroll frame — no layout reads. Pages of the citation focus
and the active search hit stay mounted wherever the reader is (their component remembers that it
has scrolled to them). A mounted page still rasterises only near the view and gives the raster
back when it leaves (IntersectionObserver, 150 %). The search index (the text of every page) is
built when search is first opened (`ensureText`), not at load. pdf.js has no cheaper source of
all page sizes than one `getPage` per page, so sizes arrive with the pages instead. Scans need decoders
pdf.js keeps as WASM files of their own (JBIG2 and CCITT fax, JPEG 2000); `imageDecoders.ts` hands it their
hashed addresses, and they load with the first image that needs one. Without them the images are left
out and a scanned paper is blank pages. Every page has
one gap around it (`PAGE_GAP`, the column's padding too): a fitted page has one at each side, a
document opens with page 1 one gap below the toolbar (scroll 0), and a page jump keeps one gap above
its page instead of aligning the page's edge flush with the toolbar. A viewer that ends inside a
column rather than at the sheet's edge (`framed`: the Claims area's manuscript PDF, details below it)
keeps one more gap of the grey desk under its window, so a page cut off at the bottom reads as cut
off by the window, not as a page that runs on (the owner's report, 2026-12-20); viewers that fill
their sheet end at its edge as before.

**Revealing a place** (`reveal.ts`, `revealGoals.ts`). The source mark of the selected review item
or Verify sentence and a citation's evidence are brought into view in two steps that repeat until
they settle: the page is jumped to (its box exists even when it is not mounted), then the mark is
located — its SyncTeX boxes on the page's box, its painted boxes once the page is rendered — and
scrolled to; it is checked again after 0.45, 0.9 and 1.6 s and whenever page sizes or the zoom
change, and put back if the layout moved it more than 48 px. A mark at the very edge of the view
counts as not shown. Only the reader's own wheel, touch, drag (a pointer that moved, not a click)
or scroll key stops this; Verify's queue keys (V/R/S/←/→ while the PDF has the focus) and the
viewer's own scrolling do not. A page jump's late re-alignment (0.2 s after it, `reveal.jumped`)
yields to a settling reveal and to the reader scrolling meanwhile (a reader who scrolled right after a
document opened was thrown back to page 1), and a rebuild checks the mark again unless the reader has
scrolled since. **A document opening at a mark** (Verify switched to the PDF, a pane mounted with
a selected item) does not scroll there: its pages stay hidden (`opening` in `PdfViewer`) until the
mark is drawn (`exact`, its painted boxes; the SyncTeX estimate may be one line of a sentence that
spans several), are centred on it at once and then shown, at most 1 s later (then at the estimate),
or as soon as the reader scrolls. Later marks in the open document scroll there smoothly
(`aJustOpenedPdfShowsItsMarkAtOnceAndLaterMarksScrollThere.test.ts`).

**Review panel** (ADR 11; `annotations/panel/`, `lib/annotations/reviewPanel.ts`). Comments, claims
and suggestions are a side panel of the project rail (section `review`, after Search), not a column
between the editor and the PDF: the editor and the PDF keep their width. `reviewMargin.open` means "the Review panel is the side panel on screen":
the workbench sets it from the route's section and the side panel's state, and registers an opener
(`reviewMargin.attach`) through which `setOpen` goes, so a Ctrl/Cmd+click on a highlight, a PDF mark,
a draft or a deep link switches the side panel to Review (`router.push(to("review"))`). Nothing opens
it by itself. `useReviewPanel` derives the items: the scope (*This file*, the default, or *Document*;
the *PDF* layout always the document), the mode (`reviewMode`: cards level with the editor in *This
file*, with the PDF in the *PDF* layout while the PDF is in this tab, rows by file otherwise), the
reading order shared with the phone's Review tab
(`inReadingOrder`: files in the order the shown build typesets them, `fileRanks` from its positions
via `useFileRanks`, then by path; then by offset), the pinned group (orphans; in the *PDF* layout the
items the PDF does not place, from `pdfShows`, which the PDF pane fills), and watchers that keep the
focused row listed, open and in view (in *This file*, an item of another file focused from elsewhere
opens its file). A row click focuses the item and, in the source layouts,
opens its file at the passage with `openFile(…, { keepFocus: true })` (`applyReveal` selects without
focusing the editor); in the *PDF* layout the focus alone moves the PDF (the review mark). The
expanded row is `ReviewItemBody`, which the phone's item sheet uses too. The rail badge
(`ReviewBadge`, the rail item's `badge` slot) counts `attentionCount`: open comments, pending
suggestions and claims whose review needs work. Guards: `theProjectRailHasAReviewPanelAfterSearchWithABadge.test.ts`,
`theReviewPanelListsTheDocumentsItemsByFileInReadingOrder.test.ts`,
`theScopeToggleShowsOnlyInTheSourceLayouts.test.ts`, `clickingAReviewRowExpandsItAndRevealsItsPassage.test.ts`,
`ctrlClickingAHighlightSwitchesTheSidePanelToReview.test.ts`,
`theEditorAndThePdfKeepTheirFullWidthWhileReviewItemsAreListed.test.ts`,
`theReviewPanelOpensThroughTheShellAndNeverByItself.test.ts`.

**Aligned cards** (ADR 11 §2a, ADR 5 §1). `AlignedCards` draws the cards of both aligned modes: the
layout (`marginLayout.ts`: each card at its line, overlapping ones stacked downward with a connector,
the focused one expanded on its line), the band (`marginWindow.ts`: only cards within a screen of the
view are in the DOM, plus the focused one, the one being re-attached and a drop target), measured
heights (`useCardHeights`, folded and expanded apart) and a geometry (`margin/geometry.ts`):
`editorGeometry` over `useMarginGeometry` (the active file's Monaco line tops, its scroll and layout
events) or `usePdfGeometry` over `pdfRail`, which the PDF pane sets while it shows the PDF (the
viewer's page tops and zoom, `places` by item key). The geometry's `offset` is measured from screen
rects (the editor's DOM node or the PDF scroller against the cards' box), so the cards line up from
the side panel on the left, below its header and the pinned rows. A card is `ReviewItemBody` with
`expanded` while focused. Guards: `inThisFileTheReviewCardsLineUpWithTheirPassages.test.ts`,
`marginCardsStackBelowOverlapsAndFocusSitsOnItsLine.test.ts`,
`marginCardsOutsideTheBandAreNotRenderedButTheFocusedOneIs.test.ts`,
`aCardKeepsItsFoldedAndExpandedHeightsApartWhenFocusMoves.test.ts`,
`aPdfRailCardFollowsItsPlaceThroughZoomAndWalksInPdfOrder.test.ts`.

**Drafts in a popover** (ADR 11 §4). *Comment* and *Suggest edit* (`POPOVER_DRAFTS`) start a draft with
`at`, a function that returns where its passage is on screen: `editorDraftAnchor` (editor/draftAnchor.ts)
from Monaco's scrolled position, null while the passage is out of view; `rectDraftAnchor` around a
PDF selection's rectangle, read before the selection menu closes. `DraftPopover` (mounted once in
`EditorWorkspace`, teleported to the page) shows such a draft at its passage, below it or above when
there is no room, placing itself every frame while open, and takes the keyboard (back to where it was
on close). A draft without `at` (*Link claim…*, *Needs evidence*, the PDF window) opens at the top of
the Review panel and switches the side panel to it (`startDraft`). Guard:
`aCommentFromASelectionIsWrittenInAPopoverAndTheSidePanelStays.test.ts`.

The Review panel's filter (`reviewMargin.filter`, `lib/annotations/margin.ts`) is a set of kinds, not one
choice: the chips toggle independently, the last kind cannot be switched off, and each project starts
with `DEFAULT_MARGIN_FILTER` (comments and suggestions; claims carry their evidence and are the
Verify view's business). An item of a hidden kind that gets focus adds its kind (`reveal`), and so
does picking a validation group (claims). Guard:
`theReviewMarginShowsCommentsAndSuggestionsUntilClaimsAreChosen.test.ts`.

**Review items in the PDF** (ADR 5 §2, §6, carried over by ADR 11). While the Review panel is open,
the PDF pane places every item (`usePdfPlaces`, `lib/annotations/pdfPlaces.ts`): the position build's
exact item positions by anchor id, else SyncTeX on the anchor's source lines; files that are not open
are read from the server once per version (`useDocumentTexts`), which also lets the PDF mark the
focused item of a closed file. Positions and SyncTeX are loaded only while the panel is open
(`usePdfSources`). Every listed item's passage is marked faintly in the PDF (`useItemMarks`,
`itemMarkOf` in `reviewMark.ts`: the same exact-else-word mark as the focused item's, `PdfViewer` prop
`items`). The highlight layer takes no pointer events, so text stays selectable: `PdfPage` keeps the
painted boxes and hit-tests the pointer itself (`markKeyAt`, the smallest box wins), emitting
`itemHover` (sets `hoveredItem`, which marks the row) and `itemClick` (only when no text is selected;
opens the row). A draft from a PDF selection (`useSelectionDrafts`) opens in the popover at the
selection (*Comment*, *Suggest edit*) or in the panel; either way its file is opened with `openSource(path, { background: true })`, which opens the tab in the collapsed source pane
without leaving the *PDF* layout (the draft's anchor needs the live Y.Text).

Guards: vitest `onlyAWindowOfPdfPagesIsMountedAndPlaceholdersKeepTheHeight.test.ts`,
`aMarkIsScrolledIntoViewUntilItSettlesOrTheReaderTakesOver.test.ts`,
`aDraftFromAPdfSelectionOpensItsSourceInTheBackground.test.ts`; e2e
`long-pdfs-margins-and-queues-render-only-what-is-in-view.spec.ts` (counts, not timings: bounded
page components for a 400-page PDF, bounded Review panel DOM per row, a later page's mark in view in Verify).

## Diffs

Every text diff the UI draws goes through one helper, `lib/text/diff.ts` (backend counterpart:
`ydocs/service.py` `diff_edits`). Its users: the suggestion preview (`DiffPreview`) and the editor's
hover card (`diffMd`), the git history's changed lines (`DiffView` over `lib/writing/diff.ts`), and a
web link's changed blocks (`WebSourceDiff` over `blockDiff`).

- **Only what changed is marked.** Tokens are words, LaTeX commands, single punctuation marks and
  whitespace. The common start and end come off before the LCS, so the cap (`MAX_TOKENS`, 400 per
  side) applies to the changed middle only: a one-word edit in a long paragraph stays one word. Shared
  runs of at most two characters between two changes (a space, a comma, "of") are folded into them,
  so a rewritten phrase reads as one removal and one insertion. The hover card ignores whitespace
  changes (Markdown cannot show them).
- **Context is clipped** (`clipContext`): a long unchanged stretch keeps about 40 characters next to
  the change, cut at a word, with "…" for the rest, so a clamped preview always shows the change.
- **Replaced lines show their changed words** (`pairedChanges`): in a run of removed lines or blocks
  followed by added ones, the k-th removed and the k-th added are diffed word by word when they share
  at least 40 % of their characters; otherwise both are shown whole.
- **Diff text wraps** (`diff-text` in `index.css`: `white-space: pre-wrap; overflow-wrap: anywhere`),
  never scrolls sideways; on a phone the git diff keeps one line-number column.

Guards: `aTextDiffMarksOnlyWhatChanged.test.ts`, `aDiffWrapsOnANarrowScreen.test.ts`.

## Zoom and links

**Zoom** (`usePdfZoom.ts`, `zoomAnchor.ts`). Every zoom keeps a place of the document where it is on
screen: Ctrl+wheel, a trackpad pinch (Chrome and Firefox send it as Ctrl+wheel, Safari as gesture
events) and a two-finger touch pinch the place under the pointer (the fingers' midpoint), the
toolbar's buttons, *Fit width* and Ctrl+plus/minus/0 (while the viewer has the keyboard) the centre
of the view. The place is held as a share of its page's box, not of the whole column: the gaps
between pages do not grow with the zoom and narrow pages are centred, so a share of the column
drifted by a gap per page above. After the zoom the column is laid out again (next tick) and the
scroller is moved so the place is back under the pointer. Wheel steps are gathered per frame.
Guard: `zoomingKeepsThePlaceUnderThePointerWhereItIs.test.ts`.

While a zoom runs, a page CSS-scales its last raster (the bridge) and re-rasters a few times a second
(`PdfPage.vue`). A new raster lands before its text layer, and the marks (evidence, review items,
search hits) are repainted only after that layer; until then the mark layer scales the boxes painted
for the old raster onto the new one (`markScale`), so the marks stay on their words in every frame.
Guard: `a-mark-on-a-pdf-page-stays-on-its-words-in-every-frame-of-a-zoom.spec.ts`.

**Links** (`pdfLinks.ts`, `PdfLinkLayer.vue`). The viewer drew no annotations at all, so the
links hyperref puts into the manuscript (citations, `\ref`, the table of contents, `\url`) and
those of a paper's PDF were dead text. Each mounted page reads its link annotations once
(`getAnnotations`) and draws them as boxes over the text layer, placed as shares of the page so
they follow every zoom without a relayout. A web address (only `http:`, `https:`, `mailto:`) is a
real link into a new tab (`noopener noreferrer`); a link into the document (a named destination
such as `cite.knuth84` or `section.2`, or an explicit one) is resolved to its page and top
(`resolveDest`: `/XYZ`, `/FitH`, `/FitBH`, `/FitR`; whole-page kinds mean the page's top) and the
viewer scrolls it to the top of the view, one page gap above it. Following a link is the reader's
own move (a pending reveal stops). A click on a link does not reach a review item's mark under it.
Guard: `aPdfLinkScrollsToItsDestinationOrOpensItsAddress.test.ts`; e2e
`writing-pdf-links-lead-to-their-destination-and-citations-show-their-paper.spec.ts`.

**Citation cards** (`components/editor/pdf/citeHover.ts`, `projectCiteHover.ts`, `PdfCiteCard.vue`,
`pdf/hoverCard.ts`). Hovering a citation in the manuscript PDF (the editor's and the Claims area's,
both wired through `useProjectCiteHover`) shows the cited paper as the editor's hover over a
`\cite` key does: both read the bibliography entry through `citeCardOf` (`latex/citeCard.ts`;
title, authors · year · venue, *Open in Literature* for a project paper), the editor as Monaco
markdown, the PDF as a card under the citation. Which key a citation stands for comes from
hyperref's link to the named destination `cite.<key>` (biblatex: `cite.<refsection>@<key>`), which
the viewer emits as `linkHover`. A document without hyperref has no links: the bracketed label under
the pointer ("[10]", "[3, 4]", "[Knu84]") is inverse-searched with SyncTeX and the one `\cite` on
that source line gives the keys; with several `\cite`s on the line there is no card rather than a
guessed one, and author-year citations are not recognised. The card shows after the pointer rested
300 ms (at once when moving from one citation to the next), stays 300 ms after it left so the
pointer can reach its action, and goes at once on scroll or Escape. In the PDF window the card
comes from hyperref's links only and has no *Open in Literature* (the window has no project shell).
Guards: `aCitationInThePdfShowsItsPaperLikeTheEditorsHover.test.ts`,
`theClaimsPdfShowsACitationsCardLikeTheEditorsPdf.test.ts`; e2e as above.

**Comment cards** (`components/editor/pdf/itemHover.ts`, `PdfItemCard.vue`). While the Review panel
is open the editor's PDF marks its items faintly; pointing at the mark of a comment or suggestion
shows it in a card with the citation card's frame and timing (`PdfHoverCard.vue`,
`usePdfHoverCard.ts`) and the content of the editor's hover (`lib/annotations/hoverCard.ts`): author,
date, text, the latest replies or the change, *Show in the Review panel* and *Resolve*. Claims have no
card. A citation inside a commented passage shows its paper instead: one card at a time.
Guard: `aCommentInThePdfShowsItsThreadInACardLikeACitation.test.ts`.

**Reference cards** (ADR 12; `components/related/citations/`). The same idea for an *analysed* paper:
a marker like "[34]" in its PDF, or in one of its sentences shown as text, names entries of its
reference list (docs/develop/ingest.md, "Citations"). `PaperPdf` wraps `PdfViewer` wherever a paper's
PDF is shown (Literature reader, `ReaderColumn` of chat and reports, the Claims area's evidence pane,
the phone reader) and hit-tests the markers' boxes (`markersAt`, `lib/paperCitations.ts`) under the
pointer; `CitedText` draws a sentence with its markers as pills (`splitAtMarkers`: the number is the
pill, brackets and list commas stay text) in the Claims area's evidence list, the claim cards'
`EvidenceRow` and the phone reader's text. Both show one `ReferenceCard` per surface
(`ReferenceCardHost`, provide/inject: an inner host reuses the outer one's card), with the hover timing
of `pdf/hoverCard.ts`; a click pins it, Escape closes it, scrolling closes an unpinned one. A PDF link
on the marker (hyperref) still follows on click on the desktop; on a phone there is no hover, so a tap
on a marker opens the card as a bottom sheet instead. The card lists each reference (title, authors ·
venue · year, DOI / arXiv links out, the raw entry when parsing was thin) with *Open* (a project paper)
or *Add to Literature* (editors: by DOI, else arXiv id, else title, the add flow's lookups) and *Show
in the reference list*. A paper's markers and references are loaded once (`GET …/papers/{id}/citations`,
cached per project and paper; adding a paper drops the cache so matches update). Guests get no cards.
Guards: `aCitationMarkerReadsAloneAndSplitsItsSentenceIntoPills.test.ts`,
`hoveringAMarkerInAPaperPdfShowsItsReferenceAndALinkThereStillFollowsOnClick.test.ts`,
`anEvidenceSentenceShowsItsMarkersAsPillsWithTheSameReferenceCard.test.ts`.

*Add to Literature* on a card starts the quote search for the marker's sentence (`useAddCitedWork`,
`relatedApi.findQuotes`; docs/develop/ingest.md, "What a citation backs"): the card knows the sentence
(`ReferenceCardShown.sentence`: the PDF marker's, or `CitedText`'s `sentence` prop) and the claim when
it was opened from evidence. It polls the search (`followSearch`, `lib/citedQuotes.ts`) and says what
happened under the entry: searching, waiting for the PDF (the requester gets a notification), the
number of passages proposed to the claim, nothing found, failed. Found without a claim, it closes and
the reader opens at the best passage with `?also=` the others (`RelatedPaperView` marks them all as
item marks). A claim's proposals (`Claim.proposals`) are listed by `ProposalList` beside the checker's
own proposal in `ReviewControls` (claim cards, the Claims area, the phone): add as evidence (the
ordinary route, which drops the proposal), dismiss, open in the reader. Guards:
`addingACitedWorkFromACardSearchesItForTheCitingSentence.test.ts`,
`passagesFoundInACitedWorkAreProposedToTheClaimToAddOrDismiss.test.ts`.

