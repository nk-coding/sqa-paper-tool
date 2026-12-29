# Compiling and downloads

**Compile** (or Ctrl+S / Ctrl+Enter) builds the PDF from the current live text of all files,
so it always includes the latest edits of everyone. A build runs at most 90 seconds by
default; viewers may compile too, a build changes no sources. If nothing changed since the last
finished build, that build is shown again instead of compiling anew, and a compile requested
while another one of the project runs waits for it. Below the editor role (viewers, view and comment links,
read-only tokens) a project compiles at most every 10 seconds; a faster request is refused with
"try again shortly".

The arrow next to *Compile* (editors) switches **Compile automatically after edits** and leads
to the **project settings** (gear at the foot of the project rail), where the build options live.
They are shared by all members; only editors change them:

- **Compile automatically after edits** (on by default): the server starts a build about 3 seconds
  after the last change, whoever or whatever made it (typing in any browser, a file upload, a git
  push, an agent), and at least every 30 seconds while someone keeps typing. No browser needs to
  stay open: opening the project later shows the stored PDF right away, and if the sources changed
  since its last build (or it was never built), a new build starts at once while the previous PDF
  stays on screen. Builds that change nothing are skipped.
- **Engine**: `pdflatex` (default), `xelatex` or `lualatex`.
- **Main file**: any `.tex` file of the project. Renaming or moving the main file
  updates the setting. Its path may only contain letters, digits, `_`, `.`, `+`, `-` and inner
  spaces, and each part must start with a letter or digit.
- **Spell check**: *Off* (default), *English* or *German*; the server's Hunspell dictionaries
  check the prose of the text, not commands, math, keys or labels (see
  [the editor](./writing#the-editor)).

**Figures** may be PDF, PNG, JPEG or EPS (and TikZ/PGF drawn in the document), with every engine;
EPS figures are converted to PDF on the server before TeX runs.

## Compile targets

A project can hold several root documents (`.tex` files with their own `\documentclass`), for example
a long and a short version of a paper. **Compile takes the open document**: the file you have open if it
is a root document, otherwise the document that `\input`s or `\include`s it (the one on screen if it does,
then the main file, then the others). If no document contains the open file, or no `.tex` file is open,
Compile builds the document on screen again. Opening a file alone does not change the PDF; the next
compile does.

To build another document without opening it, pick it in the menu next to *Compile* under **Compile
target** (the main file is marked *main*, the document on screen has the check mark). It is compiled and
shown; the next click on *Compile* takes the open document again. In the file tree an **eye** marks the
document whose PDF is on screen.

The PDF, SyncTeX (double-click in the PDF, *Show this line in the PDF*), the
Problems panel, the PDF download and the word count follow the document compiled last. All this is
yours alone and remembered in this browser per project; others keep their own. If that file is
deleted or renamed, the main file is shown again.

With automatic compilation on, the server builds the main file and every other root document that
someone compiled or viewed in the last 24 hours after each change. Each version compiles in its
own work directory, so their auxiliary files never mix.

Builds run `latexmk` on TeX Live 2026 (the full distribution: every package and font in it), so BibTeX or Biber, makeindex and reruns happen as
needed. Every build starts in the same per-project work directory, so auxiliary files survive
and later builds are faster. Some things are switched off for safety:

- no shell escape except for `minted`, which works: `\write18` and similar cannot start programs,
- a `latexmkrc` in the project is ignored,
- TeX may only read and write files inside the project, and has no network,
- the folder `sqa-out/` and names starting with `.sqa` are reserved and not compiled; no file
  or folder name may start with `-`; projects larger than 200 MB are not compiled at all.

## Build status and problems

The pill next to *Compile* shows the result: *Compiled*, *Failed*, *Timed out* or *Error* (the
compile service failed), with the number of errors and warnings. A failed build keeps the
previous PDF on screen; the PDF header names the build it shows. A new build keeps the PDF's
zoom and scroll position, so the place you were reading stays in view.

The **Problems** panel below the editor lists errors, warnings and bad boxes of the latest build,
grouped by file and filterable by severity; a click opens the file at the line. The same
diagnostics appear in the editor's gutter. *First error* (also the red icon in the editor toolbar)
jumps to the first error. Messages raised inside a TeX Live package are attributed to the
project file that loaded it, without a line.

Its warnings start with **citations no .bib file defines**: `\cite` keys that neither
`sqa-refs.bib` nor your own `.bib` files contain, each with every place it is cited and, for
editors, a quick fix ([References](./writing-references#unresolved-citations)). They are there
before the first build and update after each one; the collapsed panel counts them as warnings.
LaTeX's, BibTeX's and Biber's own "citation undefined" warnings for those keys are not listed
again.

The **Raw log** tab shows the full log: the LaTeX `.log`, then the `.blg` of BibTeX/Biber, then
the output of latexmk. It is searchable (Enter: next match, Shift+Enter: previous).

## Word count

*Word count…* in the menu next to *Compile* counts with `texcount` over the document on screen and everything it
`\input`s or `\include`s: words in the text, in headings and in captions, plus inline and
displayed formulas.

## Downloads

The download menu offers

- **PDF of the latest build** (the newest build that produced a PDF), and
- **Sources as ZIP**: the live state of all files, generated ones such as `sqa-refs.bib`
  included, so the zip compiles elsewhere as it is.

Everyone with access to the project, including view links, may download.
