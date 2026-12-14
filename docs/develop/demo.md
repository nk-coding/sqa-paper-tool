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
| `--admin-user`, `--admin-password` | `admin`, `admin` | an administrator (creates the demo users) |
| `--user-password` | `demo-pass-1` | password of `alice`, `bob`, `carol` |
| `--cache-dir` | `~/.cache/sqa-seed-demo` | downloaded arXiv PDFs |
| `--db-url` | – | lets the seed backdate one share link (no API sets a past expiry) |
| `--only` | all | comma-separated sections, e.g. `claims,share` |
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
  `cite_item`; it also wrote a sentence about prior work without evidence, so the Verify queue
  lists **unsupported statements** (bob dismissed one that needs no evidence). Cites without a
  claim appear as *unlinked citations*. The checker runs on the mock model, so its verdicts are
  word-overlap placeholders.
- **Share links**: view, comment and edit links with labels and expiry, one revoked and one expired
  (the latter only with `--db-url`).
- **Agent tokens**: *Claude Code (demo)* with every scope (secret printed once) and alice's
  read-only *Literature reader*; their call logs are filled. The seed's own temporary tokens are
  revoked at the end and stay listed as revoked.
- **Chat and reports**: two chats against the mock model and one report shared with the project
  (all marked *mock*).

**Project "Demo: Flaky-test reading list"**: literature only, owned by alice (admin editor, bob
viewer); TestGen-LLM added by arXiv id is **reused** from the demo project without a second upload,
one paper registered by DOI (missing PDF) and one by title.

**Project "Demo: Seminar notes 2025 (archived)"**: an archived article project (tick *Archived* in
the project list).

## Feature tour

Sign in as `admin` / `admin`, open the demo project, and check:

- [ ] **Literature**: states (ready, missing PDF), notes, lock icon on the confidential report,
      filter by text and state; open a paper → reader with outline, figures, tables, equations,
      references; copy an item address; *BibTeX* of the internal report (hand-edited entry).
- [ ] Literature overview: *Search in papers*, **Claims** tab (claims, unlinked citations),
      **References** tab (managed keys, `refs.bib` matches, unresolved `fraser2013whole` → quick fix).
- [ ] **Files**: tree with `sections/`, `figures/`, `drafts/`, `notes/`; outline; open
      `figures/coverage.png`; `sqa-refs.bib` is read-only.
- [ ] **Editor**: spell check marks *neccessary* (Ctrl+. offers fixes), hover a `\cite` key, KaTeX
      preview on the equation, autocompletion of cite keys.
- [ ] **Review margin** (toolbar button): comment threads with replies, the resolved one behind the
      eye button, pending suggestions as tracked changes (accept/reject), claim cards with their
      states; gutter marks for verified / rejected / changed claims.
- [ ] **Compile**: PDF with figures and bibliography, Problems panel (undefined citation warning),
      raw log, word count; *Compile target* lists `drafts/internal-report.tex`; SyncTeX both ways.
- [ ] **Verify claims**: filters *To verify*, *Changed*, *Rejected*, *Verified*, *Unsupported*;
      keys V / R / S / E / A / D; *LaTeX | PDF* switch.
- [ ] **Git & history**: commits by different authors with diffs, versions *Outline* and *First
      full draft*, restore a file; clone URL.
- [ ] **Share & members**: four members with roles; share links of each role, revoked and expired
      ones; open the view or comment link in a private window (guest name prompt, reduced rail, no
      confidential paper).
- [ ] **Chat**: the two mock chats, the *Reports* tab with the shared report and its exports.
- [ ] **Project settings**: engine, main file, auto-compile, spell language, agent tokens with
      their call logs, *Connect an agent*.
- [ ] Sign in as `bob` (commenter: comment and verify, no editing) and `carol` (viewer: read-only).
- [ ] Project list: the reading-list project owned by alice, the archived project under *Archived*.
- [ ] Agent side: `export SQA_PAPERS_TOKEN=<printed secret>`, then
      `curl -H "Authorization: Bearer $SQA_PAPERS_TOKEN" http://localhost:5173/api/v1/agent/tools`
      or connect Claude Code ([Connect your agent](../agents/connect)).

## Extending it

Each feature is one function `seed_<name>(ctx)` registered in `SECTIONS`, in the order it needs
(papers before claims, manuscript before review). Features that are still being built — hylimo
diagrams (`.hyl` files), track changes, validation sources and groups — get their own section once
their API exists.
