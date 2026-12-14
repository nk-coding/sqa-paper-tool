# HyLiMo diagrams

[HyLiMo](https://github.com/hylimo/hylimo) (hybrid live modeling) describes diagrams (UML class,
sequence, component, activity, …) in a textual DSL, SyncScript, and edits them from both ends: the
text, and the drawn diagram, where a drag rewrites the line of code that placed the element. A
project file with the extension **`.hyl`** (HyLiMo's own) opens in a hybrid editor, and the diagram
is written as a PDF into a project path of its choice, so LaTeX includes it like any figure. The
user side: [Diagrams](../guide/writing-diagrams).

The integration is adapted from note's `packages/plugins/hylimo` (same author, MIT) and HyLiMo's
own website editor (MIT); HyLiMo itself is used unforked, the published `3.0.0-alpha.2` packages
pinned exactly (an alpha: upgrading is a version bump plus a look at this page's protocol notes).

## Pieces

| Where | What |
|---|---|
| `lib/hylimo/diagrams.ts` | pure: which files are diagrams, the export target (header line), the template of a new diagram, staleness of a PDF |
| `components/editor/hylimo/language.ts` | the `hylimo` Monaco language: HyLiMo's Monarch grammar and language configuration (`@hylimo/monaco-editor-support`), registered by the Monaco loader with LaTeX, a few kB |
| `…/hylimo/HylimoEditor.vue` | the tab of a `.hyl` file, loaded with `defineAsyncComponent` from `EditorArea.vue`: `CodeEditor` (the ordinary project editor) and `DiagramPane` in a resizable split, remembered per project (`splitterSaveId(…, "hylimo")`) |
| `…/hylimo/server.worker.ts` | one HyLiMo `LanguageServer` per module worker, plus our request `sqa/renderPdf` |
| `…/hylimo/languageServer.ts` | the page's two workers and a small JSON-RPC client: relays HyLiMo's `remote/*` messages between them, answers `workspace/applyEdit`, shares them between every open diagram and stops them a minute after the last one closed |
| `…/hylimo/document.ts`, `providers.ts` | one editor's model on the server: incremental `didChange`, diagnostics as Monaco markers, graphical edits into the model, "show in source"; completion |
| `…/hylimo/DiagramCanvas.vue`, `canvas.ts` | HyLiMo's sprotty canvas (`@hylimo/diagram-ui`), read-only through sprotty's locker for viewers; the diagram config from the app's tokens and theme |
| `…/hylimo/render.ts`, `exporter.ts`, `useDiagramExport.ts` | source → PDF (HyLiMo's `DiagramEngine` + `PDFRenderer`) → upload to the target |
| `…/hylimo/sweep.ts` | the shell's pass that re-renders PDFs older than their source |

## The hybrid editor

The text side is not a second editor: it is `CodeEditor.vue` on the file's live Y.Text, so
collaborators, cursors, comments and Yjs undo work as in every text file (`languageOf` maps `.hyl`
to `hylimo`). `DiagramPane` waits for that editor in the session registry and binds its model to
the language server:

- **Language server.** HyLiMo wants two servers: the *primary* owns the documents, completion,
  diagnostics and the graphical edit protocol (its formatter is not wired: the project's Monaco
  build has no format action); the *secondary* lays diagrams out so a
  long layout never blocks typing. Both are the same worker module; the page makes the second one
  the secondary with `remote/setId` and relays `remote/notification` / `remote/request` between
  them. Our requests carry string ids (`sqa-<n>`), so they never collide with the servers' own.
- **Sync is incremental.** During a drag the server shifts the text ranges it is editing by the
  `didChange` ranges it receives (`TransactionalEdit.updateEngines`); a full-text change leaves them
  stale and every step inserts a new `layout { }` block. Monaco's changes are sent last-to-first,
  so applying them one after another is right.
- **Order.** After `initialize` notifications are posted synchronously: the `didChange` caused by a
  graphical edit must reach the server before the edit's `applyEdit` answer.
- **Graphical edits** arrive as `workspace/applyEdit`; the edit goes into the model with
  `executeEdits`, y-monaco carries it into the Y.Text, so a drag is a collaborative, persisted edit.
  A drag's steps land within Yjs' capture window and undo as one step; undo/redo over the canvas
  run the editor's Yjs undo.
- **Readers** (viewers, commenters, guests, generated files): the canvas refuses
  `TransactionalAction`, `RemoteUndoAction` and `RemoteRedoAction` through sprotty's
  `IDiagramLocker`; panning, zooming and selecting stay.
- **Colours.** The canvas follows the app theme: `--foreground` on `--background`, converted to
  hex, sent as the servers' `DiagramConfig` and again on every theme switch. HyLiMo's own CSS
  (`hylimo.css`, `toolbox.css`) is imported unmodified and fed the app tokens in `hylimo.css`.
  External fonts are off (a font URL would be a request leaving the house).

## The PDF

### Where the target is kept

Decision: **in the diagram's own text**, as a header line

```
// export: figures/architecture.pdf
```

a SyncScript comment, so HyLiMo ignores it. Only the leading block of blank and `//` lines is
read; without the line the PDF goes beside the source (`figures/arch.hyl` → `figures/arch.pdf`);
`// export: none` turns the export off; a target must be a valid project path ending in `.pdf`.
Paths are project-relative, the way `\includegraphics` in the main file reads them. The field in
the diagram bar edits exactly this line (one Monaco edit, so it is collaborative and undoable).

Alternatives that lost: a project-level mapping (table or settings key) would need a migration,
an API and a tool for agents, and would not follow the file through renames, copies, zips, git
pushes and the history; a sidecar file doubles every diagram. The header travels with the file,
agents set it with the ordinary file tools, and a diff shows it.

### Where it is rendered

Decision: **in the browser**, in the layout worker (`sqa/renderPdf` → `render.ts`): HyLiMo's
`DiagramEngine` lays the source out with the paper's colours (black on white, whatever the app
theme), `@hylimo/diagram-render-pdf` (pdfkit, loaded on the first export) draws one page sized to
the diagram with HyLiMo's 10 pt margin, the same two steps as HyLiMo's CLI. The PDF is uploaded
through the ordinary `POST …/files/upload` to the target path, so it is a project file like any
figure: git snapshots, zips, the history and compiles see it, and the server's automatic build
starts a few seconds later.

Server-side rendering would need a JavaScript runtime: the backend and compiler images have none,
and adding Node plus HyLiMo's packages (≈ 100 MB) to run a script for one feature was not worth it.
The cost of the browser: a PDF is only written while some member's browser has the project open.

### When it is written

- **Export button** in the diagram bar, any time.
- **After this browser's own edits**: 2 s after the last local change (a Y.Text transaction with
  `local`), if the text differs from the last export. Collaborators' changes are exported by their
  own browsers.
- **Sweep** (`sweep.ts`, shell): on opening the project, after `files` and `build` events (the
  server builds after every change, an agent's edit or a push too) and before a compile started in
  the browser, every `.hyl` whose PDF is missing or older than the source (`updated_at` of both, the
  server's clock) is rendered and uploaded. Only members who may edit run it. Two open browsers
  could render the same change: each waits a random 1–3.5 s, and right before the upload checks the
  file list again; the later one finds the PDF fresh. A version that does not render (errors) is not
  retried until it changes. The pass needs HyLiMo only when something is stale.

A target that exists as a text file is refused by the upload (`Conflict`), shown in the bar. A
changed target leaves the old PDF in place (delete it in the tree).

## Agents

Writing the `.hyl` source, its export line included, is the file tools (`write_project_file`,
`edit_project_file`), and a new diagram is `write_project_file` on a new `.hyl` path. Writing the
PDF is listed as **excluded** in [Agent parity](./agent-parity) (`files.diagram_pdf`): the renderer
is HyLiMo's JavaScript, which runs in the browser only. What agents get instead: a member's browser
with the project open re-renders the stale PDF by itself (the sweep), or the agent renders with
`npx @hylimo/cli -f x.hyl -o x.pdf` and stores it with `upload_project_file`. The agent guide says
so.

## Bundle

Nothing of HyLiMo is in the shell's chunks: the shell imports `lib/hylimo/diagrams.ts` and
`sweep.ts` (both small), the Monaco chunk the grammar. The diagram editor is its own chunk
(`HylimoEditor-*.js`, ≈ 2.5 MB, 830 kB gzip: sprotty, HyLiMo's diagram UI and, through
`@hylimo/diagram-render-svg`, the layout engine with its WASM font subsetter), the language server
worker another (`server.worker-*.js`, ≈ 4.8 MB, with HyLiMo's bundled fonts), pdfkit a third,
loaded by the worker on the first export. Both large files are left out of the PWA precache
(`globIgnores` in `vite.config.ts`): a visitor who never opens a diagram never downloads them.

## Licences

All HyLiMo packages are MIT except **`@hylimo/diagram-ui`, EPL-2.0**, and its dependency
**sprotty** (`EPL-2.0 OR GPL-2.0 WITH Classpath-exception-2.0`, we take the EPL). The EPL-2.0 is a
weak, file-level copyleft like the MPL: allowed in the bundle (docs/develop/licensing.md); used
unmodified, its source is public (github.com/hylimo/hylimo, github.com/eclipse-sprotty/sprotty).
The licence guard reads an SPDX `OR` as a choice: it passes when one alternative is outside the GPL
family. HyLiMo's bundled fonts (Open Sans, Roboto, Source Code Pro) are OFL-1.1, its font subsetter
harfbuzzjs MIT, pdfkit and fontkit MIT.
