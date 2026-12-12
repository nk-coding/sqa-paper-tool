# Compile service

LaTeX runs in a separate container, never in the API process. Code: `compiler/sqa_compiler/`
(the service, stdlib-only Python), `infra/Dockerfile.compiler`, `backend/src/sqa_papers/builds/`
(client, build rows, log parser, position builds), `api/routes/builds.py`; in the browser
`frontend/src/lib/synctex/`, `frontend/src/lib/positions/` and `components/editor/pdf/`.

```
 POST /api/projects/{id}/compile ─▶ builds.service ── tar of changed files ──▶ compiler :8060
   materialise live sources            ◀── tar: result.json, output.pdf,        (TeX Live full,
   project_builds row, blobs                output.synctex.gz, .log, .blg,         bwrap sandbox)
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

### Automatic builds

The server compiles a project by itself whenever its sources change, so there is always a stored
PDF to present, also after a git push, an agent's edit or when the editing browser was closed
early. Code: `builds/auto.py`, started by the worker (`builds/worker_hook.py`, `PARALLEL` = 2
threads per worker process).

- **Marking.** Every writer of compilable sources sets `projects.sources_changed_at = now()` and,
  unless a build is already pending, `projects.autobuild_since = now()` (`auto.SOURCES_CHANGED`,
  migration 012): the Yjs append (`ydocs/store.py`, so live edits, git push merges and token
  agents alike), `projects.registry.touch` (file create, upload, move, delete, template files) and
  a project update of main file or engine (or switching `auto_compile` on).
- **Debounce.** A pending project is due when its sources have been quiet for `DEBOUNCE` (3 s), or
  when its oldest unbuilt change is `MAX_DELAY` (30 s) old, so continuous typing still yields a
  build every 30 s. The worker threads look every second.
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
- **The choice is per browser** (`lib/writing/prefs.ts` `ProjectPrefs.target`, null = the main
  file) and appears in the Compile split button's menu (*Compile target*). `compileTarget()` falls
  back to the main file when the chosen file no longer exists. `builds.ts` lists, compiles and
  follows events of the target in effect only, so the PDF pane, SyncTeX, the Problems panel, the
  PDF download and the word count all follow it.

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
  suggestion, unsupported statement; `anchors`, resolved against the same live text the snapshot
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

**API.** `GET /api/projects/{id}/builds/{n}/positions` (gate and rules of the build's PDF and
SyncTeX: members, view links, `projects:read` tokens; the parity table lists it with the SyncTeX
tools, and `find_pdf_for_source` adds `exact` {start, end} of the line) answers
`{status: ready|pending|unavailable, reason?, items: {<anchor id>: {start, end}}, sentences: [{path,
line, col, side, edge, pos}]}` with `pos = {page, x, y, h}` in PDF points from the page's top-left:
`y` the baseline, `h` the baselineskip there. A final answer of a numbered build is cacheable. Builds
carry `positions` (the status) and `positions_url`; a `positions` project event announces every final
state.

## The service (`compiler/`)

Internal HTTP API, no auth (only the backend reaches it): `GET /health` (200 with sandbox mode
and engines, plus a `warning` in mode `none`; 503 when the sandbox is unavailable),
`GET /projects/<id>/manifest`, `POST /projects/<id>/compile|wordcount` (body: tar with
`.sqa-request.json` + changed files), `DELETE /projects/<id>`. A compile is refused with 503
`sandbox_unavailable` when bwrap is required but cannot run, and with 422 `engine_disabled` for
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

**The run.**

```
latexmk -norc -pdf|-xelatex|-lualatex -f -synctex=1 -interaction=nonstopmode -file-line-error
        -no-shell-escape -outdir=sqa-out -jobname=output ./<main>
```

`-norc` because a project `latexmkrc` would be Perl code. User input reaches exactly one argv
position, the main file, validated by `safe_main` and always passed as `./<main>` so it can never
read as an option (latexmk has no `--` and turns `--x` into `-x`). The engine is a whitelisted
flag; jobname and outdir are constants, so bibtex/biber/makeindex see no user input. The service
repeats the path checks of the backend: no `..`, dot or control characters, no `-` at the start
of a segment, nothing under `sqa-out/` or named `.sqa*`. When latexmk skips a rerun (sources
unchanged since a run with the same errors) and there is no log, one forced pass (`-g`) runs.
An old PDF is handed out only if the engine did not run at all; if it ran and wrote no PDF the
build has none.

**Sandbox** (`sandbox.py`). `COMPILER_SANDBOX` is `bwrap` (default) or `none`, and the sandbox
**fails closed**: there is no silent fallback to running TeX without namespaces. A third mode for
Kubernetes clusters whose nodes cannot be changed, one pod per run, is decided in
[ADR 1](./decisions/0001-one-pod-per-compile) and being built.

| Mode | What |
|---|---|
| `bwrap` | new user/pid/net/ipc/uts namespaces, fresh `/proc`, read-only `/usr` and `/etc`, only the project directory and a private home writable, no network |
| `bwrap-proc` | the same with the container's `/proc` bind-mounted read-only (when `/proc` is masked) |
| `unavailable` | `COMPILER_SANDBOX=bwrap` (or any unknown value) but neither mode works: `GET /health` answers 503, the container never becomes ready, every compile and word count is refused with an explanation of what the host needs |
| `none` | only when `COMPILER_SANDBOX=none` is set explicitly: no namespaces, logged as a warning at start and carried in `/health`. **Single-tenant development only**: a document can read the container's files and other projects' warm directories; never for an instance with share links or external tokens |

`lualatex` is off in mode `none` (LuaTeX's `io.open` reads absolute paths despite
`openin_any=p`): `/health` leaves it out of the engines and a compile answers 422.
`COMPILER_ALLOW_LUALATEX_UNSANDBOXED=1` (Helm `compiler.allowLualatexUnsandboxed`) turns it back
on for a single-user setup. The development compose file defaults to `none` (most dev hosts
cannot run bwrap without the AppArmor profile); production compose and Helm default to `bwrap`.

Always: `prlimit` (address space, CPU seconds, file size, process count), a wall-clock timeout
that kills the process group, kpathsea `openin_any=p` / `openout_any=p` (no reading or writing
outside the project), `shell_escape=f`. texcount runs from a patched copy
(`/usr/local/share/sqa-compiler/texcount.pl`, built in `infra/Dockerfile.compiler`): upstream
reads files with Perl's two-argument `open`, so an `\input{… |}` in a document ran a command; the
copy uses the read-only three-argument form, and the image build fails if the upstream line
changes so the patch cannot silently stop applying.

bwrap needs unprivileged user namespaces: the compose file runs the container with
`seccomp=unconfined`, the AppArmor profile `infra/apparmor/sqa-compiler` (allows exactly `userns`;
needed on Ubuntu ≥ 23.10, where `kernel.apparmor_restrict_unprivileged_userns=1`; load it on every
host or node and set `COMPILER_APPARMOR_PROFILE=sqa-compiler` or Helm `compiler.appArmorProfile`)
and `systempaths=unconfined`, drops all capabilities and sets `no-new-privileges`. Helm defaults to
`seccompProfile: Unconfined` and the `sqa-compiler` AppArmor profile; leaving `RuntimeDefault`
seccomp makes the compiler unready. **The seccomp trade-off:** a wider syscall surface for this
one non-root, capability-less, egress-less container in exchange for per-build namespaces.
Unconfined seccomp is not admissible under the "baseline" Pod Security Standard (label the
namespace `privileged` or use a Localhost seccomp profile that allows `unshare`/`clone`, `mount`
and `pivot_root`). The `compile` network is `internal` (no route outside); only the backend and
worker share it.

The image is TeX Live 2026 full pinned by digest, without Ghostscript and the other AGPL parts of
the base image, so EPS/PostScript graphics are not converted ([Licensing](./licensing#compiler-image)).
A luaotfload/font cache built at image build
time seeds each project's `TEXMFVAR`, so the first `lualatex` run does not spend ~10 s on it.

## SyncTeX

SyncTeX records absolute paths (`/work/sec/intro.tex` inside the sandbox). The service rewrites
every `Input:` line of `output.synctex.gz` to the project-relative path before returning it, so
the browser can map PDF positions to project files directly.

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
the mark spans first to last run, rendered citations included. The DOM rects of that range are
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

- **No AGPL anywhere** (the project-wide rule and its guards: [Licensing](./licensing)).
  No Overleaf code, no `codemirror-lang-latex` (≥ 0.5) or any
  Overleaf-derived grammar. The editor is Monaco (MIT); the LaTeX and BibTeX Monarch grammars
  (`frontend/src/components/editor/latex/grammar.ts`) were written for this project; parsing uses
  `@unified-latex/*` (MIT), math KaTeX (MIT).
- **Spell check on the server.** Monaco cannot use the browser's spell checker, so
  `POST /api/projects/{id}/spellcheck` checks the prose words the editor sends with spylls
  (MPL-2.0, pure-Python Hunspell) and the Hunspell dictionaries `en_US` and `de_DE_frami`
  (GPL/LGPL data, server-side only; the image installs `hunspell-en-us` and
  `hunspell-de-de-frami`, `SPELL_DICT_DIRS` points elsewhere, `scripts/spell-dicts.sh` fetches
  them into `DATA_DIR/hunspell` for development). At most 2000 words per request; verdicts are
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
