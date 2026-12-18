# Diagrams and their PDFs

A diagram is a project text file in a diagram language whose picture the project needs as a PDF, so
LaTeX includes it like any figure. What is the same for every diagram language lives here: where
the PDF goes, how it is written and when. The languages: [HyLiMo](./hylimo) (`.hyl`) and
[draw.io](./drawio) (`.drawio`). The user
side: [Diagrams](../guide/writing-diagrams).

## Pieces

| Where | What |
|---|---|
| `lib/diagrams/exportTarget.ts` | pure: the export target (`ExportTarget`), its rules (`pdfBeside`, `isValidExportTarget`, `resolveExportTarget`), the header-line codec for line-comment languages (`lineCommentTarget`), staleness of a PDF (`isExportStale`) |
| `lib/diagrams/formats.ts` | the registry: `DIAGRAM_FORMATS`, `diagramFormatOf(path)`, `diagramFormatById`, `exportTargetOf`, `exportTargetEdit` |
| `components/editor/diagrams/export.ts` | render → upload to the target (`writeDiagramPdf`), outcomes, and each format's renderer for a diagram that is not open (`HEADLESS`, lazily imported) |
| `…/diagrams/useDiagramExport.ts` | one open diagram: target from the live Y.Text, export button, export 1 s after this browser's own edits |
| `…/diagrams/DiagramExportBar.vue` | the bar above a diagram: target field (`Input`), status, a slot for the editor's own controls, "write the PDF now" |
| `…/diagrams/editorEdit.ts` | `applyThroughEditor`: an edit applied through the Monaco editor, so it is collaborative and undoable |
| `…/diagrams/sweep.ts` | the shell's pass that re-renders PDFs older than their source |

## Where the target is kept

Decision: **in the diagram's own text**, as a header line, e.g. for HyLiMo

```
// export: figures/architecture.pdf
```

(draw.io: `<!-- export: figures/architecture.pdf -->`), a comment, so the diagram language ignores it. Only the leading block of blank and comment lines is
read; without the line the PDF goes beside the source (`figures/arch.hyl` → `figures/arch.pdf`);
`export: none` turns the export off; a target must be a valid project path ending in `.pdf`. Paths
are project-relative, the way `\includegraphics` in the main file reads them. The field in the
diagram bar edits exactly this line, through the diagram's editor (`ExportableDiagram.applyEdit`),
so it is collaborative and undoable.

Alternatives that lost: a project-level mapping (table or settings key) would need a migration, an
API and a tool for agents, and would not follow the file through renames, copies, zips, git pushes
and the history; a sidecar file doubles every diagram. The header travels with the file, agents set
it with the ordinary file tools, and a diff shows it.

## Where it is rendered

Decision: **in the browser.** The diagram engines are JavaScript; the backend and compiler images
have no JavaScript runtime, and adding Node plus an engine to run a script for one feature was not
worth it. The PDF is uploaded through the ordinary `POST …/files/upload` to the target path, so it
is a project file like any figure: git snapshots, zips, the history and compiles see it, and the
server's automatic build starts a few seconds later. The cost: a PDF is only written while some
member's browser has the project open. For agents writing the PDF is excluded
([Agent parity](./agent-parity), `files.diagram_pdf`); they write the source, the sweep does the rest.

## When it is written

- **Export button** in the diagram bar, any time.
- **After this browser's own edits**: 1 s after the last local change (a Y.Text transaction with
  `local`), if the text differs from the last export; an edit made while an export runs is exported
  right after it. Collaborators' changes are exported by their own browsers. The server does not
  build for a live edit of a diagram source (TeX reads only the PDF); the PDF's upload builds at
  once ([Automatic builds](./compile#automatic-builds)), so a finished diagram change is in the
  document about 1 s plus render and compile time after the last edit.
- **Sweep** (`sweep.ts`, shell): on opening the project, after `files` and `build` events (the
  server builds after every change, an agent's edit or a push too) and before a compile started in
  the browser, every diagram whose PDF is missing or older than the source (`updated_at` of both,
  the server's clock) is rendered and uploaded. Only members who may edit run it. Two open browsers
  could render the same change: each waits a random 1–3.5 s, and right before the upload checks the
  file list again; the later one finds the PDF fresh. A version that does not render (errors) is
  not retried until it changes. The pass loads a diagram engine only when one of its PDFs is stale.

A target that exists as a text file is refused by the upload (`Conflict`), shown in the bar. A
changed target leaves the old PDF in place (delete it in the tree).

## Adding a diagram language

1. A `DiagramFormat` (id, extension, `target` codec; `lineCommentTarget(prefix)` for languages with
   line comments, an own codec otherwise, like draw.io's `xmlCommentTarget`; `newFile`: the file
   name for what the person typed and the template) in `DIAGRAM_FORMATS`. The file tree's
   "New … diagram" row and action (`Creating["type"]`, `NodeAction`, an icon in `FileTreeNode` and
   `EditorTabs`) name it by id.
2. Its headless renderer (`(source) => Promise<RenderedPdf>`, lazily imported) in `HEADLESS` of
   `export.ts`; the sweep then covers it.
3. Its editor hands `useDiagramExport` an `ExportableDiagram` (Y.Text, `applyEdit`, `renderPdf`) and
   shows `DiagramExportBar` with a hint naming its header line.
4. Its file type in the backend's `TEXT_EXTENSIONS` (`projects/paths.py`), so it is a live text
   file, and its row in this page's language list.
