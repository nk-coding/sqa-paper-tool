# Compile service

LaTeX runs in a separate container, never in the API process. Code: `compiler/sqa_compiler/`
(the service, stdlib-only Python), `infra/Dockerfile.compiler`, `backend/src/sqa_papers/builds/`
(client, build rows, log parser, position builds), `api/routes/builds.py`; in the browser
`frontend/src/lib/synctex/`, `frontend/src/lib/positions/` and `components/editor/pdf/`.

```
 POST /api/projects/{id}/compile ─▶ builds.service ── tar of changed files ──▶ compiler :8060
   materialise live sources            ◀── tar: result.json, output.pdf,        (TeX Live full,
   project_builds row, blobs                output.synctex.gz, .log, .blg,         sandboxed)
                                            .aux (cite lines), biblatex's .bbl,
                                            output.sqapos of a position build)
```

## Backend side (`builds/`)

- `compile()` materialises the live state of every file (`projects.materialize`), leaves out
  the reserved `sqa-out/` folder and `.sqa*` names, refuses projects over
  `COMPILE_MAX_PROJECT_MB` (200) and inserts a `running` row in `project_builds` with the next
  per-project number (advisory lock; rows still `running` long after the timeout are marked
  `error`). **No database connection is held while TeX runs.** A `build` project event is
  published at start and end.
- The client (`builds/client.py`) asks the service for the manifest of its warm directory and
  sends only files whose SHA-256 differs, plus the full manifest. If the warm directory changed
  meanwhile (eviction, restart, a concurrent build) the service answers 409 with the missing
  paths and the request is repeated once.
- **Without a compile service** (`COMPILER_URL` empty; Helm `compiler.enabled: false` renders it
  so) there are no automatic builds, and a compile or word count answers *Compiling is not
  available on this server* (a build with status `error` and that message in its diagnostics)
  instead of a connection error.
- PDF, SyncTeX and the log (main `.log` + `.blg` + latexmk output) become blobs on the build
  row; the diagnostics and their counts are stored as JSON. `GET …/builds/{n}/output.pdf`
  serves single ranges (pdf.js loads in chunks).
- `COMPILE_TIMEOUT` (90 s) bounds a build; `GET /api/projects/{id}/wordcount` runs `texcount -inc
  -sum` the same way. Unchanged sources answer the word count from a per-process cache.
- **Main file name.** The main file reaches latexmk and texcount command lines, so its path
  segments may only hold letters, digits, `_`, `.`, `+`, `-` and inner spaces, starting with a
  letter or digit (`projects/paths.is_safe_main`, the same rule as the service's `safe_main`).
  A project update with another main file is refused; an older project with one gets 422
  `invalid_main_file` on compile. No project path segment may start with `-` (it would read as
  an option); older files with such a segment are left out of builds.

### Citation labels

Wherever a paper stands beside the manuscript, the UI shows the short citation the compiled PDF prints
for it ("[10]", "[Knu84]", "Smith et al., 2020"), so a reader finds it in the PDF and back. The label is
read from what LaTeX wrote, never guessed (`builds/cite_labels.py`), and kept on the build
(`project_builds.cite_labels`, cite key → label, migration 041):

- The compile service returns the `\bibcite` lines of the `.aux` (and of `\include`d chapters' `.aux`
  files) and, for biblatex, the `.bbl`; nothing else of them. BibTeX styles and a hand-written
  `thebibliography` put the printed label there.
- natbib writes number, year and authors whatever the document prints, and biblatex numbers entries only
  while typesetting: there the PDF's text decides between "[3]" and author-year. biblatex entries count
  in the `.bbl`'s order; one with `skiplab` (`dataonly`) takes no number, one with only `skipbib` does.
- `GET …/cite-labels[?main=]` gives `{build, labels: {key: label}, papers: {paper id: [keys]}}` of the
  target's newest build with a PDF; agents read it as `cited_as` on the paper evidence of
  `list_project_claims`.
- A build from before labels were kept (NULL) is not reused and counts as stale, so opening the project
  builds it once more. Labels that cannot be read never fail a build.
- **In the browser** the session loads them for each new build with a PDF into `lib/citeLabels.ts`, and
  `CiteLabel.vue` draws the pill: on evidence rows and claim cards, suggested evidence, a claim's cite
  keys, the PDF's citation card, the Literature list and the paper reader's header. Evidence of a paper
  the PDF does not cite says *not cited* rather than nothing. The blue pills *inside* an evidence
  sentence are another thing: the cited paper's own numbering (ADR 12). The Literature list stands in the
  order of these labels (numbers as numbers), papers the PDF does not cite after them.

Guards: `test_papers_carry_the_citation_label_the_compiled_pdf_prints.py`,
`test_builds_compile_end_to_end_in_the_tex_image.py` (real TeX),
`everyPaperBesideTheManuscriptShowsHowThePdfCitesIt.test.ts`.

### Reuse, coalescing, cooldown

Viewers, view links and `projects:read` tokens may compile too (a build changes no sources), so
compiles are deduplicated per project under the `builds:<project>` advisory lock:

- **Identical builds are reused.** The source key (SHA-256 over engine, main file and the manifest
  of the materialised sources) is stored on the build row (`project_builds.source_sha256`, not
  part of the API; migration 008 moved older rows' `counts._sources` there). If the newest build
  ended `success` or `failed` with the same key,
  it is returned without compiling. `error`/`timeout` builds are always retried.
- **Concurrent requests coalesce.** While a build of the project runs, further requests wait for
  it (polling, bounded by `COMPILE_TIMEOUT` + 60 s, then 503 `busy`). Viewer-level callers get
  that build; editors get it if the key matches and otherwise compile again once it is done.
- **Viewer cooldown.** Below the editor role a new build starts at most every
  `VIEWER_MIN_INTERVAL` (10) seconds per project; otherwise 429 `rate_limited` with a
  `Retry-After` header.
- **Link quota.** All holders of one share link together start at most
  `hourly_limits.LINK_COMPILES_PER_HOUR` (20) new builds an hour; reused and awaited builds are free;
  otherwise 429 `link_quota_exceeded` with `Retry-After` ([Accounts → Guest quotas](./auth#guest-quotas-and-model-call-limits)).

### Automatic builds

The server compiles a project by itself whenever its sources change, so there is always a stored
PDF to present, also after a git push, an agent's edit or when the editing browser was closed
early. Code: `builds/auto.py`, started by the worker (`builds/worker_hook.py`, `PARALLEL` = 2
threads per worker process).

- **Marking.** Every writer of compilable sources sets `projects.sources_changed_at = now()` and,
  unless a build is already pending, `projects.autobuild_since = now()` (`auto.sources_changed`,
  migration 012): the Yjs append (`ydocs/store.py`, so live edits, git push merges and token
  agents alike), `projects.registry.touch` (file create, upload, move, delete, template files) and
  a project update of main file or engine (or switching `auto_compile` on).
- **Finished changes build at once.** A change that is complete in one go marks the project *urgent*
  (`autobuild_since = '-infinity'`, `auto.SOURCES_CHANGED_NOW`), so its build starts as soon as a
  builder wakes: every structural change (`touch`: an upload, a diagram's exported PDF, a new, moved
  or deleted file), a new main file or engine, and a text edit of at least `BIG_EDIT` (12)
  characters inserted plus deleted (`auto.is_big_edit`): a paste, a cut block, an inserted snippet,
  an agent's replacement. The live room measures each client update by the `Y.Text` delta it
  produced (`Room._on_edit`); `ydocs.service` by its edit list.
- **Diagram sources wait for their PDF.** A live edit (the editor's room) of a `.hyl` or `.drawio`
  file marks nothing (`auto.DIAGRAM_SOURCE`): TeX reads only the exported PDF, which that browser
  uploads 1 s later, and a build started for the source alone would make the PDF's build wait
  for it. Agents' and pushed diagram edits still mark the project, so the `build` event makes a
  browser's diagram sweep export them ([Diagrams](./diagrams#when-it-is-written)).
- **Typing waits briefly.** Other edits are due when the sources have been quiet for `DEBOUNCE`
  (1 s), or when the oldest unbuilt change is `MAX_DELAY` (8 s) old, so continuous typing still
  yields a build every 8 s. Why not shorter: a build started mid-word is not cancelled, and the next
  one waits for it (one build per project at a time), so a premature build delays the useful one;
  1 s is past the usual pause between keystrokes but well inside the pause at the end of a phrase.
  The cost is more builds than the former 3 s / 30 s, most of them reused or quick on the warm
  compiler.
- **No polling.** A trigger (migration 036) sends `NOTIFY autobuild` whenever a change leaves a
  project pending; one `LISTEN` connection per worker process (`auto._listen`) wakes all builder
  threads (`_Waker`). Between notifications a builder sleeps until the next pending project falls
  due (`auto.next_due_in`), at most `IDLE_POLL` (5 s) in case the listener is down. An urgent change
  is therefore built within milliseconds of its commit; typing within `DEBOUNCE` of the last key.
- **Claim.** One `UPDATE projects … WHERE id = (SELECT … FOR UPDATE SKIP LOCKED LIMIT 1)` clears
  `autobuild_since` and returns the project, so with several worker processes each pending project
  is claimed once; a change after the claim marks it again. Projects without a manuscript or with
  `settings.auto_compile = false` are claimed and dropped without a build.
- **The build** goes through `service.compile` like any other, so identical sources reuse the newest
  build, a running build is waited for, the `builds:<project>` lock serialises it with browser
  compiles and the `build` events reach every open browser. Its principal is the server itself
  (`auto.SYSTEM`): `started_by` is NULL and it counts as an editor (no viewer cooldown; it is not
  a person's quota, and only writers can cause one).
- **Compile on open.** Reading the build list (`GET …/builds[?main=]`, which the editor does when it
  opens a project or switches the compile target, view links included) calls
  `auto.request_if_stale`: if the last source change of that target is neither covered by its
  newest `success`/`failed` build nor settled by an automatic build
  (`project_build_targets.settled_at`: the claim time of the last automatic build of the target that
  ended `success`/`failed`/`timeout`, reused or new, or was refused as unbuildable, e.g. no main
  file), the build is made due at once. Nothing is marked while a build of the target runs or within
  `VIEWER_MIN_INTERVAL` after its newest one ended, so `error` builds (compile service down) are
  retried at most that often (the `build` event at the end of a build makes every browser read the
  list again, which must not start the next attempt) and a reader can cause at most the builds that
  the current sources need. The request itself never compiles.
- **No compile in the browser after edits.** The editor used to compile 2.5 s after the local user
  stopped typing. That only covered changes typed in an open browser and compiled the same change
  once per open browser (deduplicated by the source key, but still one request each). Now the
  server is the only place that decides: the browser compiles only when asked (*Compile*,
  Ctrl+S / Ctrl+Enter) and otherwise follows `build` events; the status pill turns to
  *Compiling* when the server's build starts (about as soon as before). The PDF pane keeps the
  newest build with a PDF (`builds.ts` `pdfBuild`, found in the last 20 builds on open) while a
  newer build runs or failed.

### Compile targets

A project has one main file (`projects.main_path`, project settings or "Set as main file"), but
several versions of a document can live side by side (`paper.tex`, `paper-short.tex`). Every
**root document** (a `.tex` file with `\documentclass` outside a comment, `service.is_root`) can be
compiled and viewed on its own:

- **API.** `GET …/compile-targets` lists `[{path, main}]` (main first). `POST …/compile` takes an
  optional `{"main_path"}`; a target other than the main file must be a safe path
  (`paths.normalise`, `is_safe_main`), end in `.tex`, exist and be a root document, else 422
  `invalid_main_file` / `no_main_file` / `not_a_root_document`. Viewer-level callers keep their
  limits: the cooldown counts every build of the project, whatever the target. `GET …/builds?main=`
  and `GET …/wordcount?main=` filter by target; the `build` event carries `main_path`. Tools of
  agents (`writing/agent.py`) stay on the main file.
- **Per target:** the newest build, waiting for a running build and reuse (the source key already
  contains the main file). The `builds:<project>` lock and the build numbers stay per project. A
  target other than the main file compiles in its own warm directory of the compile service
  (`<project>-<12 hex of SHA-256(path)>`, `service.warm_id`), because `sqa-out/output.*` (aux,
  bbl, fdb) of two documents must not mix.
- **Automatic builds** cover the main file plus every **active** target: one that was compiled or
  whose build list was read (`project_build_targets.requested_at`) within `ACTIVE_HOURS` (24 h).
  A target that disappears or stops being a root document is refused and drops out after 24 h.
- **Compile takes the open document** (`editor/shell/compileTarget.ts`, `latex/outline.ts` `compileRoot`):
  the open `.tex` file itself when it is a root, else a root whose `\input`/`\include`/`\subfile` tree
  reaches it (the document shown, then the main file, then the others by path), else the document
  shown. Before each compile the open editors' live text is
  read (`LatexProject.openDocument`, after waiting at most 3 s for just opened files to sync). Only a compile
  moves the document shown: opening files never swaps the PDF. The phone has no open file and compiles
  what it shows (`compileShown`). A document picked in the Compile menu is compiled and shown once
  (`compileDocument`); nothing is pinned.
- **The document shown is per browser** (`ProjectPrefs.target` in `lib/writing/prefs.ts`, null = the main
  file); when its file no longer exists, `compileTarget()` falls back to the main file. `builds.ts` lists,
  compiles and follows events of the document shown only, so the PDF pane, SyncTeX, the Problems panel,
  the PDF download and the word count all follow it. Guard:
  `compileTakesTheOpenDocument.test.ts`.
- **The eye in the file tree** (`pdfPath` in `tree/treeContext.ts`) follows the PDF on screen
  (`builds.shown`, its `main_path`), not the target: after a switch to a document without a PDF yet the
  pane still shows the old PDF, and the eye stays with it.
- **The editor outline** (`latex/outline.ts` `outlineRoot`) shows one root document at a time, the
  one the open `.tex` file belongs to (the active tab, else the last `.tex` tab that was active,
  `LatexProject.openTexFileId`):
  the first root, main file first and then the others by path, whose `\input`/`\include`/`\subfile`
  tree reaches it, so an input shared by two roots shows the main file's tree. It is not tied to
  the compile target: the outline answers "where am I in this document", the target "which PDF".
  Unlike `doc_order` (Verify queue), files the root never reaches are not appended: another root's
  sections would read as part of this document. A file no root reaches (an orphan) is its own root
  while it is open; with no `.tex` file open the outline shows the main file. Guard:
  `theOutlineShowsOnlyTheRootDocumentTheOpenFileBelongsTo.test.ts`.

The PDF *with suggestions* is not a build of this list: see [Preview PDF](./track-changes#preview-pdf).

### Position builds (exact PDF marks)

SyncTeX records source *lines*, files the text of a macro argument under the argument's closing line
(`\textcolor{black}{…}` over three lines: everything under the third), and word matching in the text
layer (see [SyncTeX](#synctex)) fails on generated text (macros, citation numbers, math). So the
server records where passages really are: after every build with a PDF (`success` or a `failed`
build that still produced one, manual or automatic) the worker compiles **the same source snapshot
once more as a shadow build** with invisible position markers. Code: `builds/texscan.py` (where a
marker is safe), `builds/markers.py` (insertion, TeX macros, records), `builds/layout.py` (layout
identity), `builds/positions.py` (queue, run, storage, API), migration 014; in the browser
`lib/positions/`.

**Markers.** The shadow copy of the sources gets `\sqaPOS{n}` (a start) and `\sqaPOE{n}` (an end)
in the main file's body and in every `.tex` file the body `\input`s/`\include`s (files included in
the preamble stay untouched). The definitions are one line prepended to the main file, so no line
number changes and the user's files never change. Both add a `\pdfsavepos` and a `\write` whatsit —
zero width, no text — whose write, expanded at shipout, records `n page x y baselineskip` in
`output.sqapos` (the compile service returns it like the log). The primitives come from expl3's
engine-neutral names (`\tex_savepos:D`, `\tex_lastxpos:D`), the page from `\ReadonlyShipoutCounter`,
so pdfLaTeX, XeLaTeX and LuaLaTeX behave the same. A start marker stands only before a character that
starts a paragraph in vertical mode anyway, so it may `\leavevmode`; an end marker acts only in
horizontal mode (after `\title{…}` it does nothing).

- **Item markers** at the start and end of every anchored passage (comment thread, claim,
  suggestion, needs-evidence mark; `anchors`, resolved against the same live text the snapshot
  holds), keyed by the **anchor id**. A boundary inside a word moves to the word's edge.
- **Sentence markers** at the start and end of every source line's text (`edge`) and at the
  sentence boundaries inside lines (`writing/latex.boundaries`, which knows "e.g." and "et al."),
  keyed by `(path, line, col, side)` of the snapshot (`col` in UTF-16 code units, like the editor).
  A one-sentence-per-line paper thus has a start and an end for every sentence.
- A requested point may move over **markup only** (`\textcolor{black}{`, closing braces), never over
  printed text (a ", which" after an end may be taken along). A point without a safe spot gets no
  marker; the browser falls back to word matching there. At most `PDF_POSITIONS_MAX_MARKERS`
  (20 000) spots per build, items first.

**Where a marker is safe** (`texscan`, which reads the text the way TeX tokenises it):

- only in running body text: the document body, plain groups and the text arguments of known text
  commands (`\textit`, `\emph`, `\textbf`…, `\textcolor`'s second, `\href`'s text, `\footnote`,
  `\mbox`, `\underline`…), list items, tabular cells, float bodies, environment bodies;
- never in the preamble, comments, verbatim-like environments (`verbatim`, `lstlisting`, `minted`,
  `comment`, `filecontents`…), `\verb`/`\lstinline`, math (`$…$`, `\(…\)`, `\[…\]`, `equation`,
  `align`…), pictures (`tikzpicture`…), `thebibliography`, the arguments of `\cite`-like commands,
  `\ref`/`\label`, `\url`/`\href`'s URL, sectioning, `\caption`, `\title`/`\author`, scaled or rotated
  boxes (`\resizebox`…, positions there would ignore the transformation), tabular preambles, the
  arguments of the document's own macros (arity from `\newcommand`/`\def`/`\newenvironment`/
  `\newtheorem`) and of unknown macros (they swallow every following group, and the next word gets no
  start, since such a macro might take one more argument);
- only at word boundaries: a start after a space (a real space token, not the one TeX swallows after
  a control word or a comment's line end), a paragraph break, an opened text group or a line-like
  command (`\item`, `\\`, `\begin{…}`), before a letter, digit, `` ` `` or `(`, and only when the token
  before is complete; an end after a printed character, inline math, a completed group or a control
  symbol, before a space, comment, closing brace or the end — never right after a control word (the
  swallowed space would become real) and never before the closing brace of a text font command
  (`\textit{…}` adds the italic correction of its last character). Hyphenation, ligatures and
  kerning stay as they were: a whatsit between a word and its space or before a word's first letter
  is skipped by TeX's hyphenation and changes no glyph pair.

**Layout identity.** Positions are used only when the shadow PDF looks like the real one
(`layout.difference`, read with PDFium: [PDF engine](./ingest#pdf-engine)): the same page count and, per page, the same words in the same order on
the same baselines (±0.05 pt), each at most 1 pt sideways. The sideways tolerance is for microtype:
pdfTeX looks for the character to protrude at a line edge skipping glue, kerns, penalties, marks and
empty boxes, but not whatsits, so a marker at the very start of a line (an `\item`'s first word) or
its end stops the protrusion of that one character (about 0.5 pt, its line's spaces stretch by as
much). A different line break, page break or float placement moves words much further or onto other
lines and gives `unavailable` with the first difference as the reason (logged). The PDF the user sees
and downloads is always the real build's; the shadow PDF is discarded.

**Queue and cost.** `positions_status` on the build row (migration 014): `pending` when a build with
a PDF finishes (`unavailable` with `PDF_POSITIONS=false`), then `running`, `ready` (a JSON blob,
`positions_sha256`) or `unavailable` (`positions_reason`). One thread per worker process
(`builds/worker_hook.py`) claims the oldest pending build whose build finished at least `DEBOUNCE`
(5 s) ago while no build and no position build of its project runs; a pending build of a target that
has a newer build with a PDF is skipped (superseded), and one whose live sources no longer have the
build's source key is `unavailable` (its newer sources get their own build). The shadow build runs in
its own warm directory (`<project>-<hash of the target>-pos`, so aux files never mix with the real
build's) as a **background** compile: the service runs it only with a slot to spare (with one slot,
when idle), one at a time, under `nice`, and otherwise declines with 429 — the build stays pending and
is tried again after `DEBOUNCE`. Same sandbox, limits and `COMPILE_TIMEOUT`. Real builds and their
`build` events never wait for it. The first position build of a target is a cold full compile
(about the real build's first run), later ones are warm (latexmk reruns only what changed). Off for
an instance with `PDF_POSITIONS=false` (Helm `config.pdfPositions`), for one project with the
setting `pdf_positions: false`.

**Refresh.** A comment, claim or suggestion made after the position build is not in it, and Compile
reuses the build while the sources are unchanged. So a reused build whose blob does not list every
anchor of the project (`anchors`, placed or not) goes back to `pending` (`positions.refresh`): only the
shadow build runs again. The API keeps answering `ready` with the positions it has until the new ones
are stored; if the attempt fails they stay. Guard:
`test_compiling_unchanged_sources_places_the_comments_made_since.py`.

**API.** `GET /api/projects/{id}/builds/{n}/positions` (gate and rules of the build's PDF and
SyncTeX: members, view links, `projects:read` tokens; the parity table lists it with the SyncTeX
tools, and `find_pdf_for_source` adds `exact` {start, end} of the line) answers
`{status: ready|pending|unavailable, reason?, items: {<anchor id>: {start, end}}, sentences: [{path,
line, col, side, edge, pos}]}` with `pos = {page, x, y, h}` in PDF points from the page's top-left:
`y` the baseline, `h` the baselineskip there. Answers are revalidated (ETag). Builds
carry `positions` (the status) and `positions_url`; a `positions` project event announces every final
state.

## The service (`compiler/`)

Internal HTTP API, no auth (only the backend reaches it): `GET /health` (200 with sandbox mode
and engines, plus a `warning` in mode `none`; 503 when the sandbox is unavailable),
`GET /projects/<id>/manifest`, `POST /projects/<id>/compile|wordcount` (body: tar with
`.sqa-request.json` + changed files), `DELETE /projects/<id>`. A compile is refused with 503
`sandbox_unavailable` when the sandbox (bwrap or k8s) is required but cannot run, and with 422 `engine_disabled` for
`lualatex` without a sandbox; the backend passes the service's explanation on to the build.

**Background compiles.** A request with `"background": true` (the position builds) never waits: it
runs only when it leaves a slot free for ordinary builds (with `COMPILER_MAX_PARALLEL=1`: when the
service is idle), at most one at a time, with `nice -n 10`; otherwise 429 `busy`. It returns
`output.sqapos` along with the usual outputs.

**Warm directories.** `<work_root>/<project>/work/` holds the project tree, `sqa-out/` inside it
is latexmk's `-outdir`, so `.aux`, `.bbl` and friends persist between builds and latexmk reruns
only what changed. `state.json` (outside the tree) records the synced hashes; files not in the
request manifest are deleted, files a run modified are reported missing. One run per project at
a time (otherwise 429), at most `COMPILER_MAX_PARALLEL` (2) runs overall, least recently used
directories are evicted beyond `COMPILER_MAX_WARM` (50).

**Nothing a run leaves is followed** (`nofollow.py`). The service works on the warm directory outside
the sandbox, in its own mount namespace, where `/var/lib/compiler` holds every project; a run could
leave `sqa-out/output.blg` as a symlink to another project's `main.tex` (it would come back as this
build's log) or a symlinked folder or temp file (the next sync would write into another project). So
the service opens every path component itself, from a directory it opened, with `O_NOFOLLOW`: a
symlink anywhere on the way is an error, and what it opens cannot lie outside the project. Outputs are
read only from `sqa-out/` itself and only if `fstat` says regular file (a FIFO would block); a synced
file is written to an `O_EXCL` temp name (`.sqa-tmp-<random>`, a name no project path can have) and
renamed over the target, which replaces a symlink instead of writing through it; the manifest check,
the deletion of unlisted files and of what a build pod deleted, and the transfer tar of mode `k8s` do
not follow links either. After every run symlinks, FIFOs, sockets and devices under the project
directory and its home are deleted, and every sync removes them from the project directory again. Guard:
`test_builds_the_compile_service_never_follows_a_symlink_a_run_left_behind.py`. The image itself runs
Python from read-only `/opt/compiler` (`WORKDIR`, `PYTHONSAFEPATH=1`, `PYTHONNOUSERSITE=1`), so not
even a file written into the work volume could be imported as code.

**The run.**

```
latexmk -norc -r /usr/local/share/sqa-compiler/latexmkrc -pdf|-xelatex|-lualatex -f -synctex=1
        -interaction=nonstopmode -file-line-error -shell-restricted -outdir=sqa-out -jobname=output ./<main>
```

`-norc` because a project `latexmkrc` would be Perl code; `-r` then loads only the service's own
fixed rules (`compiler/latexmkrc`, copied into the image under `/usr` so every sandbox can read it).
**No program latexmk starts on its own goes through a shell.** latexmk runs a rule's command string
with Perl's one-argument `system`, i.e. `/bin/sh`, with the file names in double quotes, where `$(…)`
and backquotes still expand, and several names come from the document: every `.idx` file it writes
(`\immediate\openout` to any name) gets latexmk's built-in makeindex rule, a `.bbl` it reads next to
an `.aux` of the same name gets a bibtex rule, and `\bibliography` and graphics names it cannot find
go to latexmk's kpsewhich pipe (`x$(sh<p.sh).idx` and `\bibliography{z$(sh<q.sh)}` ran commands).
So the rc file sets `$makeindex`, `$bibtex` and `$biber` to `internal` Perl subs that take the rule's
source and destination from latexmk's rule variables and call the program with an argument list,
replaces latexmk's `kpsewhich()` with a list-form pipe (and refuses to run if a latexmk update renamed
it), and turns the `fudge` options off (the subs run from the project root on `sqa-out/…` paths). A
name starting with `-` reaches a program as `./-name`. What still goes through a shell is constant:
the engine command (latexmk's options from the command line above and `./<main>`) and xdvipdfmx on
`sqa-out/output.xdv`; dvipdf, ps2pdf, previewers, `make` and the success/failure commands never run in
this configuration (the rc file's comment lists each). Glossaries (`\makeglossaries`:
`.glo`/`.acn`/`.slo`) and nomenclature (nomencl: `.nlo`) run `makeindex` with fixed argument lists on
the job's own files; and every `.eps` of
the project is converted beforehand with `repstopdf` (Ghostscript with `-dSAFER`) to
`sqa-out/<path>-eps-converted-to.pdf`, the name the epstopdf package looks for, so pdfLaTeX and
LuaLaTeX take EPS figures without shell escape (XeLaTeX's driver converts them itself). The glossaries
package's `makeglossaries` script is deliberately not used: it takes a style file name from the
document's `.aux` and passes it to a shell. Of the request, only the main file reaches latexmk's
command line, validated by `safe_main` and always passed as `./<main>` so it can never read as an
option (latexmk has no `--` and turns `--x` into `-x`); the engine is a whitelisted flag, jobname and
outdir are constants. File names the document chooses do reach makeindex, bibtex, biber and
kpsewhich, but only as list arguments (above); guard
`test_builds_a_main_file_cannot_inject_latexmk_options.py`, which replays both kinds of attack in the
image. The service
repeats the path checks of the backend: no `..`, dot or control characters, no `-` at the start
of a segment, nothing under `sqa-out/` or named `.sqa*`. When latexmk skips a rerun (sources
unchanged since a run with the same errors) and there is no log, one forced pass (`-g`) runs.
An old PDF is handed out only if the engine did not run at all; if it ran and wrote no PDF the
build has none.

**Sandbox** (`sandbox.py`). `COMPILER_SANDBOX` is `bwrap` (the image's default), `k8s` or `none`,
and the sandbox **fails closed**: there is no silent fallback to running TeX without namespaces or in
the service's own pod. Mode `k8s`, one pod per run for Kubernetes clusters whose nodes cannot be
changed, was decided in [ADR 1](./decisions/0001-one-pod-per-compile) and is described
[below](#mode-k8s).

| Mode | What |
|---|---|
| `bwrap` | new user/pid/net/ipc/uts namespaces, fresh `/proc`, read-only `/usr` and `/etc`, only the project directory and a private home writable, no network, no nested user namespaces (`--disable-userns`). **Trusted users only** (logged at start) |
| `bwrap-proc` | the same with the container's `/proc` bind-mounted read-only (when `/proc` is masked) |
| `k8s` | only when `COMPILER_SANDBOX=k8s` is set (the Helm default): every run in a build pod of its own that holds only this project's directory and home, `restricted` Pod Security, no network but the callback to the service pod, in a namespace of their own; no job before the network self-test has passed |
| `unavailable` | `COMPILER_SANDBOX=bwrap` (or any unknown value) but neither bwrap mode works, or `k8s` but the service cannot run build pods: `GET /health` answers 503, the container never becomes ready, every compile and word count is refused with an explanation of what is missing |
| `none` | only when `COMPILER_SANDBOX=none` is set explicitly **and** `APP_ENV` is `development` or `test`; with any other `APP_ENV` (the default is `production`) the mode is `unavailable` with that reason. No namespaces, logged as a warning at start and carried in `/health`. **Single-tenant development only**: a document can read the container's files and other projects' warm directories; never for an instance with share links or external tokens |

`lualatex` is off in mode `none` (LuaTeX's `io.open` reads absolute paths despite
`openin_any=p`): `/health` leaves it out of the engines and a compile answers 422.
`COMPILER_ALLOW_LUALATEX_UNSANDBOXED=1` (Helm `compiler.allowLualatexUnsandboxed`) turns it back
on for a single-user setup. The development compose file defaults to `none` (most dev hosts
cannot run bwrap without the AppArmor profile), production compose to `bwrap`, and the Helm chart
to `k8s` (`compiler.sandbox`; `bwrap` stays available for clusters whose nodes carry the AppArmor
profile). `lualatex` is allowed in `bwrap` and `k8s`.

Always: `prlimit` (address space, CPU seconds, file size, process count), a wall-clock timeout
that kills the process group, kpathsea `openin_any=p` / `openout_any=p` (no reading or writing
outside the project), and **restricted shell escape** (`shell_escape=p` with
`shell_escape_commands=latexminted`, `sqa_compiler.sandbox.SHELL_ESCAPE_COMMANDS`): the one program a
document may start is minted 3's `latexminted`, Pygments behind a helper written for restricted mode,
so `minted` works; `\write18{…}` and LuaTeX's `os.execute` refuse everything else (guards:
`fixtures/tex-coverage/sec-*`). It runs inside the same sandbox as TeX. texcount runs from a patched copy
(`/usr/local/share/sqa-compiler/texcount.pl`, built in `infra/Dockerfile.compiler`): upstream
reads files with Perl's two-argument `open`, so an `\input{… |}` in a document ran a command; the
copy uses the read-only three-argument form, and the image build fails if the upstream line
changes so the patch cannot silently stop applying.

**Scope** ([ADR 4](./decisions/0004-one-pod-per-hostile-job#scope-the-helm-chart)). Only the Helm
chart's mode `k8s` is meant for untrusted editors. `bwrap` keeps one long-lived container with every
project's warm directory, so a kernel exploit from a document crosses projects: compose installs
with `bwrap` are for **trusted users only**, and the service logs that at start-up. `none` refuses to
run outside `APP_ENV=development|test` (the development compose file sets `APP_ENV=development`; the
Helm chart refuses to render `none`). Guard:
`test_builds_sandbox_none_is_refused_outside_development_and_test.py`.

bwrap needs unprivileged user namespaces: the compose file runs the container with the seccomp
profile `infra/seccomp/sqa-compiler.json` (below), the AppArmor profile `infra/apparmor/sqa-compiler` (allows exactly `userns`;
needed on Ubuntu ≥ 23.10, where `kernel.apparmor_restrict_unprivileged_userns=1`; load it on every
host or node and set `COMPILER_APPARMOR_PROFILE=sqa-compiler` or Helm `compiler.appArmorProfile`)
and `systempaths=unconfined` (a fresh `/proc`, and a writable `user.max_user_namespaces` for
`--disable-userns`), drops all capabilities and sets `no-new-privileges`. With
`compiler.sandbox: bwrap`, Helm sets `seccompProfile: Unconfined` and the `sqa-compiler` AppArmor
profile; leaving `RuntimeDefault` seccomp makes the compiler unready (mode `k8s` needs neither).

**The seccomp profile** (`infra/seccomp/sqa-compiler.json`, referenced from both compose files as
`seccomp=./seccomp/sqa-compiler.json`, relative to the compose file). Docker's default profile denies
`unshare`, `mount`, `umount2`, `pivot_root` and `clone(CLONE_NEWUSER)` without `CAP_SYS_ADMIN`, and
bwrap needs exactly those. The profile therefore allows by default and denies (EPERM) what Docker's
default denies that neither bwrap nor TeX uses: `ptrace` and the `process_vm_*`/`kcmp`/`pidfd_getfd`
family, the keyring (`add_key`, `request_key`, `keyctl`), `bpf`, `perf_event_open`, `userfaultfd`,
`io_uring_*`, the new mount API (`fsopen`, `fsconfig`, … — `fsconfig` was CVE-2022-0185 from a user
namespace; bwrap uses `mount(2)` only), `setns`, `open_by_handle_at`, kernel modules, `kexec_*`, raw
I/O ports and the system-wide reboot, swap, clock, quota and kernel-log calls. Only native 64-bit
architectures are listed, so 32-bit compat entry points are refused as a whole. **`--disable-userns`**
(bubblewrap ≥ 0.8; the image has 0.13): inside the sandbox nothing can create a further user
namespace, the usual door to kernel bugs reachable without privileges. The mode probe runs the same
argv, so a host where it does not work fails closed. Guard:
`test_builds_bwrap_runs_without_nested_user_namespaces_under_a_seccomp_profile.py`. **The remaining
trade-off:** a wider syscall surface than Docker's default for this one non-root, capability-less,
egress-less container in exchange for per-build namespaces.
Unconfined seccomp is not admissible under the "baseline" Pod Security Standard (label the
namespace `privileged` or install `infra/seccomp/sqa-compiler.json` on the nodes as a Localhost
seccomp profile). The `compile` network is `internal` (no route outside); only the backend and
worker share it.

The image is TeX Live 2026 **full** pinned by digest (`infra/Dockerfile.compiler`; one image for
dev, Compose and Kubernetes; ~6.5 GB unpacked, ~2.6 GiB compressed; a containerd node keeps both,
~9 GB). Full is every TeX Live
collection, so the image adds no TeX packages of its own: no `tlmgr` step, nothing fetched at build
time, and the base layers stay byte-identical from release to release, so a release pushes only the
image's own layers (~2 MB: user, font-cache seed, patched texcount, notice, latexmk rules, service
code, in that order so the service code changes last). The price is size: the medium scheme plus a
reviewed package list (2026-12-12 to 2026-12-14) was ~3.2 GB / 1.3 GB, but its `tlmgr install`
layer (~850 MB) was rebuilt and pushed again with every release. Ghostscript and the CTAN packages
under the AGPL stay in, as separate works listed with their sources in the image's
`THIRD-PARTY-NOTICES.md` ([Licensing](./licensing#compiler-image)); the dated TeX Live snapshot the
base image was installed from (`TL_REPOSITORY`, `TL_REVISION`) is where their sources are, and the
build fails if a new base image is pinned without moving those along.

**Guaranteed** is what the documents in `backend/tests/fixtures/tex-coverage/` use, each with the
engines its first line names; the guard
`test_builds_every_coverage_document_compiles_in_the_tex_image.py` compiles them in the image (it
skips without docker or the image): the classes IEEEtran (conference, journal, IEEEtrantools),
acmart (sigconf, acmsmall, manuscript, sigplan; BibTeX and biblatex), llncs with splncs04,
elsarticle, revtex4-2, KOMA-Script, memoir, beamer (with metropolis, also xelatex/lualatex),
standalone; amsmath/amsthm/mathtools/thmtools, algorithm2e, algorithmicx, listings, TikZ with common
libraries, tikz-cd, forest, pgfplots, pgfgantt, circuitikz, pgf-umlsd, bytefield, chronology,
dirtree, qrcode, booktabs, multirow, makecell, tabularx, longtable, threeparttable, colortbl,
siunitx, cleveref, hyperref, subcaption, wrapfig, enumitem, pdfpages, microtype, babel (English,
German) and polyglossia, csquotes, fontspec with unicode-math (xelatex, lualatex), natbib with
bibtex, biblatex with biber (numeric, authoryear, ieee, ACM), todonotes, acronym, glossaries,
imakeidx, tcolorbox, mdframed, tocloft/etoc/minitoc, and the fonts Libertine, Libertinus,
Inconsolata, newtx, newpx, Fira, Source Serif/Sans/Code, STIX 2, bbm, dsfont, ccicons, Times/Helvetica,
mathptmx and Latin Modern. Everything else in TeX Live is there too (every collection, every font);
the documents are the part a change of the base image must not break.

**Not available:** classes outside TeX Live (Springer `svjour3`/`sn-jnl`, LIPIcs, EasyChair, the
robotics conferences' `ieeeconf.cls`; upload the `.cls`/`.bst` into the project), programs other
than `latexminted` started through shell escape (e.g. `\write18`-based packages such as `gnuplottex`
or `svg`'s Inkscape conversion; convert such figures beforehand), and glossaries built with `xindy` (`\makeglossaries` with the default `makeindex` works
through the service's rules, as does nomencl).

**Updating TeX Live:** pin the new `texlive/texlive:latest-full` index digest (`docker buildx
imagetools inspect`), set `TL_REVISION` to the newest `revision` in the image's
`tlpkg/texlive.tlpdb` and `TL_REPOSITORY` to the `texlive.info/tlnet-archive/<date>/tlnet` snapshot
with the same revisions (usually the image's build date), rebuild and run the guard. Each such
update pushes the TeX layers once; releases in between do not. A package under the AGPL is listed
in the image's third-party notice automatically.

A luaotfload/font cache built at image build time seeds each project's `TEXMFVAR`, so the first
`lualatex` run does not spend ~10 s on it.

### Mode `k8s`

Code: `k8s.py` (the sandbox and its probe), `kube.py` (a stdlib Kubernetes API client), `build_pod.py`
(the manifest), `broker.py` (builds and their tokens), `internal.py` (the internal port), `pool.py`,
`transfer.py` (the tar format both ways) and `runner.py` (the build pod's side). `jobs.py`,
`workspace.py`, `outputs.py` and the backend protocol do not know the mode: `K8sSandbox.run()` keeps
the `Sandbox.run()` contract and returns once the run's results are in the warm directory.

**A run.**

1. `run()` packs the project directory (`work/`, `sqa-out/` included) and the project's home
   (`TEXMFVAR`) into an input tar together with `build.json`: the command, the limits and a fresh
   output token. It mints a build id and an input token.
2. It hands the build to a connected idle pool pod, or else creates a pod `sqa-build-<id>` with the
   callback URL, the build id and the input token in its environment.
3. The runner (`python3 -m sqa_compiler.runner`, uid 10002) marks itself non-dumpable, fetches the
   input (a pool pod receives it as the answer to its claim), unpacks it into `/work` and
   `/tmp/home` with the original mtimes, and runs the command with the same `nice`/`prlimit` prefix
   and only the `tex_env` variables as the local modes.
4. It posts back the regular files the run created or changed (size or mtime differ), the paths
   it deleted, the exit code, the duration and the output tail, then exits.
5. The service writes those files into the warm directory and **stamps each with its own clock**
   (`_collect` decides what is fresh by mtime against the service's clock, never the node's), removes
   the deleted paths, deletes the pod and returns the `RunResult`.

The service waits for the build timeout plus 30 s (pod start, transfer) and looks at the pod every
2 s. A pod that ends without a result (evicted, for example its emptyDir over the limit; OOM-killed;
its runner refused) is an error run with the pod's reason in the output. A pod that does not post in
time (unscheduled, with the scheduler's message; image not pulled) or that hit its
`activeDeadlineSeconds` is `timed_out`. Every pod is deleted when its run ends. A posted result with
unsafe member names (absolute, `..`) is refused with 400, nothing is written and the run is an error.

**The internal port** (`COMPILER_INTERNAL_PORT`, 8061, a second server beside the public 8060; no
Service exposes it). Build pods call back to `http://<COMPILER_POD_IP>:8061`, the compiler pod's own
IP and never a Service name: with several replicas a Service could route a build to a replica that
does not hold its warm directory, and the pod IP needs no DNS.

| Route | Token | Answer |
|---|---|---|
| `GET /internal/builds/<id>/input` | input token (the pod's environment) | 200 the input tar, once |
| `POST /internal/builds/<id>/output` | output token (inside the input) | 200 once; 400 unusable; 413 over `COMPILER_MAX_BODY_MB` |
| `GET /internal/pool/<pod>/claim` | the pool pod's claim token (its environment) | long-poll of at most 55 s: 200 a build's input tar, or 204 poll again |

Tokens are 256-bit random values sent as `Authorization: Bearer`, compared in constant time and
looked up only in their own build or pool pod; each works once (a claim token until a build is handed
out). Everything else is 403. The input token is used up before TeX starts. The output token never
appears in a pod spec or environment: it lives only in the runner, which is non-dumpable
(`prctl(PR_SET_DUMPABLE, 0)`), so its `/proc` entries belong to root and TeX, the same uid, cannot read
its environment or memory or attach to it.

**The build pod** (`build_pod.py`) is the ADR's manifest: `restartPolicy: Never`, no ServiceAccount
token, no Service links, `activeDeadlineSeconds` = `COMPILER_MAX_TIMEOUT` + 30 (a pool pod's adds
`COMPILER_K8S_POOL_MAX_IDLE`), `terminationGracePeriodSeconds: 5` (the runner, PID 1, exits on
SIGTERM); uid/gid/fsGroup 10002, `runAsNonRoot`, `RuntimeDefault` seccomp, no privilege escalation,
all capabilities dropped, read-only root filesystem with emptyDir `/work` and `/tmp` (each with
`sizeLimit`); requests 500m CPU, 512 MiB, 1 GiB ephemeral storage (`COMPILER_K8S_BUILD_RESOURCES`
overrides them and may add limits), limits memory `COMPILER_MEM_MB` MiB and ephemeral storage the work
size limit. Labels: `COMPILER_K8S_BUILD_LABELS` (the chart's NetworkPolicies select build pods by
them; `app.kubernetes.io/component: compiler-build` when absent) plus `sqa-paper-tool/build-role`
(`build` or `pool`), `sqa-paper-tool/owner-uid` (the compiler pod's uid) and
`sqa-paper-tool/build-id`. Build pods run in the **jobs namespace** (`COMPILER_K8S_JOBS_NAMESPACE`,
Helm `<release>-jobs`, [ADR 4](./decisions/0004-one-pod-per-hostile-job#the-fence)), which holds
nothing else; never beside the app's Secret and data volume. They carry no ownerReference: an owner
in another namespace counts as absent, and Kubernetes would delete the pod at once. At start-up the
service deletes the pods with its own owner uid (left over from a container restart), never another
replica's running ones, and the finished pods (`Succeeded`/`Failed`) of any replica, which no
garbage collector removes now; each network self-test repeats the latter. `activeDeadlineSeconds`
ends every pod whose service died.

**The pool** (`pool.py`). `COMPILER_K8S_POOL` (default 1) pool pods per replica are created in
advance, each with a claim token, and long-poll their claim. A build goes to the oldest pool pod whose
claim is waiting right now; without one it gets a pod of its own. A pool pod serves exactly one build
and is then deleted like any build pod. A check every 10 s, and at once after each hand-over, forgets
pool pods that failed or vanished, deletes those older than `COMPILER_K8S_POOL_MAX_IDLE` (default
3600 s; image updates and node drains reach them) and stray ones, and creates pods until `pool` are
unclaimed, never more. `GET /health` reports `"sandbox": "k8s"` and `"pool": {"wanted", "idle",
"starting"}` (idle: has polled; starting: created, not yet polling).

**Fail closed.** At start the probe checks that the settings parse, that `COMPILER_POD_NAME`,
`COMPILER_POD_NAMESPACE`, `COMPILER_POD_IP`, `COMPILER_POD_UID` and `COMPILER_K8S_IMAGE` are set, that
the API answers at `KUBERNETES_SERVICE_HOST`/`KUBERNETES_SERVICE_PORT` with the mounted ServiceAccount
token and CA (the compiler pod has no DNS), and that the ServiceAccount may create, get, list and
delete pods in the jobs namespace, that the jobs namespace is not the service's own, and that the
ServiceAccount may **not** create pods in its own namespace (`SelfSubjectAccessReview`s). Otherwise
the mode is `unavailable` with the reason.

**Network self-test** (`netcheck.py`, `netprobe.py`; ADR 4 "The fence"). Whether NetworkPolicy is
enforced depends on the CNI, which the chart cannot see. So at start-up and then every hour the
service starts a probe pod in the jobs namespace, labelled and shaped like a build pod (same image,
security fields and volumes, so the same policies and admission rules apply), which tries a TCP
connection to the service's own port 8060 (its pod IP) and to the Kubernetes API
(`KUBERNETES_SERVICE_HOST`, the address every pod gets). Its exit code is the verdict: 0 nothing
answered (`closed`), 3 a forbidden address answered (`open`), anything else, no scheduling within
120 s or a vanished pod `inconclusive`. Until the first `closed` verdict, and after any `open` one
until a later `closed`, the sandbox is unavailable: `GET /health` answers 503 with `"sandbox":
"unavailable"` and the reason, and every compile is refused. An `inconclusive` run keeps the last
conclusive verdict (before the first one: refused). After anything but `closed` the test repeats
after 5 minutes. `/health` carries `"network": {"state", "enforced", "checked"}`. The probe pod is
deleted after each run. Guard:
`test_builds_k8s_jobs_run_only_while_the_network_self_test_shows_the_fence_holds.py` (against the fake
API, a listening local port standing in for a policy that lets the probe through).

| Variable | Meaning |
|---|---|
| `COMPILER_SANDBOX=k8s` | the mode |
| `COMPILER_INTERNAL_PORT` | the internal port (8061) |
| `COMPILER_POD_NAME`, `COMPILER_POD_NAMESPACE`, `COMPILER_POD_IP`, `COMPILER_POD_UID` | downward API: `metadata.name`, `metadata.namespace`, `status.podIP`, `metadata.uid` |
| `COMPILER_K8S_JOBS_NAMESPACE` | where build and probe pods run (required; must differ from `COMPILER_POD_NAMESPACE`) |
| `COMPILER_K8S_IMAGE`, `COMPILER_K8S_IMAGE_PULL_POLICY` | the build pods' image (the compiler image) and pull policy (`IfNotPresent`) |
| `COMPILER_K8S_IMAGE_PULL_SECRETS` | JSON array of secret names |
| `COMPILER_K8S_BUILD_LABELS` | JSON object of labels every build pod carries |
| `COMPILER_K8S_POOL`, `COMPILER_K8S_POOL_MAX_IDLE` | pool size per replica (1) and the idle age in seconds (3600, at least 60) |
| `COMPILER_K8S_BUILD_RESOURCES` | JSON `{"requests": {…}, "limits": {…}}` over the defaults |
| `COMPILER_K8S_WORK_SIZE_LIMIT` | `sizeLimit` of `/work` and `/tmp` and the ephemeral-storage limit (`2Gi`) |
| `COMPILER_K8S_NODE_SELECTOR`, `COMPILER_K8S_TOLERATIONS` | JSON object and array for the build pods |

The guards run the whole round trip against a fake Kubernetes API, with the runner as a local
process (`backend/tests/k8s_fake_cluster.py`, `test_builds_k8s_*`, `test_builds_build_pod_*`). The
pod start-up time, the NetworkPolicies, RBAC and TLS to the real API server are checked on a cluster.

## SyncTeX

SyncTeX records absolute paths (`/work/sec/intro.tex` inside the sandbox). The service rewrites
every `Input:` line of `output.synctex.gz` to the project-relative path before returning it, so
the browser can map PDF positions to project files directly. It inflates at most
`MAX_SYNCTEX_INFLATED` (128 MB, `compiler/sqa_compiler/outputs.py`; a real file is a few MB per
100 pages): a document can make the engine write a small file that inflates to gigabytes, and
past the cap the build simply has no SyncTeX (not an error).

In the browser, `lib/synctex/` fetches the build's `.synctex.gz`, gunzips it with
`DecompressionStream`, parses it once per build and answers **forward** (line → page and
rectangle) and **inverse** (page point → file and line) search locally, without a round trip.
The inverse column is refined from the text around the double-clicked point
(`columnBySurroundingText`).

**Marking a passage** (the focused review-margin item, the claim in Verify mode, the line sent with
"Show this line in the PDF") is **exact** when the shown build's positions are ready and cover it
(`lib/positions/`, `reviewMark.markOf`): the item by its anchor id, the cursor line by its line's
edges, any other passage by its exact start and end point. The rects run from the start's x to the
line's end, whole lines in between and to the end's x on the last line; the lines are the outermost
hboxes SyncTeX has for the passage's source lines (extended to the next recorded line when the last
one has none, as for a macro argument), ordered by page, column and height, each clipped to its box;
the page paints them without word matching, only trimmed to the text items on each line (no indent,
no empty paragraph end). Positions are fetched once per build number; a `pending` answer is asked
again after the `positions` event. Otherwise — positions pending or unavailable, an item created
after the build, a position on no line of the passage — the mark is found as before, which needs more
than a line: SyncTeX records source lines, and a paragraph is often one line. `forwardSearchRange`
(`lib/synctex/range.ts`) gives the typeset lines of the source range per page; that is only the
region. The page then finds the passage's words in pdf.js's text layer (`components/pdf/passageMatch.ts`):
the LaTeX is cut into the runs it renders (comments and simple markup dropped, cut at `\cite`,
`\ref`, math), each run is matched loosely (whitespace, line-end hyphens, ligatures) in reading
order inside the region, runs cut by a page or column break by their longest prefix or suffix, and
the mark spans first to last run, rendered citations between them included. A source line that crosses
a page break has a region on both pages: when one page shows the whole passage, the viewer drops the
other pages' regions (`components/pdf/markPages.ts`), so a page without the words is not marked with
SyncTeX's rough box and the PDF scrolls to the page that has them. A passage that starts
or ends with a `\cite` or `\ref` (`embeddings~\cite{…}`) keeps an empty run at that edge, and the
mark takes in the marker the page shows beside its first or last run (`[10], [12], [14]`,
`(Smith, 2024)`, `3.2`); math or a footnote at an edge stays outside, its rendering is unknown. The DOM rects of that range are
merged per line fragment, like a selection. Only when no run is found does the mark fall back to
the SyncTeX line boxes. The viewer scrolls to a mark once per selection (a rebuild recomputes it
under the same nonce), only if it is off-screen and not within a second of the reader's own
scrolling.

## Log parser

`builds/logparse.py` turns the LaTeX `.log` and the BibTeX or Biber `.blg` into diagnostics
`{severity: error|warning|badbox|info, file, line, message, raw?, source}`. File paths become
project-relative (`None` outside the project); a message raised inside a TeX Live file is
attributed to the innermost project file on the file stack, without a line. Changes against the
original are listed in the module docstring.

## Licences

- **No AGPL or GPL code in the app** (the project-wide rule and its guards: [Licensing](./licensing)).
  No Overleaf code, no `codemirror-lang-latex` (≥ 0.5) or any
  Overleaf-derived grammar. The editor is Monaco (MIT); the LaTeX and BibTeX Monarch grammars
  (`frontend/src/components/editor/latex/grammar.ts`) were written for this project; parsing uses
  `@unified-latex/*` (MIT), math KaTeX (MIT).
- **Spell check on the server.** Monaco cannot use the browser's spell checker, so
  `POST /api/projects/{id}/spellcheck` checks the prose words the editor sends with spylls
  (MPL-2.0, pure-Python Hunspell) and the Hunspell dictionaries `en_US` and `de_DE_frami`
  (GPL/LGPL data, server-side only; the image installs `hunspell-en-us` and
  `hunspell-de-de-frami`, `SPELL_DICT_DIRS` points elsewhere, `scripts/spell-dicts.sh` fetches
  them into `DATA_DIR/hunspell` for development, and `scripts/dev.sh` runs it on first start). At most 2000 words per request; verdicts are
  cached per process; suggestions (slow for unknown words) get 1.5 s per request and are asked
  for again per word when the quick fix opens. The project dictionary is `settings.spell_words`
  (`POST …/spellcheck/words`, editors).
- **No GPL in the browser.** GPL tools run server-side only, as separate programs (git, TeX Live,
  latexmk, texcount, biber). The completion command list is hand-written; LaTeX Workshop's
  `data/packages/*.json` and TeXstudio `.cwl` files (GPL-derived) are not used.
- **Ports from LaTeX Workshop (MIT, © 2016 James Yu)**, each with the MIT notice in its header:
  the log parsers (`latexlog.ts`, `bibtexlog.ts`, `biberlog.ts` → `builds/logparse.py`) and the
  SyncTeX search (`locate/synctex/worker.ts` and the column refinement of `locate/synctex.ts` →
  `lib/synctex/locate.ts`).
  Its SyncTeX parser derives from synctex-js (MIT, © 2018 Thomas Durieux) and keeps that header
  (`lib/synctex/synctexjs.ts`).
