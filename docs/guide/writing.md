# Writing projects

A project's manuscript is a LaTeX document you write together in the browser, like Overleaf, but
tied to the project's literature: references come from the project's papers, and sentences in
the text can be linked to the sentences, figures and tables of the papers that back them up.

The project list (`/`, *Projects* in the side rail) shows every project you are a member of.
*New project* asks for a title and what to start from: a template — every template compiles as
it is and cites from the managed `sqa-refs.bib` — or *Literature only*:

| Template | Class | Files |
|---|---|---|
| Article | `article` | `main.tex`, `sections/introduction.tex` |
| IEEE conference | `IEEEtran` (conference) | `main.tex`, `sections/introduction.tex`, style `IEEEtran` |
| ACM conference | `acmart` (sigconf) | `main.tex`, `sections/introduction.tex`, style `ACM-Reference-Format` |
| Springer LNCS | `llncs` | `main.tex`, `sections/introduction.tex`, style `splncs04` |
| Presentation | `beamer` | `main.tex`, `sections/introduction.tex` (frames), references frame |
| Thesis (German) | `scrbook` (KOMA-Script, `babel` ngerman) | `main.tex`, `chapters/einleitung.tex`, style `plaindin` |
| Empty | – | no files |
| Literature only | – | no manuscript: papers, chat and reports only |

A literature-only project has no files, compile or PDF, and its rail has no Files, Search or
Git & history. **Project settings → Manuscript → Add a manuscript** adds one later from a template.

The row menu offers *Tags…*, *Make a copy* (owner), *Archive* / *Restore* (editors) and *Delete*
(owner). Archived projects are hidden unless *Archived* is ticked.

**Tags** sort a long project list. They are yours alone: other members of a project never see
your tags, and you never see theirs. *Tags…* in a project's row menu lists your tags with a checkbox
each and has a field for a new one (name and colour; it goes on the project right away). The tags
show as pills on the rows and as chips in the list header: click chips to show only the projects
that carry every selected tag (the × shows all again). *Group by tag* (the layers button) lists the
projects under each of their tags, untagged ones last; click a group's header (or press Enter on it)
to fold it. The list remembers the selection, the grouping and folded groups in this browser. *Manage
tags* (the tags button in the header) renames, recolours and deletes tags; deleting a tag removes it
from its projects, nothing else. When you leave a project, your tags on it go too.

**Automatic archiving.** The owner can let a project archive itself: *Project settings → Archive and
delete → Archive automatically*, then the number of days without activity (180 to start, 14 to
3650). It is off for every project until the owner switches it on. Activity is what people and
agents do in the project: editing text and files, comments, suggestions, claims and their reviews,
sign-offs, chats, new papers and sources; opening, reading and compiling do not count. The settings
show the date the project will be archived unless there is activity, and the project list shows
*archives in N days* during the last two weeks. Anyone who may archive can restore the project
(row menu or settings); it then gets the full number of days again before it is archived anew. A
week before, the owner gets a [notification](./notifications).

**Make a copy** (row menu, or *Make a copy* in the project settings; owners only) creates a new project
that belongs to you alone: all files with their current text (binaries too), main file, engine and
settings, the project's papers (with their *confidential* flag) and citation keys, the
[sources](./sources) with all their versions (and their *confidential* flag), and the claims with their
evidence and the checker's last verdict (each claim's passage is found again by its quote in the copied
file; claims whose passage is orphaned stay behind), and the validation groups with their order and
members. Papers and sources that are confidential in the original stay confidential in the copy and
cannot be made open there. Reviews and sign-offs are not current in the copy: each claim starts
*unverified* and each group unsigned, showing "verified in the original by X on D" (or rejected, or
signed off) until someone verifies or signs off again in the copy.
Members, share links, comments, suggestions, builds, git history, named versions, project chats and the
review and sign-off logs are not copied, and a web link that was still being fetched has to be refetched. Guests of a share link cannot
copy.

### Export and import

**Export** (project settings → *Export*, owners only) writes the whole project into one file,
`<project>-<date>.sqaproj.zip`: files with their full edit history, papers with their PDFs and analysis,
sources, claims with evidence and review logs, validation groups, comments, suggestions, chats, reports,
builds with their PDFs, named versions and the git history. Members travel as names and accounts; share
links, agent tokens, invitations and notifications do not. The file holds the **confidential** papers
and sources too, whole; every export is recorded, so keep the file where only people who may read them
can reach it. The export runs in the background; *Download* appears when it is ready and stays for a day,
for you only.

**Import project** (the project list's header; on a phone in the *New project* dialog) takes a ZIP — or
drop it anywhere on the project list, or on the import dialog — and makes it a **new** project of yours;
nothing that exists changes, and importing the same file twice gives two projects. It takes both project
archives and [ordinary LaTeX projects](#import-from-overleaf-or-a-folder) and tells them apart by itself.

In a project archive, papers and sources keep their *confidential* flag and lock. People are found by
their account:

- an archive this instance exported (and nobody changed), or one an admin imports: they become members
  again with their old role, and what they wrote stays theirs;
- any other archive: they are **invited** with their old role and decide themselves; what they wrote
  keeps their name as text, and their reviews and sign-offs show as "in the original" until someone
  verifies again.

People the instance does not know survive as names. The report after the import lists who became a
member, who was invited and who is only a name. Running builds and chat answers do not continue; when
the other instance used a different embedding model, papers are embedded again in the background.
Admins move large projects with `sqa-papers export-project` / `import-project`
([Project archives](../develop/project-archive)).

### Import from Overleaf or a folder

In Overleaf choose *Menu → Download → Source* and import that ZIP; a zipped LaTeX folder works the same
way. The project is named after the ZIP. The result shows

- the **main file** and the **engine**, both of which you can change right there. The main file is the
  document that loads the others (not a cover letter, a chapter or a standalone figure). The engine comes
  from a `% !TeX program` line, a `latexmkrc` or packages such as `fontspec`, else it is pdfLaTeX. An
  Overleaf ZIP does not say which compiler was set there.
- each **`.bib` file with papers in it**, with
  [*Move to Literature*](./writing-references#move-a-bib-to-literature). Nothing moves until you ask.
- what was **converted**: sources in an older encoding such as Latin 1 become UTF-8, together with their
  `inputenc` line.
- what was **left out**: a `.git` folder (to keep a history, [push it](./writing-sharing#bring-an-existing-repository)),
  and files whose name starts with `-`.

Builds do not read a `latexmkrc`, and they run in the project's top folder; the result says so when either
matters. A project may have up to 2000 files and 200 MB unpacked. A `sqa-refs.bib` at the top (from a ZIP
download or clone of a project here) goes back to Literature under its keys.

## Roles

| Role | May |
|---|---|
| Viewer | read, compile, download, clone |
| Commenter | also comment |
| Editor | also edit text and files, link claims, suggest and accept edits, push |
| Owner | also manage members and delete the project |

The creator is the owner. **Share & members** in the project rail lists everyone with
their role. The owner invites people there by typing the first two or more letters of their user
name or of a word of their name (the search shows at most ten matching accounts that are neither
members nor invited yet, with nothing but their names), changes roles and removes members;
everybody else sees the list read-only. An invitation waits under *Invitations* on the invitee's
project list until they accept or decline it; until they accept, the project is not in their list
and they cannot open it. The owner sees pending invitations below the members and can withdraw
them.
Administrators have no implicit access: they see a project only as a member. People without
an account work through [share links](./writing-sharing).

## The editor

Inside a project the side rail is the project's activity bar (see
[Getting started](./getting-started#finding-your-way)). **Files** opens the side panel with the
file tree (headed by the project title) and the **Outline** below it; **Search & replace**,
**Review** (comments, claims and suggestions), **Git & history** and **Share & members** open their
panels in the same place. Click the
highlighted rail icon again to hide or show the panel.

Above the editor sits a slim toolbar: *Compile* (its menu holds the compile target, *Word count…*
and auto-compile), the build status, *First error*, presence (initials of everyone else with a file
of the project open; they spread apart on hover and the hint names the files they are in), the
layout switch and downloads. A running build and a build newer than the
PDF shown are also shown at the left end of the PDF's own bar.

In a narrow window every top bar and panel header stays one line, folding its least important
items first: presence goes, then downloads, track changes and *First error* move into a **…** menu
at the bar's end, then the build status, the layout switch and *Compile* shrink to icons; the
project name shortens with an ellipsis. Widen the window and they come back.

The columns, all resizable and remembered per project:

- the **side panel** of the rail (Files + Outline, Search, Review, Git & history, Share & members);
  **Review** lists the comments, claims and suggestions ([the Review panel](./writing-review#the-review-panel)),
- **Source**: tabs of open files with the editor and the *Problems* panel below,
- **PDF** of the latest build.

Rename the project, change engine, main file, auto-compile and spell check, manage agent tokens,
archive or delete in the **project settings** (gear at the foot of the rail). Literature and
Chat replace editor and PDF in the main area; the open files stay as they are and come back with
**Files**.

**Layout.** *Source*, *Both* or *PDF* hides or shows the source and PDF columns. Opening a file
while in *PDF* switches to *Both*; so does a jump to the PDF while in *Source*. With two screens,
put the PDF in [a window of its own](#the-pdf-in-a-separate-window).

**File tree.** Create files and folders, upload (also by dropping files on a folder or the
empty area; a `.zip` is unpacked), rename, move by dragging onto a folder, delete (after a
confirmation). New files and folders are named in place, in a row where they will appear, and a
rename edits the name in its row: Enter or clicking elsewhere takes it, Escape gives up; a name
the server would refuse (or one that is taken) turns the field red. A new file may be typed as a
path (`sections/intro.tex`). Open folders draw a vertical guide beside their contents; the main
file carries a star, the document whose PDF is on screen an eye. Right-click a row or the
empty area for the menu (new file, new HyLiMo [diagram](./writing-diagrams), new folder, upload, copy path, download, set as main file, rename,
delete).

| Key | In the file tree |
|---|---|
| ↑ / ↓, Home / End | Previous / next row, first / last row |
| → / ← | Open a folder, then go into it / close it, then go to its parent |
| Enter, Space | Open the file, or open/close the folder |
| F2 | Rename in place |
| Delete | Delete (asks first) |
| Letters | Jump to the next row starting with them |

Text files (`.tex`, `.bib`, `.sty`, `.cls`,
`.txt`, `.md` and similar, UTF-8) become live documents; everything else (images, PDFs, fonts)
is stored as a binary and shown as a preview where possible. Generated files such as
`sqa-refs.bib` are marked *Generated, read-only*. Uploads are limited to 100 MB; a zip to 2000
entries and 200 MB unpacked.

**Tabs.** Several files can be open at once. There is nothing to save: every keystroke is
shared with everyone else at once, and the cursors of others are shown in their colour.
Close a tab with its × or a middle click; drag tabs to reorder them.

**Autocompletion** offers commands, environments (with `\end` added), labels inside `\ref`-like
commands, bibliography keys inside `\cite`-like commands (also after a comma), project files in
`\input`, `\include` and `\includegraphics`, and package names; a citation key can also be
found by a word of the paper's title or an author. Resting the mouse on math shows a **KaTeX
preview** above it. **Hovers** show the project paper behind a citation key (with a link that
opens it in Literature) and the context of a `\ref` label. The math preview knows the project's own macros: `\newcommand` (also with an
optional argument and its default, `\newcommand{\vect}[2][x]{…}`), `\renewcommand`,
`\DeclareMathOperator` and simple `\def\name{…}` or `\def\name#1#2{…}`.

**Math symbols.** The *Σ* button in the tab bar opens a palette of Greek letters, operators,
relations, arrows and other symbols. A click inserts the command at the cursor, wrapped in
`$…$` when the cursor is not in math; commands with arguments (`\frac`, `\sqrt`, `\mathbb`, …)
are inserted with fields you move through with Tab.

**Images.** Paste an image (a screenshot, for example) or drop an image file into a `.tex` file:
it is uploaded to `figures/` under a free name (`figures/plot.png`, `figures/plot-2.png`, …;
clipboard images are called `figure`) and a `figure` environment with
`\includegraphics[width=\linewidth]{…}`, an empty `\caption{}` (the cursor lands there) and
`\label{fig:…}` is inserted. PNG, JPEG and PDF are kept as they are; GIF, WebP, SVG and other
formats are converted to PNG. Editors only. Copied text that comes with a picture of itself (from
Word, for example) is pasted as text.

**Spell checking** is off unless the project turns it on: project setting *Spell checking* =
English or German. The server checks the words (Hunspell dictionaries `en_US` and
`de_DE_frami`); unknown words get a wavy blue underline. Only prose is checked: command
names, math, comments, the arguments of `\cite`, `\ref`, `\label`, `\begin`/`\end`,
`\usepackage`, `\includegraphics`, URLs and similar, verbatim-like environments, acronyms
(`BERT`, `GPUs`) and camel case (`iPhone`) are skipped. Put the cursor on an underlined word and
press **Ctrl+.** (or click the light bulb) for suggestions and *Add “…” to the project
dictionary*; the project dictionary (editors may add words) is shared by everyone in the project.

**BibTeX files** (`.bib`) are highlighted (entry types, keys, field names, values, `@string`,
`@comment`), every entry folds, `@` completes entry types (with their required fields) and a
field name completes at the start of a field. Hovering over an entry key tells whether the
project matched it to one of its papers (by DOI, arXiv id or title) or not. The generated
`sqa-refs.bib` stays read-only.

**Outline.** Sections, figures and tables of the whole document in reading order, starting at
its root file with `\input`/`\include`/`\subfile` expanded in place. It shows the document the
open file belongs to: the main file's while you edit the main file or one of its inputs (or no
`.tex` file), another root document's (a second `.tex` file with `\documentclass`) while you edit
that one or its inputs. A file that no root document includes appears only while it is open, with
its own inputs. A click jumps to the source; the section under the cursor is highlighted and,
when it sits in a collapsed section, revealed. The chevron of a row (or ←/→ on it, as in the file
tree) collapses and expands it; the header's buttons collapse or expand all. This browser
remembers the collapsed rows per project and root document. Clicking the **Outline** title folds
the whole outline away to one line at the bottom of the Files panel (dragging it shut does too); a
click on that line brings it back, and the choice is kept per project. **Ctrl+Shift+O** lists the sections,
figures and tables of the open file to jump to.

## Citing by drag & drop

Drag a piece of the literature into a `.tex` file to cite it where it belongs:

- **What can be dragged**: a row of the reader's structure list (a section of the outline, a
  figure, a table, an equation; not the paper's own references), a hit of the search over the
  literature, or a text selection in the PDF (its sentence is looked up by the text when you
  drop it).
- **Getting to the editor**: the reader replaces the manuscript in the main area, so rest the drag
  on **Files** (or Search) in the activity bar for a moment: the manuscript opens and the drag
  goes on. A thin caret in the editor marks where the item will land.
- **Drop**: the paper gets its citation key (a key from your own `.bib` is kept; otherwise it
  comes from `sqa-refs.bib`) and `\cite{key}` is inserted at the caret, with a tie after a word
  (`word~\cite{key}`). Dropped right behind (or inside) an existing `\cite{…}`, the key is added to
  it instead of a second command. The sentence around it becomes a [claim](./writing-claims) with
  the dragged item as evidence; if a claim already covers the place, the item joins its evidence.
  A short note at the bottom of the editor confirms what happened.
- **Alt+drop** inserts a quotation of the item followed by the cite: `\enquote{…}` when the project
  loads `csquotes`, else ``` ``…'' ```, with LaTeX special characters escaped and at most 400
  characters (longer text ends in `\ldots`).
- **Undo**: one **Ctrl+Z** takes the inserted text back (the claim stays and can be deleted in
  the Review panel).
- **Claim rows**: dropping an item on a claim's row in the Review panel adds it to that claim's
  evidence.

Only people who may edit the manuscript can drag and drop items (viewers and commenters cannot;
share-link guests do not see the reader). Items of confidential papers can be dragged by members
like any other; they never reach agent tokens or guests. Agents do the same with the
[`cite_item` tool](../agents/mcp).

## Reading the PDF

**Ctrl+wheel** or a **pinch** (trackpad or touch) zooms around the place under the pointer, so
what you point at stays under the pointer. The zoom buttons in the PDF's bar, *Fit width* and
**Ctrl+plus** / **Ctrl+minus** / **Ctrl+0** (after a click into the PDF) keep the middle of the
view in place. The same holds in the PDF window, the literature reader and Verify.

**Links** work as in a PDF reader: a citation, a `\ref`, an entry of the table of contents (with
`hyperref`) scrolls the PDF to its target; a web address (`\url`, `\href`) opens in a new tab.

**Citations**: rest the pointer on a citation in the PDF (such as `[10]`) to see the cited paper,
as when hovering `\cite{…}` in the editor: title, authors, year, venue and *Open in Literature* for
a paper of the project. With `hyperref` this works for every citation; without it, for numbered
or abbreviated labels in brackets when the line of source holds only one `\cite`. The PDF window
shows the card too (with `hyperref`), without *Open in Literature*.

## SyncTeX: between source and PDF

- **Source → PDF**: press **Ctrl+Alt+Enter** (Cmd+Alt+Enter on a Mac) or click the small `›` in
  the gutter of the cursor's line. The PDF scrolls there and highlights the line.
- **PDF → source**: **double-click** in the PDF. The file opens at that line; the column is
  refined from the words around the click.

Both need a build with SyncTeX data (every successful build has it).

## The PDF in a separate window

With two screens, the PDF can have a window of its own: click **Open the PDF in a separate window**
(the picture-in-picture icon at the right end of the PDF's bar). A window as tall as the screen opens
with only the PDF and its bar (page, zoom, search, download, build state); move it to the other
screen. If nothing opens, the browser blocked the pop-up: allow pop-ups for this site.

While the window is open, the editor uses the whole width and the layout switch shows
*PDF in a separate window* with **Show here**. The window stays live:

- it shows every new build by itself, keeping zoom and scroll position;
- **Ctrl+Alt+Enter** (or the `›` in the gutter) marks the cursor's line in the window and scrolls
  there; the selected comment, claim or suggestion and the draft being written are marked too;
- a **double-click** in the window opens the source at that place in the editor tab;
- a **text selection** in the window offers *Comment*, *Link claim*, *Suggest edit* and *Needs evidence*; the draft
  opens in the editor tab's Review panel, where you finish it.

With several editor tabs of the project open, the window works with the one you used last.
**Show here** (in the editor) or **Show the PDF in the editor again** (in the window) closes the
window and brings the PDF back at the page you were reading; closing the window does the same.
Share-link guests can open the window too. The Review panel stays in the editor tab.

## Back and forward

The two arrows at the left of the top bar, next to the project name, go back and forward through
the places you visited in the project, as in VS Code: papers and items in the literature reader,
the Claims area, chats, and in the editor the file and line you were at. A jump records a place: opening a
cited paper from the editor, the outline, SyncTeX in either direction (the PDF page too), a search result,
a problem, a comment or claim from the Review panel, the Claims area's *open in the editor*, and a cursor
move of more than ten lines or into another file. Typing and small moves do not. Back in the Claims area you
land on the claim you had selected, the queue scrolled as you left it (the address names that claim:
`…/claims?item=<id>`). Keys: **Alt+←** /
**Alt+→** (on a Mac **Ctrl+-** / **Ctrl+Shift+-**) and the mouse's back/forward buttons. The
browser's back button still steps through the pages; the history lives in the browser tab and
starts afresh when the page is reloaded.

## Keyboard shortcuts

| Keys | Action |
|---|---|
| Ctrl+S, Ctrl+Enter | compile (work anywhere in the editor) |
| Ctrl+Alt+Enter | show the cursor's line in the PDF |
| Ctrl+B, Ctrl+I | wrap the selection in `\textbf{}` / `\textit{}` |
| Ctrl+/ | comment lines in/out |
| Ctrl+Space | open the completion list |
| Tab, Shift+Tab | indent / outdent; inside an inserted snippet: next / previous field |
| Ctrl+Shift+[, Ctrl+Shift+] | fold / unfold the section, environment or BibTeX entry at the cursor |
| Alt+↑, Alt+↓ | move the line(s) up / down |
| Shift+Alt+↑, Shift+Alt+↓ | copy the line(s) up / down |
| Ctrl+Shift+K | delete the line(s) |
| Ctrl+D | add the next occurrence of the selection to the selection |
| Ctrl+Z, Ctrl+Shift+Z | undo/redo of your own edits (not those of others) |
| Ctrl+F, Ctrl+H | find / replace in the file ([Search and replace](./writing-search)) |
| Ctrl+Shift+F | search the whole project |
| Alt+←, Alt+→ | go back / forward ([Back and forward](#back-and-forward); Mac: Ctrl+-, Ctrl+Shift+-) |

On a Mac, Cmd replaces Ctrl (Cmd+Alt+[ / ] for folding). In `.tex` files Ctrl+I is italic,
not *trigger suggest* (use Ctrl+Space). Typing the `}` of `\begin{name}` adds the matching
`\end{name}` below, unless it already follows. `% region` … `% endregion` lines fold like an
environment. Ctrl+. opens the quick fixes of a spelling mark.

On a Mac, Cmd replaces Ctrl.

## More

- [Search and replace](./writing-search)
- [Compiling and downloads](./writing-compile)
- [Diagrams (HyLiMo)](./writing-diagrams): UML diagrams as text and picture, written to a PDF
- [References](./writing-references) and [claims](./writing-claims)
- [Comments, suggestions and the project chat](./writing-review)
- [Sharing, git and history](./writing-sharing)
- External agents can read and edit projects with a token: [MCP and REST](../agents/mcp#writing-projects).
- How the project agent and the agent tools work: [Writing: references and agents](../develop/writing-agents).
