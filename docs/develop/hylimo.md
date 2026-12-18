# HyLiMo diagrams

[HyLiMo](https://github.com/hylimo/hylimo) (hybrid live modeling) describes diagrams (UML class,
sequence, component, activity, …) in a textual DSL, SyncScript, and edits them from both ends: the
text, and the drawn diagram, where a drag rewrites the line of code that placed the element. A
project file with the extension **`.hyl`** (HyLiMo's own) opens in a hybrid editor, and the diagram
is written as a PDF into a project path of its choice, so LaTeX includes it like any figure. The
PDF side (target, export, sweep) is shared by every diagram language: [Diagrams and their
PDFs](./diagrams). The user side: [Diagrams](../guide/writing-diagrams).

The integration is adapted from note's `packages/plugins/hylimo` (same author, MIT) and HyLiMo's
own website editor (MIT); HyLiMo itself is used unforked, the published `3.0.0-alpha.2` packages
pinned exactly (an alpha: upgrading is a version bump plus a look at this page's protocol notes).

## Pieces

| Where | What |
|---|---|
| `lib/hylimo/diagrams.ts` | pure: `.hyl` files, the `DiagramFormat` (target in a `//` header line), the template of a new diagram |
| `components/editor/hylimo/language.ts` | the `hylimo` Monaco language: HyLiMo's Monarch grammar and language configuration (`@hylimo/monaco-editor-support`), registered by the Monaco loader with LaTeX, a few kB |
| `…/hylimo/HylimoEditor.vue` | the tab of a `.hyl` file, loaded with `defineAsyncComponent` from `EditorArea.vue`: `CodeEditor` (the ordinary project editor) and `DiagramPane` in a resizable split, remembered per project (`splitterSaveId(…, "hylimo")`) |
| `…/hylimo/server.worker.ts` | one HyLiMo `LanguageServer` per module worker, plus our request `sqa/renderPdf` |
| `…/hylimo/languageServer.ts` | the page's two workers and a small JSON-RPC client: relays HyLiMo's `remote/*` messages between them, answers `workspace/applyEdit`, shares them between every open diagram and stops them a minute after the last one closed |
| `…/hylimo/document.ts`, `providers.ts` | one editor's model on the server: incremental `didChange`, diagnostics as Monaco markers, graphical edits into the model, "show in source"; completion |
| `…/hylimo/DiagramCanvas.vue`, `canvas.ts` | HyLiMo's sprotty canvas (`@hylimo/diagram-ui`), read-only through sprotty's locker for viewers; the diagram config from the app's tokens and theme. The first picture is requested only once the canvas has a size (a tab restored in the PDF layout mounts hidden; fitted into 0 × 0 it went to zoom 0.01 at NaN), and a hidden canvas keeps its last bounds |
| `…/hylimo/render.ts`, `exporter.ts` | source → PDF (HyLiMo's `DiagramEngine` + `PDFRenderer`), in the open diagram's worker or with a lease of its own (the sweep) |
| `frontend/scripts/hylimo-pdf.ts` | the same render from the command line (`node scripts/hylimo-pdf.ts < x.hyl > x.pdf`), for scripts such as the demo seed |
| `…/hylimo/DiagramPane.vue` | the shared export bar (`diagrams/DiagramExportBar.vue`) over the canvas; `exportable()` in `useDiagramServer.ts` hands the generic export the Y.Text, Monaco edits and the renderer |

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

Target, export button, automatic export and sweep are the shared mechanism of
[Diagrams and their PDFs](./diagrams); HyLiMo's target is the header line

```
// export: figures/architecture.pdf
```

a SyncScript comment, so HyLiMo ignores it (`lineCommentTarget("//")`). Rendering runs in the
layout worker (`sqa/renderPdf` → `render.ts`): HyLiMo's `DiagramEngine` lays the source out with
the paper's colours (black on white, whatever the app theme), `@hylimo/diagram-render-pdf` (pdfkit,
loaded on the first export) draws one page sized to the diagram with HyLiMo's 10 pt margin, the
same two steps as HyLiMo's CLI. Server-side rendering would need Node plus HyLiMo's packages
(≈ 100 MB) in the backend image.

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
`diagrams/sweep.ts` (both small), the Monaco chunk the grammar. The diagram editor is its own chunk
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
