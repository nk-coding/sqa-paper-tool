# draw.io diagrams

[draw.io](https://github.com/jgraph/drawio) (jgraph, Apache-2.0) is a graphical diagram editor:
boxes, arrows, flowcharts, architecture and UML sketches, drawn with the mouse. A project file with
the extension **`.drawio`** (uncompressed draw.io XML) opens in draw.io's own editor, run in embed
mode from our own server, and its picture is written as a PDF into a project path of its choice,
so LaTeX includes it like any figure. Target, export button, automatic export and sweep are the
shared mechanism of [Diagrams and their PDFs](./diagrams); this page covers what is particular to
draw.io. The user side: [Diagrams](../guide/writing-diagrams#draw-io-diagrams).

## Pieces

| Where | What |
|---|---|
| `infra/drawio/fetch.sh` | fetches the pinned `draw.war` release, checks its SHA-256, prunes it and installs our `PreConfig.js`, `PostConfig.js`, CSP and notices; used by `scripts/dev.sh` and the frontend image |
| `infra/drawio/PreConfig.js`, `PostConfig.js` | the lockdown (no external service, plugin or service worker) and the SVG export with native text |
| `infra/drawio/NOTICE.md`, `LICENSE` | what we changed, draw.io's licence and trademark note; shipped as `/drawio/SQA-NOTICE.md` and `/drawio/LICENSE` |
| `lib/diagrams/drawio.ts` | pure: `.drawio` files, the `DiagramFormat` (target in an XML comment), normalising draw.io's XML, the line-granular edit of a save, the template of a new diagram |
| `lib/diagrams/svgToPdf.ts`, `svgText.ts` | SVG → PDF in the browser (svg2pdf.js + jsPDF, both MIT, lazily loaded): the SVG prepared for jsPDF's standard fonts, text laid out with jsPDF's metrics |
| `components/editor/drawio/protocol.ts` | the embed URL, the configuration, the JSON messages in and out |
| `…/drawio/frame.ts` | one draw.io iframe: accepts messages only from its own window and origin, `load`, `merge`, `exportSvg` |
| `…/drawio/sync.ts` | the two directions between the iframe and the file's Y.Text |
| `…/drawio/useDrawioFrame.ts` | wires an open diagram: frame, session registry, sync, theme and read-only, the `ExportableDiagram` |
| `…/drawio/DrawioEditor.vue` | the tab of a `.drawio` file (`defineAsyncComponent` in `EditorArea.vue`): the shared export bar with a Diagram / XML switch, the iframe, the XML in the ordinary `CodeEditor` |
| `…/drawio/render.ts` | PDF of an open diagram, and of one nobody has open (a hidden iframe, one at a time: the sweep) |
| `…/diagrams/editorEdit.ts` | an edit through the Monaco editor, so it is undoable and collaborative (shared with HyLiMo) |

## Licences

Checked before any code, for release v32.8.8:

- **draw.io** (github.com/jgraph/drawio): the plain Apache-2.0 text, no NOTICE file. The README
  calls the repository a "test version" and says a paid production version exists; that is a
  statement, not a licence term. The icon sets and stencils (`img/`, `shapes/`, `stencils/`)
  carry one extra condition: not for use in Atlassian products. Templates are CC BY 4.0. The
  bundled `libavoid-js` (connector routing) is LGPL-2.1 and JSZip is `MIT OR GPL-3.0` (we take the
  MIT); the Mermaid, ELK and PlantUML parts are draw.io's own ports. None of this is linked into
  our bundle: draw.io is a separate static web app in its own iframe, served unmodified apart from
  the two configuration files and the CSP line, like the GPL programs in the compiler image.
- **Trademark:** "draw.io" is a registered trademark of JGraph. We name the file type nominatively
  ("draw.io diagram") and draw a Lucide icon, never draw.io's logo, and claim no affiliation.
- **Not used:** jgraph/docker-drawio (the official container) is **GPL-3.0**; we build from the
  release's `draw.war` instead. The `drawio` npm package is an unrelated 2017 project; there is no
  npm package of the web app.
- **In the bundle:** `svg2pdf.js` and `jspdf` (MIT), with their dependencies (fflate, fast-png,
  pako, canvg, html2canvas, DOMPurify `MPL-2.0 OR Apache-2.0`, …), all permissive; the licence
  guard covers them like every npm dependency.

## Hosting

Decision: **self-hosted, same origin, at `/drawio/`**, never embed.diagrams.net. The hosted
editor would load the diagram into a page of jgraph's; a diagram can hold anything a paper does,
and nothing but identifiers and titles leaves the house.

- **What is served.** The release's `draw.war` (54.8 MB, 148 MB unpacked) pruned by `fetch.sh`
  to the static web app, about **72 MB on disk, 25 MB gzipped**; a visitor's browser loads a
  fraction of it (the editor's main bundle `app.min.js`, 12 MB, 2.9 MB gzipped, plus the shapes
  and stencils a diagram uses).
  Dropped: the Java servlet (`WEB-INF`), cloud-storage, OneDrive, Teams and Atlassian
  integrations, the viewer bundles, unminified sources, source maps, draw.io's service worker
  and every UI language but English and German.
- **Lockdown.** Our `PreConfig.js` forces `lockdown`, `stealth` and `offline`, turns off plugins,
  draw.io's own PWA, every cloud integration and the export, PlantUML and log servers. `index.html`
  gets a Content-Security-Policy `<meta>` allowing this origin only (plus `data:`/`blob:`), so
  even a missed setting cannot reach another host; nginx sends the same policy as a header with
  `frame-ancestors 'self'` and a `sandbox` (`allow-scripts allow-same-origin allow-modals
  allow-popups allow-downloads`: no top-level navigation, no forms, popups stay sandboxed).
  `allow-same-origin` stays because draw.io needs its origin: without it the document's origin is
  opaque, its XHR loads of stencils, shapes and language files under `/drawio/` turn cross-origin
  and fail, and its messages arrive with origin `null`, which `frame.ts` refuses. So the sandbox
  does not contain a script inside draw.io (it could still reach the app); that would take a host
  of its own (docs/develop/deployment.md). `PostConfig.js` empties the icon search (it would query an external
  service).
- **Production.** The frontend image (`infra/Dockerfile.frontend`) has a stage `drawio`
  (`alpine`, runs `fetch.sh /drawio`) whose output is copied to `/usr/share/nginx/html/drawio`; no
  extra deployment, Helm values or service. The build needs github.com, or `--build-arg
  DRAWIO_URL=<mirror of the same draw.war>`; the checksum applies either way. nginx answers
  `/drawio/` with `no-cache` (draw.io's files are not content-hashed) and never falls back to
  `index.html`.
- **Development.** `scripts/dev.sh` runs `fetch.sh frontend/public/drawio` (git-ignored) after
  `npm install`; Vite serves it. Without network the step only warns, and diagrams show
  "Starting draw.io…" until it is fetched. `DRAWIO_WAR=<path>` uses a local copy.
- **Service worker.** `drawio/**` is left out of the PWA precache (`globIgnores`) and out of the
  navigation fallback (`DRAWIO_PATHS` in `pwa/backendPaths.ts`): visitors who never open a
  diagram never download draw.io; the browser's HTTP cache keeps it for those who do.
- **Updating.** Set `VERSION` and `SHA256` in `fetch.sh` (the release page lists the war; compute
  the sum yourself), check the licence files again, run `scripts/dev.sh`, open a diagram with the
  browser's network panel open (no request may leave the origin), and watch for new external URLs
  in draw.io's own `PreConfig.js`.

## The embed protocol

The iframe opens `drawio/index.html?embed=1&proto=json&configure=1&ui=simple&lang=…&dark=…`.
draw.io asks for its configuration (`configure`; we send uncompressed XML and the PDF standard
fonts as defaults), then sends `init`; the host answers `load` with the XML, `autosave: 1` and
`readOnly` for readers. Every change arrives as `autosave` (and `save` on Ctrl+S) with the full
XML. `merge` hands draw.io a newer file, which it merges into the open diagram with its own
three-way merge (selection, view and undo survive). `export` with format `svg` returns the picture.
`frame.ts` ignores every message whose source is not its own iframe's window or whose origin is
not ours.

## Saving and collaboration

A `.drawio` file is a live text file like `.tex` (`TEXT_EXTENSIONS`, MIME
`application/vnd.jgraph.mxfile`), so the XML has one Y.Text, the history, git and agents see it,
and the Diagram / XML switch shows the same text in the ordinary editor (always mounted, hidden in
the diagram view, so its binding and session-registry entry exist).

- **Diagram → text.** A save is normalised (the volatile `host`, `agent`, `modified`, `etag`,
  `version`, `dx`, `dy` attributes dropped, a final newline) and written as **one edit covering only
  the changed lines** below the header (origin `drawio`). Concurrent edits to other lines, by
  another browser or an agent, merge in Yjs as usual.
- **Text → diagram.** Every other change to the Y.Text (a collaborator's diagram save, an agent's
  edit, the XML view) is sent to draw.io as `merge`, 300 ms after the last change, if the XML
  parses and its body differs from what the frame last had. XML that does not parse shows a
  banner; the diagram keeps its last good state, and its next save replaces the broken lines.
- **Readers** get `readOnly`. With **track changes** on, a diagram save would be one large tracked
  replacement, so the diagram is read-only too and changes go through the XML view, where they
  are tracked line by line ([Track changes](./track-changes)).
- **Theme.** draw.io follows the app's dark mode; a switch reloads the diagram (undo restarts).

Alternatives that lost: storing compressed or `.drawio.svg`/`.drawio.png` files (no reviewable
diffs, no line merge); a separate binary blob with last-writer-wins (no history, no collaboration
with the XML view or agents).

## The PDF

draw.io's target is an XML comment in the header, before `<mxfile>` (after an `<?xml?>`
declaration if there is one):

```xml
<!-- export: figures/architecture.pdf -->
<mxfile>
```

draw.io ignores comments and never sees the header; the host keeps it on every save.

draw.io's embed mode exports no PDF (that needs its export server or the print dialog), so the
PDF is made in the browser from the **SVG export** (light theme, transparent background, 4 px
border, images embedded):

1. `PostConfig.js` switches draw.io's HTML labels to native SVG `<text>` during the export, so no
   `foreignObject` reaches the PDF.
2. `prepareSvg` resolves CSS variables to their light fallback and `light-dark(light, dark)` to its
   light colour (draw.io writes every shape's fill and stroke that way, as an inline style that wins
   over the attributes; svg2pdf.js cannot read it and drew the shapes empty), drops the dark-mode `<style>`,
   picks the non-`foreignObject` branch of every `<switch>`, drops the "viewer does not support"
   notice and maps fonts to the PDF standard fonts (Helvetica by default, Times, Courier). Then it
   sanitises the SVG (`sanitizeSvg`: DOMPurify with the SVG profile, in place; `href`s other than
   `data:` and `#…` dropped outside `<a>`): the SVG comes from a diagram any editor may have written,
   and step 4 attaches it to the app's live document, where an event handler would run and an
   `<image>` would be fetched (guard `anExportedDiagramSvgIsSanitisedBeforeItTouchesTheDocument.test.ts`).
3. `layoutText` positions each text run with jsPDF's metrics for those fonts, so the PDF does not
   depend on the browser's installed fonts.
4. jsPDF draws one page exactly the size of the SVG (1 px = 1 pt), cropped to the diagram plus the
   border; svg2pdf.js turns the SVG into vector PDF.

An open diagram exports from its own iframe; the sweep opens a hidden iframe per stale diagram (one
at a time) and closes it afterwards. HyLiMo renders through pdfkit from its own model, so nothing
of its renderer applies here.

## Agents

Writing the `.drawio` XML, the export comment included, is the file tools (`write_project_file`,
`edit_project_file`), and a new diagram is `write_project_file` on a new `.drawio` path; the
diagram editor merges such an edit into an open diagram. Writing the PDF is **excluded** in
[Agent parity](./agent-parity) (`files.diagram_pdf`): the renderer is draw.io in a browser. A
member's browser with the project open writes the stale PDF (the sweep), or the agent renders with
draw.io desktop (`drawio -x -f pdf --crop -o x.pdf x.drawio`) and stores it with
`upload_project_file`. The agent guide says so.

## Limitations

- Only the PDF standard fonts (Helvetica, Times, Courier) with their WinAnsi character set:
  Latin text with umlauts works, other scripts and symbols do not.
- Math (MathJax) labels and embedded images are not checked in the PDF.
- A theme switch reloads the diagram and its undo history.
- Under track changes the diagram is read-only (edit the XML).
- Two people changing the same cell at the same moment: the next save of either wins for that
  cell's lines.
- The PDF is written only while a member's browser has the project open (as for every diagram).
- draw.io's own footer still links to its GitHub page.
