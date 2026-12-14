# Sources

Not every sentence of a paper rests on the literature. Some rest on the evaluation script, a log, or a
decision taken in a meeting. **Sources** hold that evidence beside the papers: a claim can cite a few
lines of a code file or a paragraph of a note just as it cites a sentence of a paper, and the tool tells
you when the code or the note changes under the claim.

Built so far: **code** (any UTF-8 text file: scripts and configuration), **notes** (Markdown written
in the tool), **data** (CSV/TSV tables, JSON and logs, see [Data](#data)) and **images** (PNG, JPEG,
WebP, see [Images](#images)). Web links and agent-built HTML pages follow; until their viewers exist,
such a source opens as plain text.

## The Sources panel

**Sources** in the project rail (the paperclip, between Literature and Verify claims) opens the side
panel with the project's sources, one row each:

- the kind icon and the name, the key (`eval-py`), the project path of a project file and how many
  claims cite it;
- pills: the version (`v3`), *confidential*, *changed* (a newer version changed spans that claims
  cite; those claims show *changed* in Verify) and *lost* (a cited span could not follow the newest
  version, for example because its lines were deleted).

Filter the list by name, key or path. Hovering a row (or reaching its actions with Tab) shows: copy the
address, upload a new version (uploaded files), mark confidential, remove. Selecting a row opens the
source in the main area; clicking the active rail item folds the panel away, and **Show the source
list** brings it back.

Share-link guests see the open sources, read-only; confidential ones are hidden from them.

## Adding sources

Editors add sources with **+** in the panel header:

| Entry | What it does |
|---|---|
| Upload file | A text file becomes a new source (several at once; dropping files on the panel does the same). |
| From project file | Cites a file of the project tree (pushed with git, for example `code/eval.py`). The file stays where it is and stays editable; the source keeps a version of it whenever it has changed. |
| New note | Asks for a title and opens an empty note to write. |
| Add link | Shown disabled until the server can fetch web pages; then a URL becomes a source (only the URL leaves the house). |

Every source starts open. A member with the editor role can mark it **confidential** (row action, or the
switch in the source view): agent tokens then get only capped excerpts of it and share-link guests
never see it. A project file stays open, since it is in the tree, git and downloads anyway.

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
- **drag** it onto a claim card in the review margin: the span joins that claim's evidence;
- **Link to claim…** picks one of the project's claims from a list;
- **copy** the address, for an agent or a sidecar.

The chips at the right of the bar show the spans claims cite already; a chip selects its span.

You can also start from the claim: **Add evidence** on a claim card, or key **A** in Verify, has two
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

## In Verify

In [Verify mode](./verifying-claims#verify-mode) source evidence is listed with its name, span and
version. Selecting it shows the source in its viewer with the span marked. For a span a newer version
changed, the pane shows the **diff** from the version the claim was checked against (its span amber)
to now (blue); *Now* switches to the current text. A lost span shows the version it stays pinned to.
Claim cards and hovers in the editor name a source span as *name · span* (`eval.py · L10-L42`).
