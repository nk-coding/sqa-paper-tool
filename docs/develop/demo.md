# Demo data

`scripts/seed-demo.py` fills a running instance with a demo project that touches nearly every
feature, so you can click through the app without preparing data by hand. It talks to the REST API
only (as `admin` with a session, as the demo users, and with temporary agent tokens); the only
database write is optional (backdating one share link, see below).

```bash
scripts/dev.sh                                  # or any running instance
python3 scripts/seed-demo.py                    # http://localhost:5173, admin / admin
cd backend && uv run python ../scripts/seed-demo.py \
  --db-url postgresql://papers:papers@localhost:5432/papers   # also the expired share link
```

| Option | Default | |
|---|---|---|
| `--base` | `http://localhost:5173` | app address (Vite proxy or the API itself) |
| `--origin` | `$PUBLIC_BASE_URL`, else `--base` | sent as `Origin` with cookie requests (the API refuses cookie writes from another origin) |
| `--admin-user`, `--admin-password` | `admin`, `admin` | an administrator (creates the demo users) |
| `--user-password` | `demo-pass-1` | password of `alice`, `bob`, `carol` |
| `--cache-dir` | `~/.cache/sqa-seed-demo` | downloaded arXiv PDFs |
| `--db-url` | – | lets the seed backdate one share link (no API sets a past expiry) |
| `--only` | all | comma-separated sections, e.g. `claims,share`, or `claims_rich` / `groups` / `sources` on an existing demo |
| `--reset` | – | deletes the three demo projects first, then seeds from scratch |

The script is **idempotent**: each section looks for what it would create and skips it, so a re-run
completes a partial seed. Ingest takes a few minutes (GROBID + Docling run one paper at a time); the
script waits for it. It downloads five open-access arXiv PDFs (inbound only); nothing but identifiers
and titles leaves the house, as always. With `LLM_PROVIDER=mock`, chat answers and checker verdicts
are placeholders: they show the UI, not real model output.

At the end it prints the project URL, the share-link URLs and the secret of the agent token
**once**; neither is stored anywhere else.

## What it creates

**Users** (local accounts, password `demo-pass-1`):

| User | Name | Role in the demo project |
|---|---|---|
| `admin` | admin | owner |
| `alice` | Alice Andersen | editor (owner of the second project) |
| `bob` | Bob Brandt | commenter |
| `carol` | Carol Chen | viewer |

**Project "Demo: Related work on LLM-based test generation"** (`/p/<id>`), engine pdflatex,
spell check English with a project dictionary, auto-compile on.

- **Literature**: six papers added in every way the app offers, each with a note.
  - TestPilot (arXiv 2302.06527) and LIBRO (2209.11515): PDF uploaded, matched by its arXiv id.
  - TestGen-LLM (2402.09171) and ChatTester (2305.04207): registered by arXiv id (*missing PDF*),
    then the PDF uploaded onto the row.
  - Pynguin (2202.05218): imported from BibTeX (its key `lukasczyk2022pynguin` comes from the entry),
    then the PDF.
  - EvoSuite (DOI 10.1145/2025113.2025179): registered only, stays *missing PDF*.
  - "Flakiness of LLM-Generated Unit Tests" — a fictional internal report: compiled from the
    project's second root document `drafts/internal-report.tex`, uploaded without identifier, so it
    is **confidential**; its BibTeX entry is hand-edited (key `sqa2026flaky`).
- **Manuscript**: `main.tex` with `\input` sections (introduction, related work, approach,
  evaluation, acronyms with the `acronym` package), `refs.bib` next to the managed `sqa-refs.bib`,
  a PNG figure (`figures/coverage.png`, drawn by the script), a TikZ figure, a booktabs table,
  equations with project macros (`\cov`, `\argmax`), a deliberate typo for the spell checker and an
  unresolved `\cite{fraser2013whole}` for the quick fix. Compiled, so PDF and SyncTeX exist.
- **Diagram** (section `diagrams`): a HyLiMo class diagram of the approach, `figures/approach.hyl`,
  whose header names `figures/approach-diagram.pdf`; the approach section includes that PDF. The
  seed renders it with the app's own renderer (`frontend/scripts/hylimo-pdf.ts`, needs Node ≥ 22.18
  and the frontend's `node_modules`); without them it skips the figure and says so, and a member's
  browser renders the PDF once the project is open ([HyLiMo diagrams](./hylimo)).
- **History**: commits by admin (outline), alice's token (related work), admin (approach and
  evaluation), a `git push` over HTTP with the agent token (`notes/pilot-run.md`), later review
  edits; named versions *Outline* and *First full draft*.
- **Comments**: three threads with replies by bob, alice and admin (one resolved) and one opened
  by an agent token.
- **Suggestions**: one accepted (alice → admin), one rejected (bob → alice), two pending (bob, and
  one proposed by the agent token).
- **Claims**: eight, linking sentences of the related work and the evaluation to sentences and a
  figure of the papers (one to the confidential report). Reviews: verified (several reviewers),
  rejected with a note, unverified, and one *changed since review* (the sentence was edited after
  it was verified). The agent token linked one with `link_evidence` and cited Pynguin with
  `cite_item`; it also wrote a sentence about prior work it has no evidence for and marked it as
  **needing evidence** (with a note), and bob marked an introduction sentence the same way from the
  selection menu, so the Claims queue lists them under *Unsupported*. Cites without a
  claim appear under the filter *Citations without claim*. The checker runs on the mock model, so its verdicts are
  word-overlap placeholders.
- **More claims** (section `claims_rich`, after `claims`): 17 more, so the Claims queue holds 25
  claims in introduction, related work, approach and evaluation. A claim whose quote stops before its
  sentence's `~\cite` is a citation claim of that cite; a demo seeded before that rule gets its keys
  here (`cite_keys_of_sentences`).
  - *Evidence*: most have two or three items across sentences, figures (TestPilot's refiner
    example, TestGen-LLM's Sankey diagram, LIBRO's overview), tables (ChatTester's correctness
    table, LIBRO's Table IV) and an equation (LIBRO's Equation 1); in some one item supports the
    sentence and another does not (a reviewer says which). Two link the confidential report, one
    together with an open paper, so tokens see those claims' evidence as addresses only and get no
    checker rationale; guests do not see them.
  - *Made by*: admin, alice and bob over the claim routes; the agent tokens of admin and alice
    with `link_evidence`, and with `cite_item` (one quoting the item: `\enquote{…}~\cite{…}`).
    The new related-work sentences were written by an agent token, two approach sentences by
    alice as a person.
  - *Reviews*: verified by admin, alice and bob (some with a note), rejected with notes (an
    irrelevant figure among the evidence; a wrong number, 215 instead of 251), unverified; two
    more *changed since review* (alice reworded one, the agent added evidence to the other) and
    one **orphaned** (alice deleted its verified sentence: listed last, without location).
  - *Secondary citations* (ADR 12): two unverified claims link evidence that itself cites the work
    the claim means: TestGen-LLM's sentence on TestPilot's coverage ("Schafer et al. [43] …", TestPilot
    is a ready project paper) and Pynguin's "Randoop [15] and EvoSuite [5]" for *Whole-suite generation
    remains…* (EvoSuite is in the project without a PDF). Their markers are pills with the reference
    card, and the check says "This evidence cites …". The older claims on TestGen-LLM's Sankey sentence
    ("[39]") and its flakiness sentence ("[28]") cite works outside the project: the card offers *Add
    to Literature*.
  - *Needs evidence*: the agent token marked three uncited sentences about prior work
    (introduction, approach, evaluation) with notes; alice removed the mark in the approach.
  - Not covered: claims made by the project chat (the mock model never proposes edits) and by
    share-link guests (the seed keeps no share-link secret).
- **Validation groups** (section `groups`, after `claims_rich`): five groups in order, every claim
  but four in one, each with a description. *RQ1 Coverage numbers* (admin) and *Bug reproduction*
  (alice) are made by people, *RQ2 Correctness and readability* (admin's token) and *Related work:
  tool facts* (alice's token) by agents with `create_validation_group` / `assign_claims_to_group`.
  - *Related work: tool facts* is **signed off** by alice with a note, after bob verified its two
    Pynguin claims over the review route.
  - *Threats to validity* (the two claims on the confidential report) was signed off by alice, then
    alice's agent reworded *In our preliminary study, a noticeable share…* to *…a considerable
    share…*: the sign-off shows **changed since sign-off** and the claim *changed since review*.
  - *RQ2 Correctness and readability*: alice's sign-off attempt is refused (409, five claims are not
    verified); nothing is stored. *RQ1* and *Bug reproduction* are in mixed progress.
  - Left **ungrouped**: *The share of flaky tests ranged…*, the orphaned *The repair edge…* and the two
    secondary-citation claims.
- **Sources** (section `sources`, after `groups`; ADR 2, [Claim verification → Sources](./claim-verification#sources)):
  ten sources of every kind and 14 claims on a new paragraph *Pilot artefacts* that alice typed after
  the coverage figure of `sections/evaluation.tex`.
  - *Code* in the tree, written by admin's agent: `code/coverage_eval.py`, cited by its agent as
    `file:code/coverage_eval.py#L…` (the source is made on first use), and `code/run_pilot.sh`, added
    with `add_source` and cited by alice (two line ranges).
  - *Data* in the tree, written by alice's agent: `data/coverage.csv` (projects × tools, line and branch
    coverage; the generated tests' column matches the pilot table and the chart), added by alice with
    the **row key** `project` + `tool`, cited as a row range (`row:3-4`), a cell (`cell:7:line_coverage`)
    and a row (`row:6`) whose claim says 58.1 % where the row says 55.1: the mock judge finds the words
    and says *supported*, the **number check** caps it at *partly* (*Not in the cited data: 58.1%
    (closest cited value: 55.1)*; Verify: *Not found in the evidence: 58.1%*). `data/results.json` cited by JSON pointers (`key:/rq1/…`, `key:/rq3`);
    `logs/flaky-run.log` by a line range through `file:`.
  - *Image*: the existing `figures/coverage.png` as an image source, cited with `rect:360,60,440,252`
    (the flask bar); judged by people (no vision model).
  - *Note*: alice's lab note *Pilot run decisions*, cited by paragraph (`p:3`); people only.
  - *HTML*: *RQ1 results explorer*, published by admin's agent with `publish_artefact`: a sortable
    table and a canvas chart drawn by inline JS, ids on the rows; a claim cites `el:row-flask`.
  - *Web*: alice's link `https://www.evosuite.org/` (only the URL leaves the house); a claim cites the
    paragraph of its main text that the sentence paraphrases. Without internet the fetch fails, the
    panel shows that, the sentence and its claim are left out, and the seed says so (*Refetch*, then
    re-run `--only sources`).
  - *Confidential*: admin uploaded `partner-ci.log` (an invented partner's nightly CI export) and
    marked it confidential; agents get capped excerpts only, guests see it listed but not its content.
  - *Drift* after the reviews: `results.json` v2 changes `/rq1` (its verified claim turns **changed**,
    Verify shows the diff and the number check now misses 66.3) but not `/rq3` (its claim stays
    verified); `coverage_eval.py` v2 gains a header, so the cited lines **move** (`L17-L20` →
    `L20-L23`) and the claim stays verified; `run_pilot.sh` v2 drops the warm-up loop, so that
    citation is **lost** (claim *changed*, the evidence pinned to v1); `partner-ci.log` v2 (an upload
    with its key) appends nights after the cited summary line, so its claim stays put.
  - *Groups*: the coverage numbers (rows, cell, pointer, image, HTML) join *RQ1 Coverage numbers*; the
    others go into the new group *Artefacts*, made by alice's agent. Reviews: verified by admin, alice
    and bob; four left unverified (the 58.1 % row, the log, the HTML element and the web page).
- **Share links**: view, comment and edit links with labels and expiry, one revoked and one expired
  (the latter only with `--db-url`).
- **Agent tokens**: *Claude Code (demo)* with every scope (secret printed once) and alice's
  read-only *Literature reader*; their call logs are filled. The seed's own temporary tokens are
  revoked at the end and stay listed as revoked.
- **Chat and reports**: two chats against the mock model and one report shared with the project
  (all marked *mock*).

**Project "Demo: Flaky-test reading list"**: literature only, owned by alice (admin editor, bob
viewer); TestGen-LLM added by arXiv id gets the reading list's **own row** (ADR 3 §2: nothing of the demo
project's copy, its PDF shows as missing until uploaded here; the same bytes would reuse the analysis),
one paper registered by DOI (missing PDF) and one by title.

**Project "Demo: Seminar notes 2025 (archived)"**: an archived article project (tick *Archived* in
the project list).

## Feature tour

Sign in as `admin` / `admin`, open the demo project, and check:

- [ ] **Literature**: states (ready, missing PDF), notes, lock icon on the confidential report,
      filter by text and state; open a paper → reader with outline, figures, tables, equations,
      references; copy an item address; *BibTeX* of the internal report (hand-edited entry).
- [ ] Literature overview: *Search in papers*. Editor **Problems** panel: unresolved `fraser2013whole` among the warnings → quick fix.
- [ ] **Files**: tree with `sections/`, `figures/`, `drafts/`, `notes/` (and `code/`, `data/`, `logs/`
      from `sources`); outline; open `figures/coverage.png`; `sqa-refs.bib` is read-only.
- [ ] **Editor**: spell check marks *neccessary* (Ctrl+. offers fixes), hover a `\cite` key, KaTeX
      preview on the equation, autocompletion of cite keys.
- [ ] **Review panel** (rail, below Search; badge with a count): comment threads with replies, the
      resolved one behind the eye button, pending suggestions as tracked changes (accept/reject),
      claims with their states; *Document* / *This file*; gutter marks for verified / rejected /
      changed claims.
- [ ] **Compile**: PDF with figures and bibliography, Problems panel (undefined citation warning),
      raw log, word count; *Compile target* lists `drafts/internal-report.tex`; SyncTeX both ways.
- [ ] **Claims**: filters *To verify*, *Changed*, *Rejected*, *Verified*, *Unsupported*,
      *Citations without claim* (one click → claim + suggestions); checker-status and file filters;
      keys V / R / S / E / A / D; *Source | PDF* switch; a selected paper's *Overview* leads back to the
      Literature overview.
  - [ ] *All* lists 23 claims and 4 passages marked as needing evidence (note and who marked it
        under the sentence) in reading order; the progress reads
        *10 of 23 verified* (*11 of 23* once the `groups` section ran).
  - [ ] Claims with three evidence items: *Generators based on \acp{LLM} promise…* (two papers,
        sentence + figure), *LIBRO injects each generated test…* (equation, sentence, figure),
        *ChatTester feeds compiler error messages…* (figure, table, sentence; linked by an agent).
  - [ ] *Rejected* (4): notes by alice and bob, e.g. *Across Defects4J, LIBRO reproduced 215…*
        (wrong number) and *In their study, only 42.1%…* (one of three items does not support it).
  - [ ] *Changed* (3, 4 with `groups`): *Its passing tests achieve…* (reworded after review) and *When a generated
        test fails…* (evidence added after review to a `cite_item` claim).
  - [ ] *Verified*: reviewers admin, alice, bob; *Most flaky tests in the pilot…* cites the
        confidential report.
  - [ ] Last in *All*: the orphaned claim *The repair edge in Figure…* (no location, *not found
        in the text any more*; it keeps its *Verified* state); Literature → *Claims* lists it under
        *Orphaned* with *Re-attach*.
  - [ ] *Its authors sum the tool up in one sentence:* holds a quotation inserted by `cite_item`.
  - [ ] Agent view: `list_project_claims` with the token shows the claims on the confidential
        report with item text charged to the token's excerpt budget.
- [ ] **Validation groups** (Claims, the group bar above the queue):
  - [ ] *Group by group* (list-tree button): header rows *RQ1 Coverage numbers* 3/6, *RQ2 Correctness
        and readability* 2/7, *Related work: tool facts* 3/3 *Signed off*, *Bug reproduction* 1/3,
        *Threats to validity* 1/2 *Changed since sign-off*, then *Ungrouped* (two claims and the
        needs-evidence marks); click a header to fold it.
  - [ ] Hover a header → *Sign off*: *RQ2* lists the five blocking claims and cannot be signed;
        *tool facts* shows alice's note, *Revoke sign-off* and the history; *Threats to validity*
        names the reworded claim that blocks a new sign-off. As `bob` (commenter) the dialog only
        reads.
  - [ ] The group switch (*All groups* / a group / *Ungrouped*): filters, counts and progress follow
        it. *Groups…* (gear) lists the five with their descriptions.
  - [ ] Export (download icon) as Markdown, LaTeX, HTML or zip: the confidential evidence of
        *Threats to validity* is listed with *excerpt withheld (confidential)*, the zip's `evidence/`
        holds the excerpts of open papers only.
  - [ ] Editor, Review panel: the group filter under the panel's header (each group's progress,
        *Signed off*, *Changed since sign-off*); pick *Related work: tool facts* to see only its
        claims (the counts follow); each open claim shows its group pill and *Move to group*.
- [ ] **Sources** (paperclip in the rail; section `sources`):
  - [ ] The panel lists ten sources with kind icons, `v1`/`v2` pills, *changed* on `results.json`,
        *lost* on `run_pilot.sh`, *confidential* on `partner-ci.log`; the web link shows its page title
        (or a failed fetch offline).
  - [ ] `results.json`: pick *v1 → v2* (compare button) for the diff, the header chips name the two
        cited pointers, the changed one marked. `run_pilot.sh` at `v1` shows the lost warm-up lines;
        `coverage_eval.py` v2 the header that moved the cited lines.
  - [ ] `coverage.csv` (row key `project` + `tool`), `flaky-run.log`, the note *Pilot run decisions*
        (editable, saves a new version), *RQ1 results explorer* and `coverage.png`: CSV, JSON, HTML and
        images still open in the read-only text viewer (their own viewers, the sandboxed HTML frame and
        the image viewer are phase 3), so the HTML shows its static text and the image nothing.
  - [ ] **Claims**, *All*, paragraph *Pilot artefacts* (`sections/evaluation.tex`): the evidence
        pane shows each source span in its viewer. *Across the four subjects…* (*Changed since
        review*): *A newer version changed the cited span*, the diff v1 → v2 with *Now* beside it.
        *Before measuring…*: the lost span at v1 and the hint to re-attach it. *On httpie, Pynguin
        reached 58.1 %…*: the number check's rationale. *In Figure~\ref{fig:coverage}…* and *We excluded…*: *cannot
        judge*, images and notes are verified by people. *In the nightly CI…* cites the confidential log.
  - [ ] The progress reads *18 of 37 verified*; *Group by group* shows *RQ1 Coverage numbers* 6/12
        and *Artefacts* 5/8.
  - [ ] Agent side: `list_sources`, `read_source` on `partner-ci-log` (capped excerpt, no raw bytes)
        and on `coverage-csv` with `row:3-4`.
- [ ] **Git & history**: commits by different authors with diffs, versions *Outline* and *First
      full draft*, restore a file; clone URL.
- [ ] **Share & members**: four members with roles; share links of each role, revoked and expired
      ones; open the view or comment link in a private window (guest name prompt, reduced rail; the
      confidential report listed, no paper's reader).
- [ ] **Chat**: the two mock chats, the *Reports* tab with the shared report and its exports.
- [ ] **Project settings**: engine, main file, auto-compile, spell language, agent tokens with
      their call logs, *Connect an agent*.
- [ ] Sign in as `bob` (commenter: comment and verify, no editing) and `carol` (viewer: read-only;
      her project list shows alice's pending invitation to the reading-list project with *Accept* and
      *Decline*, which alice sees under *Share & members* with *Withdraw*).
- [ ] Project list: the reading-list project owned by alice, the archived project under *Archived*.
- [ ] Agent side: `export SQA_PAPERS_TOKEN=<printed secret>`, then
      `curl -H "Authorization: Bearer $SQA_PAPERS_TOKEN" http://localhost:5173/api/v1/agent/tools`
      or connect Claude Code ([Connect your agent](../agents/connect)).

## Extending it

Each feature is one function `seed_<name>(ctx)` registered in `SECTIONS`, in the order it needs
(papers before claims, manuscript before review, groups before sources). Features that are still being
built, such as track changes, get their own section once their API exists; the source viewers of phase 3
need no seed change, the `sources` section already holds every kind.
