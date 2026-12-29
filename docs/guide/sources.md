# Sources

Not every sentence of a paper rests on the literature. Some rest on the evaluation script, a log, or a
decision taken in a meeting. **Sources** hold that evidence beside the papers: a claim can cite a few
lines of a code file or a paragraph of a note just as it cites a sentence of a paper, and the tool tells
you when the code or the note changes under the claim.

Built: **code** (any UTF-8 text file: scripts and configuration), **notes** (Markdown written in
the tool), **data** (CSV/TSV tables, JSON and logs, see [Data](#data)), **images** (PNG, JPEG, WebP,
see [Images](#images)), **web links** (a page fetched once, shown as its text) and **HTML artefacts**
(self-contained pages an agent builds, shown sandboxed).

## The Sources panel

**Sources** in the project rail (the paperclip, last in the rail) opens the side
panel with the project's sources, one row each:

- the kind icon and the name, where the file is from in brackets when that was said
  (`AppConfig.kt (shop@e581935/platform/backend)`), the key (`eval-py`), the project path of a project file and how many
  claims cite it;
- pills: the version (`v3`), *confidential*, *changed* (a newer version changed spans that claims
  cite; those claims show *changed* in the Claims area) and *lost* (a cited span could not follow the newest
  version, for example because its lines were deleted).

Filter the list by name, origin in brackets, key or path. Hovering a row (or reaching its actions with Tab) shows: copy the
address, upload a new version (uploaded files), mark confidential, remove. Selecting a row opens the
source in the main area; clicking the active rail item folds the panel away, and **Show the source
list** brings it back.

Share-link guests read the open sources, read-only; a confidential one is listed for them, but its
content stays closed (agent tokens get it only in capped excerpts).

**Find in a source** with Ctrl+F (⌘F on a Mac) once you clicked into it: text, code, notes and logs
search with the editor's own find; a web link's text gets the
find bar on top (Enter / Shift+Enter or F3 / Shift+F3 step through the hits, Esc closes). The page
inside an HTML artefact's frame is searched by the browser's own find when you clicked into the frame.
Tables and JSON trees are not searched yet: they load their rows as you scroll.

## Adding sources

Editors add sources with **+** in the panel header:

| Entry | What it does |
|---|---|
| Upload file | A text file becomes a new source (several at once; dropping files on the panel does the same). Its name decides the syntax highlighting, so it should end in the extension; brackets after it (`eval.py (repo/code)`) become the origin shown behind the name. |
| From project file | Cites a file of the project tree (pushed with git, for example `code/eval.py`). The file stays where it is and stays editable; the source keeps a version of it whenever it has changed. |
| New note | Asks for a title and opens an empty note to write. |
| Add link | Shown disabled until the server can fetch web pages; then a URL becomes a source (only the URL leaves the house). |

Every source starts open. A member with the editor role can mark it **confidential** (row action, or the
switch in the source view): agent tokens then get only capped excerpts of it and share-link guests
never see it. A project file stays open, since it is in the tree, git and downloads anyway.
Making a confidential source open again asks first, every change is recorded, and a source that was
confidential in the original of a copy stays confidential there, as for
[papers](./related-work#confidential-papers).

## Versions

A source never changes in place: every change makes a new **version** (`v1`, `v2`, …), and evidence
cites a span of one version. When a new version arrives, evidence **follows** it: a span whose text is
unchanged moves silently (lines inserted above it shift it), a span whose text changed moves too and
marks its claim *changed* so someone checks it again, and a span that cannot follow becomes *lost*.

The source view shows the newest version. The version switch in its header opens an older one;
**Compare** shows two versions side by side, the older on the left.

## Citing a span

Select lines in the viewer (drag over the text or the line numbers; tables, JSON and images select
their own way, see [Data](#data) and [Images](#images)). The bar above the text shows the
selection's **address**, for example `src:eval-py@3f2a9c1b04de#L10-L42`: the key, the version and the
lines. From there:

- **drag** the address into the manuscript: the sentence at the drop place becomes a claim with the
  span as evidence (or the span joins the claim already there). Nothing is inserted into the text:
  sources have no `\cite`.
- **drag** it onto a claim's row in the Review panel: the span joins that claim's evidence;
- **Link to claim…** picks one of the project's claims from a list;
- **copy** the address, for an agent or a sidecar.

The chips at the right of the bar show the spans claims cite already; a chip selects its span.

You can also start from the claim: **Add evidence** on a claim card, or key **A** in the Claims area, has two
tabs, *Papers* and *Sources*. Under *Sources* pick a source, select a span in its viewer (lines, rows,
a cell, a JSON node or an image area) and choose **Attach selection** (or **Attach whole source**).

## Notes

A note records what only people can vouch for: a decision, a parameter choice and why. The checker
never judges notes; a person verifies a claim that rests on one.

Editors write a note right in its viewer (the Markdown editor). It is saved two seconds after you stop
typing, and every save is a new version, so the note's history stays complete. Older versions are
read-only. Above the text, *Select cites* switches between **Lines** (`L3-L5`) and **Paragraphs**
(`p:2`, every paragraph the selection touches). A selection is saved before it is cited, so the address
always names text the server has.

## Data

A `.csv`, `.tsv`, `.json`, `.log`, `.txt` or `.out` file becomes a **data** source. Each format opens
in its own viewer:

- **Tables** (CSV/TSV) show as a grid with the header and the row numbers kept in view; rows load as
  you scroll (very long tables in pages of 100 000 rows, switched in the bar above). Click a **row
  number** to select the row (`row:7`; Shift-click another for a range, `row:3-7`), a **column
  header** for the whole column (`col:f1`), a **cell** for one value (`cell:4:f1`). The keyboard works
  too: arrows, Page Up/Down and Home/End move, Enter or Space select, Esc clears. A column is named by
  its header unless that is empty, a number or repeated (then by its number, `col:3`). The line under
  the grid shows the whole value of the cell you clicked.
- **JSON** shows as a tree that opens node by node (`→`/`←` or the arrow in front); choosing a node
  selects its pointer, `key:/rq1/precision`. Beside the tree the chosen node is printed in full.
- **Logs** show as text; select lines as in code (`L5-L9`).

**Row key.** By default a cited row follows a new version by its content: inserting rows above it
moves the citation along, editing it marks the claim *changed*. If a table has columns that identify
each row (a run id, a model name), editors can choose them with **Row key** above the grid; a citation
then stays on the row with the same key, whatever else changed. The server refuses columns that do not
identify every row.

**Compare** shows a table's two versions as a row diff: added rows green, removed rows red, changed
rows with each changed cell as *old → new*, long runs of equal rows folded. JSON (indented) and logs
compare as text.

## Images

A PNG, JPEG or WebP file becomes an **image** source. The viewer zooms with the mouse wheel (or the
buttons above it: zoom out, the zoom level, which shows original pixels, zoom in, fit), and pans by
dragging with **Pan** chosen or with the middle mouse button. With **Select area** chosen, dragging
draws a rectangle: its address names whole pixels of the original image from the top-left corner,
`rect:200,120,640,380`. With the image focused, the arrow keys move the rectangle a pixel (Shift: ten),
Alt with an arrow resizes it, Esc clears it; `+`, `−`, `0` (fit) and `1` (original pixels) zoom.

Images are never edited here. When the server has a vision model, a check asks it about each cited
region; what it said is listed beside the image under **Vision model**, marked *model output*: it is
not part of the image, and images are verified by people.

**Compare** shows two versions side by side, each starting on its cited rectangle. A rectangle can
follow a new version only if the image kept its size; after a resize the viewer says so, and the
citation is *lost* until someone draws it again.
## Web links

*Add link* takes a URL; the server fetches the page once, in the background, and only the URL leaves
the house (private and local addresses are refused). The source view shows:

- a header with the URL (it opens the original page in a new tab, without telling the page where you
  came from), when the shown version was fetched, and the state of a fetch that is still running
  (*queued*, *fetching …*; the view updates by itself when it is done) or failed, with the reason
  (for example *The link is a PDF: add it as a paper*);
- **Refetch** (editors, on the newest version): fetch the page again. A page whose text changed becomes
  a new version, and evidence follows it as with any other source; an unchanged page only gets a new
  fetch date.
- the page's **text**, extracted by the server, in the tool's own typography: headings and paragraphs,
  nothing of the page's layout, images or scripts. Your browser never loads anything from the page's
  host.

To cite: **select text** to cite the sentences it touches (`s:3-4`), **click a paragraph** to cite it
(`p:5`), or use the **#** button beside a heading (shown on hover) to cite its section, the heading up
to the next heading of its level (`sec:2`). In Verify the cited passage is marked and scrolled into
view. **Compare** shows two fetches block by block: removed paragraphs struck through, added ones
marked; in a paragraph that was only edited, just the changed words are marked.

**Colours.** Code is highlighted by its file name (`main.tf`, `Makefile`, `analysis.m`), as in the project's
files; a name the tool does not know shows as plain text.

**Code by URL.** A link to a code file (a code content type, or plain text at an address ending in a
code file name such as `raw.githubusercontent.com/…/eval.py`) is shown like an uploaded code file: its
lines, highlighted, and selecting lines cites them (`L10-L42`); a refetch moves the cited lines as for
any code source. Plain-text links can also be cited by lines (agents do this); the view then shows the
lines too. Links fetched before this existed keep their citations as they are.

## HTML artefacts

An agent can publish a self-contained HTML page as evidence (`publish_artefact`), for example an
interactive results explorer; a `.html` upload becomes one too. The page is shown as it is, charts and
scripts included, but **sandboxed**: it has no network (images or scripts from other hosts are blocked;
the header says how many), no cookies or storage, no access to the tool, and it cannot navigate away (a
link or redirect inside it leaves the frame blank; the reload button brings the page back).

**Cite a passage by clicking it.** The element under the pointer (a heading, paragraph, list item, table
row, figure, or anything with an `id`) gets a dashed outline; a click selects it (`el:summary`, or a
generated key such as `el:p.3` when it has no `id`) and frames it in blue. Dragging over text selects the
element around it. Links, buttons and sortable headers keep working as the page made them. What claims
already cite is tinted, and opening a citation, here or in the Claims area, scrolls the page to the
framed element.

The checker reads the page's static text, without running its scripts. Text that a script wrote can only be
cited through an element with an `id`, and a line above the page then says that the checker cannot judge
it; people can.
**Compare** shows the static text of two versions side by side.

## In the Claims area

In the [Claims area](./verifying-claims#the-claims-area) source evidence is listed with its name, span and
version. Selecting it shows the source in its viewer with the span marked. For a span a newer version
changed, the pane shows the **diff** from the version the claim was checked against (its span amber)
to now (blue); *Now* switches to the current text. A lost span shows the version it stays pinned to.
Claim cards and hovers in the editor name a source span as *name · span* (`eval.py · L10-L42`).
