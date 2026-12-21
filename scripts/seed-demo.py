#!/usr/bin/env python3
"""Seed a demo project into a running SQA Paper Tool through its REST API (docs/develop/demo.md).

Stdlib only; run it with any Python >= 3.11, e.g.

    python3 scripts/seed-demo.py                       # http://localhost:5173, admin/admin
    python3 scripts/seed-demo.py --base http://127.0.0.1:8050 --reset
    cd backend && uv run python ../scripts/seed-demo.py --db-url postgresql://papers:papers@localhost:5432/papers

Idempotent: every section looks for what it would create and skips it when it is there, so a re-run
completes a partial seed. ``--reset`` deletes the demo projects first and seeds from scratch.
``--only papers,claims`` runs single sections (users and project are always ensured).

Network: arXiv PDFs are downloaded (inbound) into ``--cache-dir``; nothing but arXiv ids, DOIs and
titles leaves the house (the app itself looks up metadata). The LLM is expected to be the mock
(``LLM_PROVIDER=mock``): chat answers and checker verdicts are placeholders.

The agent token secret is printed once at the end and never written to a file.
"""

# ruff: noqa: E501  (LaTeX sources and claim sentences keep one sentence per line)

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zlib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

DEMO_TITLE = "Demo: Related work on LLM-based test generation"
SMALL_TITLE = "Demo: Flaky-test reading list"
ARCHIVED_TITLE = "Demo: Seminar notes 2025 (archived)"
DEMO_PASSWORD = "demo-pass-1"
SEED_TOKEN = "seed-demo (temporary)"
AGENT_TOKEN = "Claude Code (demo)"
ALL_SCOPES = ["read", "register", "verify", "projects:read", "projects:write", "git"]

# username, display name, role in the demo project
USERS = [
    ("alice", "Alice Andersen", "editor"),
    ("bob", "Bob Brandt", "commenter"),
    ("carol", "Carol Chen", "viewer"),
]

# slot -> how the paper enters the project. "upload": PDF uploaded directly (matched by its arXiv id);
# "register+upload": registered by id (missing PDF), then the PDF uploaded onto that row; "bibtex+upload":
# imported from BibTeX, then the PDF; "register": identifier only (stays "missing PDF").
PAPERS = [
    {"slot": "testpilot", "arxiv": "2302.06527", "how": "upload",
     "note": "TestPilot: LLM test generation for npm packages, no fine-tuning. Baseline for RQ1."},
    {"slot": "testgen", "arxiv": "2402.09171", "how": "register+upload",
     "note": "Industrial deployment at Meta (TestGen-LLM); filters candidates by build/pass/coverage."},
    {"slot": "chattester", "arxiv": "2305.04207", "how": "register+upload",
     "note": "ChatGPT unit tests: correctness problems, iterative repair (ChatTester)."},
    {"slot": "libro", "arxiv": "2209.11515", "how": "upload",
     "note": "Bug reproduction from reports, not coverage-driven. Related, but different goal."},
    {"slot": "pynguin", "arxiv": "2202.05218", "how": "bibtex+upload",
     "note": "Search-based baseline for Python (non-LLM)."},
    {"slot": "evosuite", "doi": "10.1145/2025113.2025179", "how": "register",
     "note": "Classic SBST baseline; PDF not open access, ask the library."},
]
PYNGUIN_BIB = """@inproceedings{lukasczyk2022pynguin,
  title     = {Pynguin: Automated Unit Test Generation for Python},
  author    = {Lukasczyk, Stephan and Fraser, Gordon},
  booktitle = {Proceedings of the ACM/IEEE 44th International Conference on Software Engineering: Companion},
  year      = {2022},
  eprint    = {2202.05218},
  archivePrefix = {arXiv}
}
"""

DEADLINE_INGEST = 40 * 60


class ApiError(Exception):
    def __init__(self, status: int, body: str, what: str):
        super().__init__(f"{what}: HTTP {status}: {body[:300]}")
        self.status, self.body = status, body
        try:
            self.code = json.loads(body).get("code")
        except (ValueError, AttributeError):
            self.code = None


def log(msg: str) -> None:
    print(msg, flush=True)


# ── HTTP ───────────────────────────────────────────────────────────────────────────────────────


# The origin of PUBLIC_BASE_URL, sent with cookie requests; set from --origin in main().
APP_ORIGIN = "http://localhost:5173"


@dataclass
class Client:
    """A session (cookie) or bearer-token client for the app's API."""

    base: str
    token: str | None = None
    name: str = "anonymous"
    jar: http.cookiejar.CookieJar = field(default_factory=http.cookiejar.CookieJar)

    def __post_init__(self):
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, method: str, path: str, body=None, *, data: bytes | None = None,
             ctype: str | None = None, timeout: float = 300, raw: bool = False):
        headers = {"Accept": "application/json"}
        if body is not None:
            data, ctype = json.dumps(body).encode(), "application/json"
        if ctype:
            headers["Content-Type"] = ctype
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        else:  # cookie writes need the app's Origin (docs/develop/auth.md, "Origin check")
            headers["Origin"] = APP_ORIGIN
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                payload = resp.read()
        except urllib.error.HTTPError as exc:
            raise ApiError(exc.code, exc.read().decode("utf-8", "replace"), f"{method} {path}") from None
        if raw:
            return payload
        return json.loads(payload) if payload.strip() else None

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.call("POST", path, body if body is not None else {}, **kw)

    def put(self, path, body=None, **kw):
        return self.call("PUT", path, body, **kw)

    def patch(self, path, body=None, **kw):
        return self.call("PATCH", path, body, **kw)

    def delete(self, path, **kw):
        return self.call("DELETE", path, **kw)

    def upload(self, path: str, fields: dict[str, str], filename: str, content: bytes,
               mime: str = "application/octet-stream"):
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in fields.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'
                         f"{v}\r\n".encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                     f"Content-Type: {mime}\r\n\r\n".encode() + content + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        ctype = f"multipart/form-data; boundary={boundary}"
        return self.call("POST", path, data=b"".join(parts), ctype=ctype)

    def tool(self, name: str, **args):
        """An agent tool through the REST mirror (needs a token)."""
        return self.post(f"/api/v1/agent/tools/{name}", args)


def join(owner: Client, project_id: str, user_id: str, member: Client, role: str) -> None:
    """Make ``member`` a member with ``role``: nobody is added directly (ADR 3 §11), so the owner
    invites and the member accepts; an existing member only gets the role."""
    base = f"/api/projects/{project_id}"
    try:
        owner.put(f"{base}/members/{user_id}", {"role": role})
    except ApiError as exc:
        if exc.code != "not_a_member":
            raise
        invitation = owner.post(f"{base}/invitations", {"user_id": user_id, "role": role})
        member.post(f"/api/invitations/{invitation['id']}/accept")


def login(base: str, username: str, password: str) -> Client:
    c = Client(base, name=username)
    c.post("/api/auth/login", {"username": username, "password": password})
    return c


# ── shared state of one run ────────────────────────────────────────────────────────────────────


@dataclass
class Ctx:
    args: argparse.Namespace
    admin: Client
    users: dict[str, Client] = field(default_factory=dict)
    user_ids: dict[str, str] = field(default_factory=dict)
    pid: str = ""
    slug: str = ""
    papers: dict[str, dict] = field(default_factory=dict)  # slot -> project paper row
    keys: dict[str, str] = field(default_factory=dict)  # slot -> cite key
    tokens: dict[str, tuple[Client, str]] = field(default_factory=dict)  # user -> (client, token id)
    report: list[str] = field(default_factory=list)  # what was skipped or failed
    secrets: list[str] = field(default_factory=list)

    def p(self, path: str = "") -> str:
        return f"/api/projects/{self.pid}{path}"

    def note(self, msg: str) -> None:
        log(f"  ! {msg}")
        self.report.append(msg)

    def agent(self, user: str = "admin") -> Client:
        """A temporary all-scope token of ``user`` in the demo project (revoked at the end)."""
        if user not in self.tokens:
            owner = self.admin if user == "admin" else self.users[user]
            made = owner.post(self.p("/tokens"),
                              {"name": SEED_TOKEN, "scopes": ALL_SCOPES, "expires_days": 1})
            client = Client(self.args.base, token=made["secret"], name=f"{user}-token")
            self.tokens[user] = (client, made["token"]["id"])
        return self.tokens[user][0]


# ── small helpers ──────────────────────────────────────────────────────────────────────────────


def find_project(c: Client, title: str) -> dict | None:
    return next((p for p in c.get("/api/projects?archived=true") if p["title"] == title), None)


def files_by_path(ctx: Ctx) -> dict[str, dict]:
    return {f["path"]: f for f in ctx.admin.get(ctx.p("/files"))}


def file_text(ctx: Ctx, path: str) -> str:
    f = files_by_path(ctx)[path]
    return ctx.admin.get(ctx.p(f"/files/{f['id']}/raw"), raw=True).decode("utf-8")


def span(ctx: Ctx, path: str, quote: str) -> dict:
    """``{file_id, start, end}`` of the unique ``quote`` in the live text of ``path``."""
    f = files_by_path(ctx)[path]
    text = ctx.admin.get(ctx.p(f"/files/{f['id']}/raw"), raw=True).decode("utf-8")
    at = text.find(quote)
    if at < 0 or text.find(quote, at + 1) >= 0:
        raise RuntimeError(f"quote not unique in {path}: {quote[:60]!r}")
    return {"file_id": f["id"], "start": at, "end": at + len(quote)}


def wait_for(what: str, check, timeout: float, every: float = 3.0):
    """Poll ``check()`` until it returns a truthy value."""
    end = time.time() + timeout
    while time.time() < end:
        got = check()
        if got:
            return got
        time.sleep(every)
    raise TimeoutError(f"timed out waiting for {what}")


def snapshot(ctx: Ctx, why: str) -> None:
    """Commit the live state to git now (instead of the two-minute debounce)."""
    try:
        ctx.admin.post(ctx.p("/git/snapshot"))
        log(f"  git snapshot: {why}")
    except ApiError as exc:
        ctx.note(f"git snapshot ({why}) failed: {exc}")


def substitute(ctx: Ctx, text: str) -> str:
    """``@@slot@@`` -> the paper's managed cite key."""
    for slot, key in ctx.keys.items():
        text = text.replace(f"@@{slot}@@", key)
    return text


# ── a tiny PNG writer (the bar chart figure) ───────────────────────────────────────────────────


def png(width: int, height: int, pixel) -> bytes:
    """An RGB PNG; ``pixel(x, y) -> (r, g, b)``."""
    rows = b"".join(b"\x00" + bytes(c for x in range(width) for c in pixel(x, y)) for y in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return struct.pack(">I", len(data)) + tag + data + crc

    head = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    body = chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + body


def coverage_chart() -> bytes:
    """Four bars (illustrative line coverage per tool) on a light grid."""
    w, h, base, values = 480, 280, 250, [0.62, 0.70, 0.48, 0.81]
    colours = [(59, 108, 246), (20, 184, 166), (148, 163, 184), (234, 88, 12)]

    def pixel(x, y):
        if y == base or (x == 40 and 20 <= y <= base):
            return (30, 41, 59)
        for i, v in enumerate(values):
            x0 = 70 + i * 100
            if x0 <= x < x0 + 60 and base - int(v * 220) <= y < base:
                return colours[i]
        if y < base and (base - y) % 44 == 0 and x > 40:
            return (226, 232, 240)
        return (255, 255, 255)

    return png(w, h, pixel)


# ── LaTeX sources ──────────────────────────────────────────────────────────────────────────────

MAIN_TEX = r"""\documentclass[11pt]{article}
\usepackage[T1]{fontenc}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{tikz}
\usetikzlibrary{arrows.meta,positioning}
\usepackage{acronym}
\usepackage{csquotes}
\usepackage[hidelinks]{hyperref}

\newcommand{\cov}[1]{\operatorname{cov}(#1)}
\DeclareMathOperator*{\argmax}{arg\,max}

\title{LLM-Based Unit Test Generation:\\A Related-Work Study}
\author{Alice Andersen \and Bob Brandt \and Carol Chen}
\date{SQA group -- internal draft (demo project)}

\begin{document}
\maketitle

\begin{abstract}
Large language models (LLMs) are increasingly used to write unit tests. We survey recent
LLM-based test generators, contrast them with search-based tools, and outline a study that
measures coverage, correctness and flakiness of generated tests on open-source projects.
\end{abstract}

\input{sections/introduction}
\input{sections/related-work}
\input{sections/approach}
\input{sections/evaluation}
\input{sections/acronyms}

\bibliographystyle{plain}
\bibliography{sqa-refs,refs}
\end{document}
"""

INTRO_OUTLINE = r"""\section{Introduction}
\label{sec:intro}

Writing unit tests is tedious, and many projects ship with low coverage.
TODO: motivate the study and state the research questions.
"""

INTRO_TEX = r"""\section{Introduction}
\label{sec:intro}

Writing unit tests is tedious, and many projects ship with low coverage.
Search-based tools such as EvoSuite~\cite{@@evosuite@@} and Pynguin~\cite{@@pynguin@@} generate tests
automatically, but their tests are often hard to read and their assertions are shallow.
Generators based on \acp{LLM} promise readable tests with meaningful assertions.
This study compares both families on the same projects and asks three questions:
\begin{description}
  \item[RQ1] How much coverage do \ac{LLM}-generated tests reach compared with \ac{SBST} tools?
  \item[RQ2] How many generated tests are correct, i.e.\ compile, pass and assert something useful?
  \item[RQ3] How flaky are the generated tests when they are executed repeatedly?
\end{description}
Section~\ref{sec:related} summarises the related work, Section~\ref{sec:approach} describes teh
pipeline, and Section~\ref{sec:evaluation} the planned evaluation.
"""

RELATED_OUTLINE = r"""\section{Related Work}
\label{sec:related}

TODO: TestPilot, TestGen-LLM, ChatTester, LIBRO, Pynguin.
"""

RELATED_TEX = r"""\section{Related Work}
\label{sec:related}

\paragraph{LLM-based test generation.}
Schaefer et al.\ evaluated TestPilot on 25 npm packages with a total of 1,684 API functions~\cite{@@testpilot@@}.
The generated tests reached a median statement coverage of 70.2\% without any additional training~\cite{@@testpilot@@}.
At Meta, 75\% of the test cases proposed by TestGen-LLM built correctly and 57\% passed reliably~\cite{@@testgen@@}.
TestGen-LLM only recommends a test after it builds, passes repeatedly and increases coverage~\cite{@@testgen@@}.
Yuan et al.\ report that tests written by ChatGPT frequently suffer from compilation errors and execution failures~\cite{@@chattester@@}.

\paragraph{Bug reproduction.}
LIBRO turns bug reports into failing tests and reproduced about one third of the studied bugs.

\paragraph{Search-based baselines.}
Pynguin brings search-based unit test generation to Python and implements several algorithms.
Whole-suite generation remains the strongest search-based baseline for Java~\cite{@@evosuite@@,fraser2013whole}.
"""

APPROACH_TEX = r"""\section{Approach}
\label{sec:approach}

Figure~\ref{fig:pipeline} shows the pipeline. For every focal method $m$ we prompt the model with the
method, its \ac{CUT} and existing tests, run the candidate tests $T_m$ and keep those that compile and pass.
Among the surviving candidates we pick the test that maximises the coverage gain:
\begin{equation}
  t^\ast = \argmax_{t \in T_m} \bigl(\cov{S \cup \{t\}} - \cov{S}\bigr),
  \label{eq:gain}
\end{equation}
where $S$ is the current suite. It is neccessary to rerun each kept test $k = 10$ times to detect flakiness.

\begin{figure}[t]
  \centering
  \begin{tikzpicture}[node distance=1.2cm, every node/.style={draw, rounded corners, align=center, font=\small}]
    \node (p) {Prompt\\builder};
    \node (l) [right=of p] {\acs{LLM}};
    \node (b) [right=of l] {Build \&\\run};
    \node (f) [right=of b] {Flakiness\\check};
    \draw[-{Stealth}] (p) -- (l);
    \draw[-{Stealth}] (l) -- (b);
    \draw[-{Stealth}] (b) -- (f);
    \draw[-{Stealth}] (b.south) -- ++(0,-0.6) -| node[draw=none, pos=0.25, below] {repair} (p.south);
  \end{tikzpicture}
  \caption{Generation pipeline: candidate tests are built, executed and rerun before they are kept.}
  \label{fig:pipeline}
\end{figure}
"""

# The approach as a HyLiMo class diagram (docs/develop/hylimo.md); its header line names the PDF that
# sections/approach.tex includes.
DIAGRAM_PATH = "figures/approach.hyl"
DIAGRAM_PDF = "figures/approach-diagram.pdf"
DIAGRAM_HYL = """// The generation pipeline of sections/approach.tex, one focal method m at a time.
// export: figures/approach-diagram.pdf
classDiagram {
    class("PromptBuilder") {
        public {
            build(m : Method, S : Suite) : Prompt
            repair(p : Prompt, r : Result) : Prompt
        }
    } layout {
        pos = apos(0, 0)
    }
    class("LlmClient") {
        public {
            generate(p : Prompt) : Test [*]
        }
    } layout {
        pos = apos(460, 0)
    }
    class("CandidateRunner") {
        public {
            compile(t : Test) : Boolean
            run(t : Test) : Result
        }
    } layout {
        pos = apos(460, 170)
    }
    class("CoverageSelector") {
        public {
            gain(t : Test) : Real
            select(T : Test [*]) : Test
        }
    } layout {
        pos = apos(460, 340)
    }
    class("FlakinessCheck") {
        public {
            k : Int
            isStable(t : Test) : Boolean
        }
    } layout {
        pos = apos(0, 340)
    }
    PromptBuilder --> LlmClient with {
        over = start(0).line(end(0.5))
        label("prompt", 0.5, 18)
    }
    LlmClient --> CandidateRunner with {
        over = start(0.25).line(end(0.75))
        label("candidates", 0.5, 48)
    }
    CandidateRunner --> CoverageSelector with {
        over = start(0.25).line(end(0.75))
        label("compiling, passing", 0.5, 72)
    }
    CoverageSelector --> FlakinessCheck with {
        over = start(0.5).line(end(0))
        label("best test", 0.5, -18)
    }
    CandidateRunner ..> PromptBuilder with {
        over = start(0.5).line(end(0.25))
        label("failure", 0.5, 14)
    }
}
"""
DIAGRAM_FIGURE = r"""
Figure~\ref{fig:approach-diagram} names the components behind the pipeline. It is drawn as a
HyLiMo diagram (\texttt{figures/approach.hyl}); the editor writes its PDF whenever the diagram changes.

\begin{figure}[t]
  \centering
  \includegraphics[width=\linewidth]{figures/approach-diagram.pdf}
  \caption{Components of the generation pipeline: failing candidates go back to the prompt builder for repair.}
  \label{fig:approach-diagram}
\end{figure}
"""

EVALUATION_TEX = r"""\section{Evaluation}
\label{sec:evaluation}

Table~\ref{tab:subjects} lists the planned subjects. Figure~\ref{fig:coverage} shows illustrative
line coverage from a pilot run (placeholder numbers).

\begin{table}[t]
  \centering
  \caption{Planned subject projects (pilot numbers are placeholders).}
  \label{tab:subjects}
  \begin{tabular}{llrr}
    \toprule
    Project & Language & Classes & Pilot coverage \\
    \midrule
    commons-lang & Java   & 112 & 62\% \\
    jsoup        & Java   &  86 & 70\% \\
    httpie       & Python &  41 & 48\% \\
    flask        & Python &  57 & 81\% \\
    \bottomrule
  \end{tabular}
\end{table}

\begin{figure}[t]
  \centering
  \includegraphics[width=0.7\linewidth]{figures/coverage.png}
  \caption{Illustrative line coverage per subject in the pilot run.}
  \label{fig:coverage}
\end{figure}

In our preliminary study, a noticeable share of the generated tests turned out to be flaky.
"""

ACRONYMS_TEX = r"""\section*{Acronyms}
\begin{acronym}[SBST]
  \acro{LLM}{large language model}
  \acro{SBST}{search-based software testing}
  \acro{CUT}{class under test}
\end{acronym}
"""

REFS_BIB = r"""% Hand-written entries next to the managed sqa-refs.bib (both are used by \bibliography).
@misc{sqa2025pilot,
  title  = {Pilot run notes: LLM test generation on four subjects},
  author = {{SQA group}},
  year   = {2025},
  note   = {Internal notes, demo entry not among the project's papers}
}
"""

REPORT_TEX = r"""\documentclass[11pt]{article}
\usepackage[T1]{fontenc}
\usepackage{booktabs}
\title{Flakiness of LLM-Generated Unit Tests: Preliminary Findings}
\author{SQA Group}
\date{Internal report, under review -- demo document with fictional numbers}
\begin{document}
\maketitle

\begin{abstract}
We executed unit tests generated by a large language model repeatedly to measure how many of them are
flaky. In a pilot on four open-source projects, 7.4 percent of the generated tests changed their outcome
at least once in ten runs. This document is demo data generated by a seed script; all numbers are fictional.
\end{abstract}

\section{Introduction}
Test generators based on large language models produce tests that look plausible.
Whether those tests are stable when they are executed repeatedly has received little attention.
We report a small pilot that reruns every generated test ten times.

\section{Method}
We generated tests for 296 classes of four projects and kept the tests that compiled and passed once.
Each kept test was executed ten times in a fresh process with a randomised test order.
A test counts as flaky when it passes in some runs and fails in others.

\section{Results}
Of 1,912 kept tests, 141 tests (7.4 percent) were flaky.
Most flaky tests depended on the system clock, on hash map iteration order or on shared temporary files.
Table~\ref{tab:flaky} breaks the numbers down per project.

\begin{table}[h]
  \centering
  \caption{Flaky generated tests per project (fictional pilot numbers).}
  \label{tab:flaky}
  \begin{tabular}{lrrr}
    \toprule
    Project & Kept tests & Flaky & Share \\
    \midrule
    commons-lang & 702 & 31 & 4.4\% \\
    jsoup        & 518 & 29 & 5.6\% \\
    httpie       & 301 & 44 & 14.6\% \\
    flask        & 391 & 37 & 9.5\% \\
    \bottomrule
  \end{tabular}
\end{table}

\section{Conclusion}
Repeated execution should be part of every pipeline that keeps generated tests.
\end{document}
"""

SECTION_FILES = {
    "sections/introduction.tex": INTRO_TEX,
    "sections/related-work.tex": RELATED_TEX,
    "sections/approach.tex": APPROACH_TEX,
    "sections/evaluation.tex": EVALUATION_TEX,
    "sections/acronyms.tex": ACRONYMS_TEX,
}


# ── sections ───────────────────────────────────────────────────────────────────────────────────


def seed_users(ctx: Ctx) -> None:
    """Local accounts alice/bob/carol (password ``--user-password``), each signed in."""
    log("users")
    existing = {u["username"]: u for u in ctx.admin.get("/api/users")}
    for username, display, _role in USERS:
        if username not in existing:
            existing[username] = ctx.admin.post("/api/users", {
                "username": username, "password": ctx.args.user_password, "display_name": display})
            log(f"  created {username}")
        ctx.user_ids[username] = existing[username]["id"]
        ctx.users[username] = login(ctx.args.base, username, ctx.args.user_password)
    ctx.user_ids["admin"] = ctx.admin.get("/api/auth/me")["id"]


def seed_project(ctx: Ctx) -> None:
    """The demo project (empty template: the seed writes every file), members and settings."""
    log("project")
    project = find_project(ctx.admin, DEMO_TITLE)
    if project is None:
        project = ctx.admin.post("/api/projects", {
            "title": DEMO_TITLE, "template": "empty",
            "description": "Demo seeded by scripts/seed-demo.py: papers, LaTeX manuscript, claims, review."})
        log(f"  created {project['id']}")
    ctx.pid, ctx.slug = project["id"], project["slug"]
    for username, _display, role in USERS:
        join(ctx.admin, ctx.pid, ctx.user_ids[username], ctx.users[username], role)
    ctx.admin.patch(ctx.p(), {"engine": "pdflatex", "settings": {"spell_lang": "en", "auto_compile": True}})
    words = ctx.admin.get(ctx.p()).get("settings", {}).get("spell_words") or []
    for word in ("TestPilot", "Pynguin", "ChatTester", "EvoSuite", "jsoup", "httpie"):
        if word not in words:
            ctx.admin.post(ctx.p("/spellcheck/words"), {"word": word})


# ── papers ─────────────────────────────────────────────────────────────────────────────────────


def ident(spec: dict) -> str:
    return f"arXiv:{spec['arxiv']}" if spec.get("arxiv") else spec["doi"]


def matches(row: dict, spec: dict) -> bool:
    if spec.get("arxiv"):
        return (row.get("arxiv_id") or "").split("v")[0] == spec["arxiv"]
    if spec.get("doi"):
        return (row.get("doi") or "").lower() == spec["doi"].lower()
    return row.get("title") == spec.get("title")


def refresh_papers(ctx: Ctx) -> list[dict]:
    rows = ctx.admin.get(ctx.p("/papers"))
    for spec in PAPERS + [{"slot": "internal", "title": REPORT_TITLE}]:
        row = next((r for r in rows if matches(r, spec)), None)
        if row:
            ctx.papers[spec["slot"]] = row
            if row.get("key"):
                ctx.keys[spec["slot"]] = row["key"]
    return rows


def arxiv_pdf(ctx: Ctx, arxiv_id: str) -> bytes:
    """The open-access PDF from arxiv.org, cached (inbound download only)."""
    cache = Path(ctx.args.cache_dir).expanduser()
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / f"{arxiv_id}.pdf"
    if not path.exists() or path.stat().st_size < 10_000:
        log(f"  downloading arXiv:{arxiv_id}")
        req = urllib.request.Request(f"https://arxiv.org/pdf/{arxiv_id}", headers={"User-Agent": "seed-demo"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            path.write_bytes(resp.read())
    return path.read_bytes()


def add_paper(ctx: Ctx, spec: dict) -> None:
    slot, how = spec["slot"], spec["how"]
    row = ctx.papers.get(slot)
    if row is None and how in ("register", "register+upload"):
        row = ctx.admin.post(ctx.p("/papers"), {"identifier": ident(spec)})
    elif row is None and how == "bibtex+upload":
        counts = ctx.admin.post(ctx.p("/papers/bibtex/import"), {"text": PYNGUIN_BIB})
        log(f"  bibtex import: {counts}")
        refresh_papers(ctx)
        row = ctx.papers.get(slot)
    elif row is None and how == "upload":
        row = ctx.admin.upload(ctx.p("/papers/upload"), {}, f"{spec['arxiv']}.pdf",
                               arxiv_pdf(ctx, spec["arxiv"]), "application/pdf")
    if row is None:
        ctx.note(f"paper {slot} could not be added")
        return
    if how in ("register+upload", "bibtex+upload") and not row.get("current_file_id"):
        row = ctx.admin.upload(ctx.p("/papers/upload"), {"paper_id": row["id"]}, f"{spec['arxiv']}.pdf",
                               arxiv_pdf(ctx, spec["arxiv"]), "application/pdf")
    ctx.papers[slot] = row
    if spec.get("note") and row.get("note") != spec["note"]:
        ctx.admin.patch(ctx.p(f"/papers/{row['id']}"), {"note": spec["note"]})
    log(f"  {slot}: {ident(spec)} ({how})")


def seed_papers(ctx: Ctx) -> None:
    """Six papers in four ways (upload, id + PDF, BibTeX + PDF, id only) plus the confidential report."""
    log("papers")
    refresh_papers(ctx)
    for spec in PAPERS:
        try:
            add_paper(ctx, spec)
        except (ApiError, OSError) as exc:
            ctx.note(f"paper {spec['slot']}: {exc}")
    seed_internal_report(ctx)
    wait_for_ingest(ctx)
    seed_bibtex(ctx)


INTERNAL_BIB = """@techreport{sqa2026flaky,
  title       = {Flakiness of {LLM}-Generated Unit Tests: Preliminary Findings},
  author      = {{SQA Group}},
  institution = {SQA Group},
  type        = {Internal report},
  year        = {2026},
  note        = {Under review; demo document with fictional numbers}
}
"""


def seed_bibtex(ctx: Ctx) -> None:
    """The confidential report gets a hand-edited BibTeX entry (and with it the key ``sqa2026flaky``)."""
    paper = ctx.papers.get("internal")
    if paper and ctx.keys.get("internal") != "sqa2026flaky":
        ctx.admin.put(ctx.p(f"/papers/{paper['id']}/bibtex"),
                      {"text": INTERNAL_BIB, "rename_citations": True})
        refresh_papers(ctx)
        log("  edited the BibTeX entry of the internal report")


REPORT_TITLE = "Flakiness of LLM-Generated Unit Tests: Preliminary Findings"


def seed_internal_report(ctx: Ctx) -> None:
    """A second root document in the manuscript (compile target), compiled and uploaded as a paper:
    it has no DOI or arXiv id, so it starts confidential."""
    if "internal" in ctx.papers:
        return
    files = files_by_path(ctx)
    if "drafts/internal-report.tex" not in files:
        ctx.admin.post(ctx.p("/files"), {"path": "drafts/internal-report.tex", "content": REPORT_TEX})
    build = ctx.admin.post(ctx.p("/compile"), {"main_path": "drafts/internal-report.tex"}, timeout=200)
    if build.get("status") != "success":
        ctx.note(f"internal report did not compile: {build.get('status')}")
        return
    pdf = ctx.admin.get(ctx.p(f"/builds/{build['number']}/output.pdf"), raw=True)
    row = ctx.admin.upload(ctx.p("/papers/upload"), {}, "internal-report.pdf", pdf, "application/pdf")
    if not row.get("confidential"):
        ctx.admin.patch(ctx.p(f"/papers/{row['id']}"), {"confidential": True})
    ctx.admin.patch(ctx.p(f"/papers/{row['id']}"), {
        "title": REPORT_TITLE,
        "note": "Our own report, under review: confidential (agents get excerpts only)."})
    ctx.papers["internal"] = row
    log("  internal report uploaded (confidential)")


def wait_for_ingest(ctx: Ctx) -> None:
    """Poll until every paper with a PDF is ready or failed."""
    log("  waiting for ingest (GROBID + Docling) ...")
    start = time.time()

    def done():
        rows = refresh_papers(ctx)
        busy = [r for r in rows if r.get("state") not in ("ready", "failed", "registered")]
        if busy and int(time.time() - start) % 60 < 5:
            log(f"  ... {len(busy)} processing ({int(time.time() - start)} s)")
        return not busy and rows

    rows = wait_for("ingest", done, DEADLINE_INGEST, every=5)
    for r in rows:
        log(f"  {r.get('state'):<10} {r.get('key') or '-':<28} {(r.get('title') or '')[:60]}")
        if r.get("state") == "failed":
            ctx.note(f"ingest failed: {r.get('title')}")


# ── manuscript and history ─────────────────────────────────────────────────────────────────────


def write_file(ctx: Ctx, client: Client, path: str, content: str) -> None:
    """Create (session) or replace (token, minimal diff) a text file."""
    if path in files_by_path(ctx):
        client.tool("write_project_file", path=path, content=content)
    else:
        client.post(ctx.p("/files"), {"path": path, "content": content})


def outline_stub(title: str, label: str) -> str:
    return f"\\section{{{title}}}\n\\label{{sec:{label}}}\n\nTODO.\n"


OUTLINE = {
    "main.tex": MAIN_TEX, "refs.bib": REFS_BIB, "sections/acronyms.tex": ACRONYMS_TEX,
    "sections/introduction.tex": INTRO_OUTLINE, "sections/related-work.tex": RELATED_OUTLINE,
    "sections/approach.tex": outline_stub("Approach", "approach"),
    "sections/evaluation.tex": outline_stub("Evaluation", "evaluation"),
}


def seed_manuscript(ctx: Ctx) -> None:
    """Stage 1 (admin, outline) -> version; stage 2 (alice's token: intro, related work); stage 3
    (admin's token: approach, evaluation, figure) -> version. Each stage is a commit, so Git & history
    shows diffs by different authors."""
    log("manuscript")
    have = files_by_path(ctx)
    versions = {v.get("label") for v in ctx.admin.get(ctx.p("/versions"))}
    if "main.tex" not in have:
        for path, content in OUTLINE.items():
            if path not in have:
                ctx.admin.post(ctx.p("/files"), {"path": path, "content": content})
        ctx.admin.patch(ctx.p(), {"main_path": "main.tex"})
        snapshot(ctx, "outline")
    if "Outline" not in versions:
        ctx.admin.post(ctx.p("/versions"), {"label": "Outline"})
    if "TODO" in file_text(ctx, "sections/related-work.tex"):
        alice = ctx.agent("alice")
        write_file(ctx, alice, "sections/introduction.tex", substitute(ctx, INTRO_TEX))
        write_file(ctx, alice, "sections/related-work.tex", substitute(ctx, RELATED_TEX))
        snapshot(ctx, "introduction and related work by alice")
    if "figures/coverage.png" not in files_by_path(ctx):
        ctx.admin.upload(ctx.p("/files/upload"), {"path": "figures/coverage.png"}, "coverage.png",
                         coverage_chart(), "image/png")
    if "TODO" in file_text(ctx, "sections/approach.tex"):
        write_file(ctx, ctx.agent("admin"), "sections/approach.tex", APPROACH_TEX)
        write_file(ctx, ctx.agent("admin"), "sections/evaluation.tex", EVALUATION_TEX)
        snapshot(ctx, "approach and evaluation")
    if "First full draft" not in versions:
        ctx.admin.post(ctx.p("/versions"), {"label": "First full draft"})


def seed_compile(ctx: Ctx) -> None:
    """Compile main.tex (PDF + SyncTeX) and report the diagnostics."""
    log("compile")
    build = ctx.admin.post(ctx.p("/compile"), {}, timeout=200)
    status = build.get("status")
    counts = build.get("counts") or {}
    log(f"  build #{build.get('number')}: {status}, {counts.get('errors', '?')} errors, "
        f"{counts.get('warnings', '?')} warnings")
    if status != "success":
        ctx.note(f"main.tex build #{build.get('number')} {status}; see the Problems panel")


def seed_git_push(ctx: Ctx) -> None:
    """Clone with the admin's token over HTTP, commit a file, push (three-way merge into the live text)."""
    log("git push")
    if "notes/pilot-run.md" in files_by_path(ctx):
        return
    if shutil.which("git") is None:
        ctx.note("git not installed: skipped the push over HTTP")
        return
    token = ctx.args._git_token or ctx.agent("admin").token
    url = urllib.parse.urlsplit(ctx.args.base)
    remote = f"{url.scheme}://admin:{token}@{url.netloc}/git/{ctx.slug}.git"
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        run = lambda *a: subprocess.run(["git", *a], cwd=tmp, env=env,  # noqa: E731
                                        check=True, capture_output=True, text=True)
        try:
            run("clone", "-q", remote, "repo")
            repo = Path(tmp) / "repo"
            (repo / "notes").mkdir(exist_ok=True)
            (repo / "notes" / "pilot-run.md").write_text(
                "# Pilot run\n\n- 4 subjects, 10 reruns per kept test\n"
                "- numbers in Table 1 are placeholders\n")
            git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], env=env, check=True,  # noqa: E731
                                            capture_output=True, text=True)
            git("add", "-A")
            git("-c", "user.name=Admin (git)", "-c", "user.email=admin@example.invalid",
                "commit", "-q", "-m", "Add pilot run notes (pushed over git)")
            git("push", "-q", "origin", "HEAD:main")
            log("  pushed notes/pilot-run.md")
        except subprocess.CalledProcessError as exc:
            ctx.note(f"git push failed: {(exc.stderr or '').replace(token, '***')[:300]}")


# ── review layer ───────────────────────────────────────────────────────────────────────────────


def seed_comments(ctx: Ctx) -> None:
    """Threads by bob, alice, admin and an agent token; replies; one resolved."""
    log("comments")
    existing = {t["comments"][0]["body"] for t in ctx.admin.get(ctx.p("/threads"))
                if t.get("comments")} | {t["comments"][0]["body"] for t in
                                         ctx.admin.get(ctx.p("/threads?resolved=true")) if t.get("comments")}
    threads = [
        ("bob", "sections/introduction.tex", "This study compares both families on the same projects",
         "Should we narrow the scope to Java and Python? Four subjects may be too few for RQ1.",
         [("alice", "Agreed for the pilot. Let's say so explicitly in the threats to validity."),
          ("admin", "Fine with me; I'll add a sentence once the subject list is final.")], False),
        ("alice", "sections/evaluation.tex", "Pilot coverage",
         "The pilot numbers are placeholders until the full run finishes.",
         [("admin", "Marked them as placeholders in the caption.")], True),
        ("admin", "sections/approach.tex", "we pick the test that maximises the coverage gain",
         "Do we break ties by test length? Shorter tests are easier to review.",
         [("bob", "Length, then number of assertions, I'd suggest.")], False),
    ]
    for user, path, quote, body, replies, resolve in threads:
        if body in existing:
            continue
        client = ctx.admin if user == "admin" else ctx.users[user]
        thread = client.post(ctx.p("/threads"), {**span(ctx, path, quote), "body": body})
        for who, text in replies:
            (ctx.admin if who == "admin" else ctx.users[who]).post(
                ctx.p(f"/threads/{thread['id']}/comments"), {"body": text})
        if resolve:
            ctx.admin.post(ctx.p(f"/threads/{thread['id']}/resolve"))
        log(f"  thread by {user} on {path}")
    agent_body = "Agent note: Section 2 cites EvoSuite, but its PDF is missing in Literature."
    if agent_body not in existing:
        ctx.agent("admin").tool("add_comment", path="sections/related-work.tex",
                                quote="Whole-suite generation remains the strongest", body=agent_body)
        log("  thread by the agent token")


def seed_suggestions(ctx: Ctx) -> None:
    """Accepted (alice -> admin), rejected (bob -> alice), pending (bob, and an agent)."""
    log("suggestions")
    seen = {s.get("rationale") for st in ("pending", "accepted", "rejected", "stale")
            for s in ctx.admin.get(ctx.p(f"/suggestions?status={st}"))}
    plan = [
        ("alice", "sections/introduction.tex", "describes teh\npipeline", "describes the\npipeline",
         "Typo.", "accept", "admin"),
        ("bob", "sections/introduction.tex", "Writing unit tests is tedious",
         "Writing unit tests by hand is tedious and error-prone", "Stronger opening.", "reject", "alice"),
        ("bob", "sections/evaluation.tex", "a noticeable share of the generated tests turned out to be flaky",
         "7.4\\% of the generated tests turned out to be flaky",
         "Give the number from our internal report instead of 'a noticeable share'.", None, None),
    ]
    for user, path, find, replace, why, decision, decider in plan:
        if why in seen:
            continue
        client = ctx.admin if user == "admin" else ctx.users[user]
        sug = client.post(ctx.p("/suggestions"), {**span(ctx, path, find), "replacement": replace,
                                                   "rationale": why})
        if decision:
            (ctx.admin if decider == "admin" else ctx.users[decider]).post(
                ctx.p(f"/suggestions/{sug['id']}/{decision}"))
        log(f"  suggestion by {user}: {decision or 'pending'}")
    why = "Agent: name the algorithms Pynguin implements (DynaMOSA, MIO, MOSA, Whole Suite)."
    if why not in seen:
        ctx.agent("admin").tool(
            "propose_edit", path="sections/related-work.tex", find="implements several algorithms",
            replace="implements DynaMOSA, MIO, MOSA and whole-suite generation", rationale=why)
        log("  suggestion by the agent token: pending")


# ── claims and the Verify queue ────────────────────────────────────────────────────────────────

# slot, sentence in sections/related-work.tex (or evaluation), search query in the paper, who links it
# (a user over REST, or "agent" via link_evidence), review (state, reviewer, note) or None
CLAIMS = [
    {"slot": "testpilot", "path": "sections/related-work.tex",
     "quote": "Schaefer et al.\\ evaluated TestPilot on 25 npm packages with a total of 1,684 API functions",
     "query": "25 npm packages 1,684 API functions", "by": "alice",
     "review": ("verified", "admin", "Matches the abstract.")},
    {"slot": "testpilot", "path": "sections/related-work.tex",
     "quote": "The generated tests reached a median statement coverage of 70.2\\%",
     "query": "median statement coverage 70.2%", "by": "alice",
     "review": ("verified", "bob", None), "change": ("coverage of 70.2\\%", "coverage of 70\\%")},
    {"slot": "testgen", "path": "sections/related-work.tex",
     "quote": "At Meta, 75\\% of the test cases proposed by TestGen-LLM built correctly and 57\\% passed reliably",
     "query": "75% test cases built correctly 57% passed reliably", "by": "admin",
     "review": ("verified", "alice", None)},
    {"slot": "testgen", "path": "sections/related-work.tex", "figure": True,
     "quote": "TestGen-LLM only recommends a test after it builds, passes repeatedly and increases coverage",
     "query": "filters build pass increase coverage", "by": "admin", "review": None},
    {"slot": "chattester", "path": "sections/related-work.tex",
     "quote": "Yuan et al.\\ report that tests written by ChatGPT frequently suffer from compilation errors "
              "and execution failures",
     "query": "compilation errors execution failures ChatGPT unit tests", "by": "alice",
     "review": ("rejected", "bob", "The linked sentence is about assertion quality; link the correctness "
                "numbers of the empirical study instead.")},
    {"slot": "libro", "path": "sections/related-work.tex",
     "quote": "LIBRO turns bug reports into failing tests and reproduced about one third of the studied bugs.",
     "query": "reproduce 33% of bugs Defects4J", "by": "agent", "review": None},
    {"slot": "internal", "path": "sections/evaluation.tex",
     "quote": "In our preliminary study, a noticeable share of the generated tests turned out to be flaky.",
     "query": "141 tests 7.4 percent flaky", "by": "admin",
     "review": ("verified", "alice", "Confidential source (our report under review).")},
]


def best_item(ctx: Ctx, slot: str, query: str, figure: bool = False) -> str | None:
    """The item key of the best sentence hit (or the paper's first figure)."""
    paper = ctx.papers.get(slot)
    if not paper or paper.get("state") != "ready":
        return None
    if figure:
        figs = ctx.admin.get(ctx.p(f"/papers/{paper['id']}/structure")).get("figures") or []
        return figs[0]["key"] if figs else None
    query_string = urllib.parse.urlencode({"q": query, "k": 3})
    hits = ctx.admin.get(ctx.p(f"/papers/{paper['id']}/search?{query_string}"))
    hits = hits.get("hits") or []
    return hits[0].get("key") if hits else None


def claim_at(ctx: Ctx, quote: str) -> dict | None:
    return next((c for c in ctx.admin.get(ctx.p("/claims"))
                 if quote in ((c.get("anchor") or {}).get("quote") or c.get("quote") or "")), None)


def make_claim(ctx: Ctx, spec: dict) -> dict | None:
    key = best_item(ctx, spec["slot"], spec["query"], spec.get("figure", False))
    if key is None:
        ctx.note(f"no evidence item for claim on {spec['slot']} (paper not ready?)")
        return None
    paper = ctx.papers[spec["slot"]]
    if spec["by"] == "agent":
        address = f"{paper['ref']}#{key}"
        ctx.agent("admin").tool("link_evidence", path=spec["path"], quote=spec["quote"], evidence=[address])
        return claim_at(ctx, spec["quote"])
    client = ctx.admin if spec["by"] == "admin" else ctx.users[spec["by"]]
    return client.post(ctx.p("/claims"), {**span(ctx, spec["path"], spec["quote"]),
                                          "evidence": [{"paper": paper["id"], "item_key": key}]})


def review_claim(ctx: Ctx, claim: dict, spec: dict) -> None:
    state, who, note = spec["review"]
    client = ctx.admin if who == "admin" else ctx.users[who]
    client.put(ctx.p(f"/claims/{claim['id']}/review"), {"state": state, "note": note})


def seed_claims(ctx: Ctx) -> None:
    """Claims with evidence by people and an agent; reviews verified / rejected / unverified; one
    changed after its review; a cite_item by the agent; the checker queued for all."""
    log("claims")
    refresh_papers(ctx)
    for spec in CLAIMS:
        if spec.get("change") and spec["quote"].replace(*spec["change"]) in file_text(ctx, spec["path"]):
            continue  # seeded before: the verified sentence was edited already
        claim = claim_at(ctx, spec["quote"])
        if claim is None:
            claim = make_claim(ctx, spec)
            if claim is None:
                continue
            log(f"  claim on {spec['slot']} by {spec['by']}")
            if spec["review"]:
                review_claim(ctx, claim, spec)
        if spec.get("change") and spec["change"][0] in spec["quote"]:
            old, new = spec["change"]
            if spec["quote"] in file_text(ctx, spec["path"]):  # a small edit keeps the anchor exact
                ctx.agent("alice").tool("edit_project_file", path=spec["path"], find=old, replace=new)
                log("  edited a verified sentence -> 'changed since review'")
    seed_cite_item(ctx)
    seed_unsupported(ctx)
    mark_by_person(ctx, "bob", INTRO, "Writing unit tests is tedious, and many projects ship with low coverage.",
                   "\"Many projects ship with low coverage\" needs a study, e.g. a large-scale coverage survey.")
    try:
        ctx.admin.post(ctx.p("/verify/check"))
    except ApiError as exc:
        ctx.note(f"checker not queued: {exc}")


def mark_by_person(ctx: Ctx, user: str, path: str, quote: str, note: str) -> None:
    """A person marks a passage as needing evidence (the editor's selection menu); again: the same mark."""
    try:
        ctx.users[user].post(ctx.p("/statements"), {**span(ctx, path, quote), "note": note})
        log(f"  {user} marked a passage as needing evidence")
    except (ApiError, RuntimeError) as exc:
        ctx.note(f"mark by {user} skipped: {exc}")


def mark_by_agent(ctx: Ctx, path: str, quote: str, note: str, user: str = "admin") -> str | None:
    """An agent marks a passage it cannot back yet (``mark_needs_evidence``); returns the mark's id."""
    try:
        made = ctx.agent(user).tool("mark_needs_evidence", path=path, quote=quote, note=note)
    except ApiError as exc:
        ctx.note(f"agent mark skipped: {exc}")
        return None
    log("  agent marked a passage as needing evidence")
    return made["statement"]


def remove_mark(ctx: Ctx, statement: str | None, user: str) -> None:
    """A person removes a mark (Verify: "Remove mark"; the text stays)."""
    if statement:
        ctx.users[user].delete(ctx.p(f"/statements/{statement}"))
        log(f"  {user} removed a needs-evidence mark")


def seed_cite_item(ctx: Ctx) -> None:
    """The agent cites a Pynguin item: inserts \\cite{key} and links the sentence in one call."""
    after = "Pynguin brings search-based unit test generation to Python"
    text = file_text(ctx, "sections/related-work.tex")
    if after + "~\\cite" in text or after + "\\cite" in text:
        return
    key = best_item(ctx, "pynguin", "Pynguin automated unit test generation framework for Python")
    if key is None:
        ctx.note("cite_item skipped: Pynguin not ready")
        return
    ctx.agent("admin").tool("cite_item", path="sections/related-work.tex",
                            paper=ctx.papers["pynguin"]["ref"], item_key=key, after=after)
    log("  agent cite_item on Pynguin")


UNSUPPORTED = ("Prior work has shown that search-based tools still reach higher branch coverage than "
               "LLM-based generators on classes with complex state.")


def seed_unsupported(ctx: Ctx) -> None:
    """An agent writes a literature statement it has no evidence for yet and marks it as needing
    evidence, so it is listed in Verify."""
    path = "sections/related-work.tex"
    text = file_text(ctx, path)
    if UNSUPPORTED not in text:
        anchor = "Whole-suite generation remains the strongest search-based baseline for Java"
        line_end = text.index("\n", text.index(anchor))
        ctx.agent("admin").tool("edit_project_file", path=path, find=text[text.index(anchor):line_end],
                                replace=text[text.index(anchor):line_end] + "\n" + UNSUPPORTED)
        log("  agent wrote a statement without evidence")
    mark_by_agent(ctx, path, UNSUPPORTED, "No paper in the project compares both on stateful classes yet.")


# ── a richer Verify queue (section claims_rich) ────────────────────────────────────────────────

INTRO, RELATED, APPROACH, EVAL = (f"sections/{n}.tex" for n in ("introduction", "related-work", "approach",
                                                                  "evaluation"))
RICH_U3 = "Selecting tests greedily by coverage gain has been studied for decades in test-suite minimisation."

# New sentences: (file, the line they follow, writer, lines). "agent:<user>" writes through that user's
# token; "alice" types them (search & replace as a person). The uncited literature sentences are marked
# as needing evidence by the agent (RICH_MARKS); alice removes the mark on RICH_U3 (textbook knowledge).
RICH_TEXT = [
    (INTRO, "Generators based on \\acp{LLM} promise", "agent:admin", [
        "Earlier studies found that developers rarely keep generated tests without editing them first."]),
    (RELATED, "The generated tests reached a median statement coverage", "agent:admin", [
        "An industrial study at Meta quotes the same coverage for TestPilot and notes that its packages were small~\\cite{@@testgen@@}.",
        "When a generated test fails, TestPilot re-prompts the model with the failing test and its error message.",
        "Its passing tests reach a median branch coverage of 52.8\\% across the 25 packages~\\cite{@@testpilot@@}."]),
    (RELATED, "TestGen-LLM only recommends a test after", "agent:admin", [
        "In Meta's test-a-thons it improved 11.5\\% of the classes it was applied to, and engineers accepted 73\\% of its recommendations~\\cite{@@testgen@@}.",
        "Only 25\\% of the classes received a test that builds, passes without flakiness and adds line coverage~\\cite{@@testgen@@}."]),
    (RELATED, "Yuan et al.\\ report that tests written", "agent:admin", [
        "In their study, only 42.1\\% of the ChatGPT-generated tests compiled and 24.8\\% passed~\\cite{@@chattester@@}.",
        "ChatTester feeds compiler error messages back to ChatGPT and raises the share of compilable tests from 39.0\\% to 73.3\\%~\\cite{@@chattester@@}."]),
    (RELATED, "LIBRO turns bug reports into failing tests", "agent:admin", [
        "LIBRO injects each generated test into the test class whose tokens overlap most with it~\\cite{@@libro@@}.",
        "Across Defects4J, LIBRO reproduced 215 of the 750 studied bugs~\\cite{@@libro@@}."]),
    (RELATED, "Pynguin brings search-based unit test generation", "agent:admin", [
        "Its authors sum the tool up in one sentence:."]),  # cite_item quotes into it
    (APPROACH, "where $S$ is the current suite.", "alice", [
        "The filter follows TestGen-LLM, which recommends a test only if it builds, passes reliably and increases coverage~\\cite{@@testgen@@}.",
        "The repair edge in Figure~\\ref{fig:pipeline} reuses the prompt template of ChatTester's iterative test refiner~\\cite{@@chattester@@}."]),
    (APPROACH, "The repair edge in Figure", "agent:admin", [RICH_U3]),
    (EVAL, "In our preliminary study,", "agent:alice", [
        "Most flaky tests in the pilot depended on the system clock, on hash map iteration order or on shared temporary files~\\cite{@@internal@@}.",
        "The share of flaky tests ranged from 4.4\\% for commons-lang to 14.6\\% for httpie~\\cite{@@internal@@}.",
        "Previous work has shown that flaky tests erode developers' trust in the whole test suite."]),
]

RICH_MARKS = [
    (INTRO, "Earlier studies found that developers rarely keep generated tests without editing them first.",
     "Needs a developer study; none of the project's papers measures this."),
    (EVAL, "Previous work has shown that flaky tests erode developers' trust in the whole test suite.",
     "Find a flaky-test survey to cite."),
]

# Claims on those sentences (and two existing ones). by: a user (claim route), "agent:<user>"
# (link_evidence with that user's token) or "cite:<user>" (cite_item: inserts the \cite and makes the
# claim). Evidence "slot#item key"; review (state, reviewer, note), applied once the checker is done;
# then: what happens after the review ("evidence" added by the agent, a person's "edit", "delete").
RICH_CLAIMS = [
    {"path": INTRO, "by": "bob", "kind": "citation", "evidence": ["pynguin#fig:1"],
     "quote": "Search-based tools such as EvoSuite~\\cite{@@evosuite@@} and Pynguin~\\cite{@@pynguin@@} generate tests\nautomatically, but their tests are often hard to read and their assertions are shallow.",
     "review": ("rejected", "alice", "Fig. 1 of Pynguin only shows its execution steps; it says nothing about "
                "readability or assertions. Cite a readability study instead (e.g. the ChatTester user study).")},
    {"path": INTRO, "by": "alice", "evidence": ["chattester#s:45", "chattester#fig:5", "testpilot#s:52"],
     "quote": "Generators based on \\acp{LLM} promise readable tests with meaningful assertions.",
     "review": ("verified", "bob", "Both studies back it; the ChatTester user study (Fig. 5) is the stronger source.")},
    {"path": RELATED, "by": "cite:admin", "find": "When a generated test fails, TestPilot re-prompts",
     "cite": ("testpilot#fig:4", "with the failing test and its error message", False),
     "evidence": ["testpilot#s:44"], "review": ("verified", "bob", None), "then": ("evidence", "testpilot#fig:8")},
    {"path": RELATED, "by": "admin", "kind": "free", "find": "median branch coverage of 52.8",
     "quote": "Its passing tests reach a median branch coverage of 52.8\\% across the 25 packages",
     "evidence": ["testpilot#tab:2", "testpilot#s:306"], "review": ("verified", "admin", "Table 2, branch column."),
     "then": ("edit", "tests reach a median", "tests achieve a median")},
    {"path": RELATED, "by": "bob", "evidence": ["testgen#s:5", "testgen#fig:2"],
     "quote": "In Meta's test-a-thons it improved 11.5\\% of the classes it was applied to, and engineers accepted 73\\% of its recommendations~\\cite{@@testgen@@}.",
     "review": ("verified", "alice", "Both numbers are in the abstract; the Sankey diagram is context only.")},
    {"path": RELATED, "by": "agent:admin", "evidence": ["testgen#s:190", "testgen#fig:2"], "review": None,
     "quote": "Only 25\\% of the classes received a test that builds, passes without flakiness and adds line coverage"},
    {"path": RELATED, "by": "alice", "evidence": ["chattester#tab:2", "chattester#s:145", "chattester#fig:4"],
     "quote": "In their study, only 42.1\\% of the ChatGPT-generated tests compiled and 24.8\\% passed~\\cite{@@chattester@@}.",
     "review": ("rejected", "bob", "Table 2 and the sentence give 42.1 % and 24.8 %, but Fig. 4 counts assertions, "
                "not compilation: remove it and I'll verify.")},
    {"path": RELATED, "by": "agent:admin", "evidence": ["chattester#fig:7", "chattester#tab:7", "chattester#s:276"],
     "quote": "ChatTester feeds compiler error messages back to ChatGPT and raises the share of compilable tests from 39.0\\% to 73.3\\%",
     "review": ("verified", "alice", None)},
    {"path": RELATED, "by": "alice", "evidence": ["libro#eq:1", "libro#s:121", "libro#fig:31"],
     "quote": "LIBRO injects each generated test into the test class whose tokens overlap most with it~\\cite{@@libro@@}.",
     "review": ("verified", "admin", "Equation (1) is the token overlap; Fig. 1 shows where the injection happens.")},
    {"path": RELATED, "by": "agent:alice", "evidence": ["libro#tab:4", "libro#fig:2"],
     "quote": "Across Defects4J, LIBRO reproduced 215 of the 750 studied bugs~\\cite{@@libro@@}.",
     "review": ("rejected", "bob", "Table IV says 251 of 750, not 215: the digits are swapped.")},
    {"path": RELATED, "by": "cite:admin", "find": "Its authors sum the tool up", "evidence": [], "review": None,
     "cite": ("pynguin#s:5", "Its authors sum the tool up in one sentence:", True)},
    {"path": APPROACH, "by": "alice", "evidence": ["testgen#fig:1", "testgen#s:188"],
     "quote": "The filter follows TestGen-LLM, which recommends a test only if it builds, passes reliably and increases coverage~\\cite{@@testgen@@}.",
     "review": ("verified", "admin", None)},
    {"path": APPROACH, "by": "bob", "kind": "free", "evidence": ["chattester#fig:9", "chattester#s:52"],
     "quote": "The repair edge in Figure~\\ref{fig:pipeline} reuses the prompt template of ChatTester's iterative test refiner",
     "review": ("verified", "alice", None), "then": ("delete",)},
    {"path": EVAL, "by": "agent:alice", "evidence": ["internal#s:11", "internal#tab:1"],
     "quote": "Most flaky tests in the pilot depended on the system clock, on hash map iteration order or on shared temporary files~\\cite{@@internal@@}.",
     "review": ("verified", "bob", "Matches our report (confidential: agents see only the address).")},
    {"path": EVAL, "by": "admin", "kind": "free", "evidence": ["internal#tab:1", "testgen#s:46"], "review": None,
     "quote": "The share of flaky tests ranged from 4.4\\% for commons-lang to 14.6\\% for httpie"},
    # Secondary citations (ADR 12): evidence sentences that themselves cite the work the claim means. The
    # TestGen sentence cites TestPilot ([43], a ready paper of the project: the card offers Open, the
    # checker names it); the Pynguin one cites EvoSuite ([5], in the project without a PDF). Both quotes
    # stop before their sentence's ~\cite, which the claims still take as their cite keys.
    {"path": RELATED, "by": "agent:admin", "evidence": ["testgen#s:321"], "review": None,
     "quote": "An industrial study at Meta quotes the same coverage for TestPilot and notes that its packages were small"},
    {"path": RELATED, "by": "alice", "evidence": ["pynguin#s:10"], "review": None,
     "quote": "Whole-suite generation remains the strongest search-based baseline for Java"},
]


def user_client(ctx: Ctx, who: str) -> Client:
    """``admin``/``alice``/… (session) or ``agent:<user>``/``cite:<user>`` (that user's seed token)."""
    if ":" in who:
        return ctx.agent(who.split(":", 1)[1])
    return ctx.admin if who == "admin" else ctx.users[who]


def person_replace(ctx: Ctx, who: str, path: str, find: str, replacement: str) -> None:
    """A person's edit: project search & replace (literal, one file), as in the editor's search panel."""
    file_id = files_by_path(ctx)[path]["id"]
    user_client(ctx, who).post(ctx.p("/replace"), {"q": find, "case": True, "replacement": replacement,
                                                   "files": [file_id]})


def rich_insert(ctx: Ctx, path: str, after: str, writer: str, lines: list[str]) -> None:
    text = file_text(ctx, path)
    line = next((ln for ln in text.split("\n") if ln.startswith(after)), None)
    if line is None:
        ctx.note(f"claims_rich: no line starting with {after[:40]!r} in {path}")
        return
    if writer.startswith("agent:"):
        end = text.index(line) + len(line)
        content = text[:end] + "\n" + "\n".join(lines) + text[end:]
        user_client(ctx, writer).tool("write_project_file", path=path, content=content)
    else:
        tail = line[-30:] + "\n" if text.count(line[-30:] + "\n") == 1 else line + "\n"
        person_replace(ctx, writer, path, tail, tail + "\n".join(lines) + "\n")
    log(f"  {writer} wrote {len(lines)} sentence(s) in {path}")


def rich_text(ctx: Ctx) -> None:
    """Insert the new sentences, unless they are there or a claim still remembers them (the orphan)."""
    remembered = [(c.get("anchor") or {}).get("quote") or "" for c in ctx.admin.get(ctx.p("/claims"))]
    for path, after, writer, lines in RICH_TEXT:
        text = file_text(ctx, path)
        new = [line for line in (substitute(ctx, s) for s in lines)  # start or end may have been edited
               if line[:40] not in text and line[-40:] not in text
               and not any(line[:40] in q for q in remembered)]
        if new:
            rich_insert(ctx, path, substitute(ctx, after), writer, new)


def cite_keys_of_sentences(ctx: Ctx) -> None:
    """Demos seeded before claims took their sentence's cite keys: a claim made without a kind on a
    passage before its sentence's ``~\\cite`` was free; it becomes the citation claim it is now made as."""
    probes = [substitute(ctx, (spec.get("find") or spec["quote"]))[:60] for spec in CLAIMS + RICH_CLAIMS
              if not spec.get("kind") and not spec["by"].startswith("cite:")]
    for claim in ctx.admin.get(ctx.p("/claims")):
        a = claim.get("anchor") or {}
        if claim["kind"] != "free" or claim["cite_keys"] or a.get("state") == "orphaned" or a.get("start") is None \
                or not any(p in (a.get("quote") or "") for p in probes):
            continue
        q = urllib.parse.urlencode({"file_id": a["file_id"], "start": a["start"], "end": a["end"]})
        found = ctx.admin.get(ctx.p(f"/claims/context?{q}"))
        if found.get("source") == "sentence":
            ctx.admin.patch(ctx.p(f"/claims/{claim['id']}"), {"kind": "citation", "cite_keys": found["cite_keys"]})
            log(f"  claim on {(a.get('quote') or '')[:40]!r} cites {', '.join(found['cite_keys'])}")


def rich_find(ctx: Ctx, spec: dict) -> dict | None:
    probe = substitute(ctx, spec.get("find") or spec["quote"])[:60]
    return next((c for c in ctx.admin.get(ctx.p("/claims"))
                 if probe in ((c.get("anchor") or {}).get("quote") or "")), None)


def rich_ref(ctx: Ctx, evidence: str) -> tuple[dict, str]:
    slot, key = evidence.split("#", 1)
    return ctx.papers[slot], key


def rich_make(ctx: Ctx, spec: dict) -> dict | None:
    """Create one claim the way ``by`` says; returns it (as listed)."""
    client, path = user_client(ctx, spec["by"]), spec["path"]
    if spec["by"].startswith("cite:"):
        paper, key = rich_ref(ctx, spec["cite"][0])
        out = client.tool("cite_item", path=path, paper=paper["ref"], item_key=key,
                          after=spec["cite"][1], quote=spec["cite"][2])
        for ev in spec["evidence"]:
            paper, key = rich_ref(ctx, ev)
            client.tool("add_claim_evidence", claim=out["claim_id"], paper=paper["ref"], item_key=key)
    elif spec["by"].startswith("agent:"):
        refs = [f"{p['ref']}#{k}" for p, k in (rich_ref(ctx, ev) for ev in spec["evidence"])]
        client.tool("link_evidence", path=path, quote=substitute(ctx, spec["quote"]), evidence=refs)
    else:
        evidence = [{"paper": p["id"], "item_key": k} for p, k in (rich_ref(ctx, ev) for ev in spec["evidence"])]
        client.post(ctx.p("/claims"), {**span(ctx, path, substitute(ctx, spec["quote"])),
                                       "kind": spec.get("kind"), "evidence": evidence})
    return rich_find(ctx, spec)


def rich_items_missing(ctx: Ctx) -> list[str]:
    """Evidence addresses of RICH_CLAIMS whose paper is not ready or whose item key does not exist."""
    missing = []
    for spec in RICH_CLAIMS:
        for ev in spec["evidence"] + ([spec["cite"][0]] if spec.get("cite") else []) + (
                [spec["then"][1]] if (spec.get("then") or ("",))[0] == "evidence" else []):
            paper, key = ctx.papers.get(ev.split("#")[0]), ev.split("#", 1)[1]
            try:
                ctx.admin.get(ctx.p(f"/papers/{paper['id']}/items/{urllib.parse.quote(key)}"))
            except (ApiError, TypeError):
                missing.append(ev)
    return missing


def wait_for_checker(ctx: Ctx, timeout: float = 240) -> None:
    """Until the checker has judged every claim's current sentence and evidence (its fixes included),
    so the reviews that follow record the final evidence."""
    def settled():
        claims = ctx.admin.get(ctx.p("/claims"))
        due = [c for c in claims if (c.get("anchor") or {}).get("state") != "orphaned"
               and (not c.get("check") or c["check"].get("stale"))]
        return not due
    try:
        wait_for("the checker", settled, timeout, every=4)
    except TimeoutError:
        ctx.note("claims_rich: the checker did not finish in time; reviews were set anyway")


def rich_after(ctx: Ctx, spec: dict, claim: dict) -> None:
    """What happens after the review: the agent adds evidence, a person rewords or deletes the sentence."""
    then = spec.get("then")
    if not then or claim["review"]["state"] == "unverified":
        return
    text = file_text(ctx, spec["path"])
    if then[0] == "evidence" and then[1].split("#", 1)[1] not in {e["item_key"] for e in claim["evidence"]}:
        paper, key = rich_ref(ctx, then[1])
        ctx.agent("admin").tool("add_claim_evidence", claim=claim["id"], paper=paper["ref"], item_key=key)
        log("  agent added evidence to a verified claim -> 'changed since review'")
    elif then[0] == "edit" and then[1] in text:
        person_replace(ctx, "alice", spec["path"], then[1], then[2])
        log("  alice reworded a verified sentence -> 'changed since review'")
    elif then[0] == "delete":
        probe = substitute(ctx, spec["quote"])[:60]
        line = next((ln for ln in text.split("\n") if ln.startswith(probe)), None)
        if line is not None:
            person_replace(ctx, "alice", spec["path"], line + "\n", "")
            log("  alice deleted a verified sentence -> orphaned claim")


def seed_claims_rich(ctx: Ctx) -> None:
    """A fuller Verify queue on top of ``claims``: ~15 more claims in every section, with 2-3 evidence
    items each (sentences, figures, tables, an equation; some not supporting), citation and free claims,
    made by people, agent tokens (link_evidence, cite_item, one quoting) on open and confidential papers;
    reviews by admin, alice and bob (verified, rejected with notes, unverified), two changed after their
    review (reworded; evidence added), one orphaned; passages the agent marked as needing evidence, one
    mark removed by alice."""
    log("claims (rich)")
    refresh_papers(ctx)
    missing = rich_items_missing(ctx)
    if missing:
        ctx.note(f"claims_rich skipped: evidence items not found: {', '.join(missing)}")
        return
    rich_text(ctx)
    cite_keys_of_sentences(ctx)
    made = []
    for spec in RICH_CLAIMS:
        claim = rich_find(ctx, spec)
        if claim is None:
            claim = rich_make(ctx, spec)
            log(f"  claim by {spec['by']}: {(claim or {}).get('kind')}, {len(spec['evidence'])} evidence")
        made.append(claim)
    ctx.admin.post(ctx.p("/verify/check"))
    wait_for_checker(ctx)
    for spec in RICH_CLAIMS:
        claim = rich_find(ctx, spec)
        if claim and spec["review"] and claim["review"]["state"] == "unverified":
            review_claim(ctx, claim, spec)
    for spec in RICH_CLAIMS:
        claim = rich_find(ctx, spec)
        if claim:
            rich_after(ctx, spec, claim)
    for path, quote, note in RICH_MARKS:
        mark_by_agent(ctx, path, quote, note)
    remove_mark(ctx, mark_by_agent(ctx, APPROACH, RICH_U3, "Which minimisation study?"), "alice")
    ctx.admin.post(ctx.p("/verify/check"))
    snapshot(ctx, "richer claims")


# ── validation groups (section groups) ─────────────────────────────────────────────────────────

THREATS_EDIT = ("a noticeable share of the generated tests", "a considerable share of the generated tests")

# In order. by: who creates and fills the group ("admin"/"alice" as a person, "agent:<user>" with that
# user's token); members: probes of the claim sentences (substrings of the anchor quote). state: None
# (mixed progress), "blocked" (alice's sign-off attempt is refused with 409, nothing changes), "signed"
# (bob verifies the rest first, alice signs off), "changed" (alice signs off, then her agent rewords a
# member: THREATS_EDIT). Left ungrouped: the flaky-share range and the orphaned repair-edge claim.
GROUPS = [
    {"name": "RQ1 Coverage numbers", "by": "admin", "state": None,
     "description": "Coverage, build and pass rates the related work reports. RQ1 compares our generator "
                    "against them, so every number must match its source exactly.",
     "members": ["Schaefer et al.\\ evaluated TestPilot", "The generated tests reached a median statement",
                 "median branch coverage of 52.8", "At Meta, 75\\%", "In Meta's test-a-thons",
                 "Only 25\\% of the classes received"]},
    {"name": "RQ2 Correctness and readability", "by": "agent:admin", "state": "blocked",
     "description": "How often generated tests compile and pass, how tools repair failing ones, and what "
                    "is said about readability: the background of RQ2.",
     "members": ["Search-based tools such as EvoSuite", "Generators based on \\acp{LLM} promise",
                 "Yuan et al.\\ report that tests written", "only 42.1\\% of the ChatGPT-generated tests",
                 "ChatTester feeds compiler error messages", "When a generated test fails, TestPilot",
                 "TestGen-LLM only recommends a test after"]},
    {"name": "Related work: tool facts", "by": "agent:alice", "state": "signed",
     "description": "What the cited tools are and how they work (no numbers), in the related work and "
                    "where the approach builds on them.",
     "members": ["Pynguin brings search-based unit test generation", "Its authors sum the tool up",
                 "The filter follows TestGen-LLM"],
     "verify": {"Pynguin brings search-based": "Its introduction lists the algorithms Pynguin implements.",
                "Its authors sum the tool up": "The quotation is verbatim from the abstract."},
     "note": "Every tool description checked against its paper; the Pynguin quotation is verbatim."},
    {"name": "Bug reproduction", "by": "alice", "state": None,
     "description": "LIBRO and reproducing bugs from reports: related, but a different goal than ours; "
                    "keep it short and exact.",
     "members": ["LIBRO turns bug reports into failing tests", "LIBRO injects each generated test",
                 "Across Defects4J, LIBRO reproduced"]},
    {"name": "Threats to validity", "by": "alice", "state": "changed",
     "description": "Statements about flaky tests that rest on our internal pilot (confidential report): "
                    "the report lists them without the report's text.",
     "members": ["In our preliminary study,", "Most flaky tests in the pilot"],
     "note": "Both statements match the internal flakiness report (v1)."},
]


def group_claim_ids(claims: list[dict], probes: list[str]) -> list[str]:
    """Ids of the claims whose sentence contains a probe (each probe must hit exactly one claim)."""
    ids = []
    for probe in probes:
        hits = [c["id"] for c in claims if probe in ((c.get("anchor") or {}).get("quote") or "")]
        if len(hits) != 1:
            raise RuntimeError(f"groups: {len(hits)} claims match {probe!r}")
        ids.append(hits[0])
    return ids


def groups_by_name(ctx: Ctx) -> dict[str, dict]:
    return {g["name"]: g for g in ctx.admin.get(ctx.p("/validation-groups"))["groups"]}


def group_fill(ctx: Ctx, spec: dict, claims: list[dict]) -> None:
    """Create the group the way ``by`` says (unless it exists) and move its missing members into it."""
    group = groups_by_name(ctx).get(spec["name"])
    agent = spec["by"].startswith("agent:")
    ids = group_claim_ids(claims, spec["members"])
    gid = (group or {}).get("id")  # a new group: every member is still to move
    todo = [c["id"] for c in claims if c["id"] in ids and (gid is None or c.get("group_id") != gid)]
    if group is not None and not todo:
        return
    client = user_client(ctx, spec["by"])
    if group is None:
        if agent:
            group = client.tool("create_validation_group", group=spec["name"],
                                description=spec["description"])["group"]
        else:
            group = client.post(ctx.p("/validation-groups"), {"name": spec["name"],
                                                             "description": spec["description"]})
        log(f"  {spec['by']} created group {spec['name']!r}")
    if todo and agent:
        client.tool("assign_claims_to_group", claims=todo, group=spec["name"])
    elif todo:
        client.post(ctx.p("/validation-groups/assign"), {"claims": todo, "group_id": group["id"]})
    if todo:
        log(f"  {spec['by']} moved {len(todo)} claim(s) into {spec['name']!r}")


def group_sign_off(ctx: Ctx, spec: dict) -> None:
    """bob verifies what is left (people only, normal review route), then alice signs off."""
    claims = ctx.admin.get(ctx.p("/claims"))
    for probe, note in (spec.get("verify") or {}).items():
        claim = next(c for c in claims if probe in ((c.get("anchor") or {}).get("quote") or ""))
        if claim["review"]["status"] != "verified":
            ctx.users["bob"].put(ctx.p(f"/claims/{claim['id']}/review"), {"state": "verified", "note": note})
            log(f"  bob verified {probe!r}")
    group = groups_by_name(ctx)[spec["name"]]
    if group["signoff"]["status"] == "none":
        ctx.users["alice"].put(ctx.p(f"/validation-groups/{group['id']}/signoff"), {"note": spec["note"]})
        log(f"  alice signed off {spec['name']!r}")


def group_blocked(ctx: Ctx, spec: dict) -> None:
    """alice tries to sign off a group with unverified members: 409 names the blocking claims."""
    group = groups_by_name(ctx)[spec["name"]]
    path = ctx.p(f"/validation-groups/{group['id']}/signoff")
    try:
        ctx.users["alice"].put(path, {"note": "All checked?"})
    except ApiError as exc:
        if exc.status != 409:
            raise
        log(f"  alice's sign-off of {spec['name']!r} refused: "
            f"{len(json.loads(exc.body).get('blocking') or [])} claims block it")
        return
    ctx.users["alice"].delete(path)  # should not happen: keep the group unsigned
    ctx.note(f"groups: {spec['name']!r} could be signed off (revoked again)")


def group_changed(ctx: Ctx, spec: dict) -> None:
    """Signed off, then alice's agent rewords a member: the sign-off shows 'changed since sign-off'."""
    old, new = THREATS_EDIT
    if old not in file_text(ctx, EVAL):
        return  # reworded on an earlier run
    group_sign_off(ctx, spec)
    ctx.agent("alice").tool("edit_project_file", path=EVAL, find=old, replace=new)
    log(f"  alice's agent reworded a member of {spec['name']!r} after the sign-off")


def seed_groups(ctx: Ctx) -> None:
    """Five validation groups (made by admin and alice as people and by their agent tokens), every claim
    but two in one; states: signed off, signed off and then changed, a sign-off refused with 409 because
    of unverified members, mixed progress."""
    log("validation groups")
    for spec in GROUPS:
        group_fill(ctx, spec, ctx.admin.get(ctx.p("/claims")))
    steps = {"signed": group_sign_off, "blocked": group_blocked, "changed": group_changed}
    for spec in GROUPS:
        if spec["state"]:
            steps[spec["state"]](ctx, spec)
    for g in ctx.admin.get(ctx.p("/validation-groups"))["groups"]:
        pr = g["progress"]
        log(f"  {g['name']}: {pr['verified']} of {pr['total']} verified, sign-off {g['signoff']['status']}")


# ── project sources (section sources, ADR 2) ───────────────────────────────────────────────────

COVERAGE_EVAL_PY = r'''"""Median line coverage per tool family over the pilot subjects (data/coverage.csv -> data/results.json)."""

import csv
import json
import statistics
import sys

LLM = {"llm-gen"}
SBST = {"evosuite", "pynguin"}


def read_rows(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def median_line_coverage(rows, tools):
    """The median of the per-project line coverage of one tool family."""
    values = [float(row["line_coverage"]) for row in rows if row["tool"] in tools]
    return round(statistics.median(values), 1)


def main(csv_path="data/coverage.csv", out_path="data/results.json"):
    rows = read_rows(csv_path)
    with open(out_path) as handle:
        results = json.load(handle)
    results["rq1"]["median_line_coverage"] = {"llm-gen": median_line_coverage(rows, LLM),
                                              "sbst": median_line_coverage(rows, SBST)}
    with open(out_path, "w") as handle:
        json.dump(results, handle, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
'''
# drift: prepended later, so the cited lines move without changing (the claim stays verified)
COVERAGE_EVAL_HEADER = """#!/usr/bin/env python3
# Usage: python3 code/coverage_eval.py [data/coverage.csv] [data/results.json]
# Re-run after every pilot run: sections/evaluation.tex quotes its output.
"""
RUN_PILOT_WARMUP = """# Warm up the build cache with one untimed compile, so the first subject is not slower.
for subject in $SUBJECTS; do
  ./tools/build.sh "$subject" --quiet >/dev/null
done

"""
RUN_PILOT_SH = """#!/bin/sh
# Pilot run: generate tests per subject, keep those that compile and pass, rerun them to find flaky ones.
set -eu
RUNS=10
SUBJECTS="commons-lang jsoup httpie flask"

""" + RUN_PILOT_WARMUP + """for subject in $SUBJECTS; do
  ./tools/generate.sh "$subject" --out "out/$subject"
  ./tools/keep-passing.sh "out/$subject"
  # Rerun every kept test RUNS times, each run in a fresh process with a shuffled test order.
  for run in $(seq 1 "$RUNS"); do
    ./tools/run-tests.sh "out/$subject/kept" --fresh-process --shuffle --seed "$run" \\
      >"logs/$subject-run-$run.log"
  done
done
python3 code/coverage_eval.py data/coverage.csv data/results.json
"""
# Projects x tools; the generated tests' column matches the pilot table (62, 70, 48, 81 %) and the chart.
COVERAGE_CSV = """project,language,tool,classes,line_coverage,branch_coverage
commons-lang,Java,llm-gen,112,62.4,51.0
commons-lang,Java,evosuite,112,78.9,69.3
jsoup,Java,llm-gen,86,70.2,58.7
jsoup,Java,evosuite,86,74.5,63.1
httpie,Python,llm-gen,41,48.3,39.9
httpie,Python,pynguin,41,55.1,44.0
flask,Python,llm-gen,57,81.0,72.4
flask,Python,pynguin,57,66.8,52.5
"""


def results_json(version: int) -> str:
    """data/results.json; version 2 (the drift) is a rerun: /rq1 changed (its claim turns `changed`), /rq3
    did not (its claim stays verified)."""
    doc = {"pilot": {"date": "2026-11-21" if version == 1 else "2026-11-28", "runs": 10, "seed": 42,
                     "subjects": ["commons-lang", "jsoup", "httpie", "flask"]},
           "rq1": {"median_line_coverage": {"llm-gen": 66.3 if version == 1 else 65.9, "sbst": 70.7}},
           "rq3": {"kept_tests": 1912, "flaky_tests": 141, "flaky_share": 0.074}}
    return json.dumps(doc, indent=2) + "\n"


def flaky_log() -> str:
    """logs/flaky-run.log: ten reruns of jsoup's kept tests, testParseDate fails in three of them."""
    def at(s: int) -> str:
        return f"2026-11-21 {s // 3600:02}:{s % 3600 // 60:02}:{s % 60:02}"
    t, lines = 35883, ["2026-11-21 09:58:02 INFO  pilot subject=jsoup kept=518 runs=10 order=shuffled"]
    for run in range(1, 11):
        fail = run in (3, 6, 9)
        lines.append(f"{at(t)} INFO  run {run}/10 start fresh-jvm seed={run}")
        t += 187 + 3 * run
        if fail:
            lines.append(f"{at(t)} WARN  run {run}/10 FAIL org.jsoup.helper.DateParserTest.testParseDate "
                         f"expected:<{at(t - 1)[11:]}> but was:<{at(t)[11:]}>")
        lines.append(f"{at(t)} INFO  run {run}/10 done passed={518 - fail} failed={int(fail)}")
        t += 1
    lines.append(f"{at(t)} INFO  summary subject=jsoup flaky=1 test=DateParserTest.testParseDate "
                 "failed=3/10 cause=compares-with-system-clock")
    return "\n".join(lines) + "\n"


def partner_log(version: int) -> str:
    """An uploaded, confidential CI export of an (invented) industry partner; version 2 appends nights
    after the summary the claim cites, so the claim stays put."""
    failing = {3: "OrderServiceTest.testRetryTimeout", 6: "CartTest.testExpiry", 9: "OrderServiceTest.testRetryTimeout",
               11: "InvoiceTest.testRounding", 13: "SessionTest.testIdleLogout"}
    lines = ["# Nightly CI of the partner, generated tests only (partner export, confidential)"]
    nights = range(1, 15) if version == 1 else range(1, 18)
    for n in nights:
        if n == 15:
            lines.append("summary 2026-11-17..2026-11-30 nights=14 kept=52 intermittent=4")
        test = failing.get(n)
        lines.append(f"2026-{11 if n <= 14 else 12}-{(16 + n) if n <= 14 else n - 14:02} nightly #{310 + n} "
                     f"kept=52 failed={1 if test else 0}" + (f" test={test}" if test else ""))
    if version == 1:
        lines.append("summary 2026-11-17..2026-11-30 nights=14 kept=52 intermittent=4")
    return "\n".join(lines) + "\n"


LAB_NOTE_TITLE = "Pilot run decisions"
LAB_NOTE = """# Pilot run decisions

Subjects: commons-lang, jsoup, httpie and flask, as planned in Table 1 of the paper.

We excluded the integration tests of httpie (tests/test_ssl.py, tests/test_downloads.py) from the pilot
because they need network access, which the pilot sandbox does not have.

Flaky tests stay in the suites; the pilot reports them per project instead of deleting them.

Decided in the group meeting on 2026-11-20 (Alice, Bob).
"""

ARTEFACT_TITLE = "RQ1 results explorer"
ARTEFACT_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>RQ1 results explorer</title>
<style>
  body { font: 14px/1.5 system-ui, sans-serif; margin: 24px; color: #1e293b; }
  table { border-collapse: collapse; margin: 12px 0; }
  th, td { padding: 4px 12px; border-bottom: 1px solid #e2e8f0; text-align: left; }
  th { cursor: pointer; user-select: none; }
  td.num { text-align: right; font-variant-numeric: tabular-nums; }
  tr.win td { background: #ccfbf1; }
  #hint { color: #64748b; font-size: 12px; }
</style>
</head>
<body>
<h1 id="title">RQ1 results explorer (pilot)</h1>
<p id="summary">Median line coverage of the generated tests: 66.3 %; search-based tools: 70.7 %.</p>
<table id="coverage-table">
  <thead><tr><th>Project</th><th>Language</th><th>Generated tests (%)</th><th>Search-based tool (%)</th><th>Tool</th></tr></thead>
  <tbody>
    <tr id="row-commons-lang"><td>commons-lang</td><td>Java</td><td class="num">62.4</td><td class="num">78.9</td><td>EvoSuite</td></tr>
    <tr id="row-jsoup"><td>jsoup</td><td>Java</td><td class="num">70.2</td><td class="num">74.5</td><td>EvoSuite</td></tr>
    <tr id="row-httpie"><td>httpie</td><td>Python</td><td class="num">48.3</td><td class="num">55.1</td><td>Pynguin</td></tr>
    <tr id="row-flask" class="win"><td>flask</td><td>Python</td><td class="num">81.0</td><td class="num">66.8</td><td>Pynguin</td></tr>
  </tbody>
</table>
<p id="hint">Click a column header to sort. The chart below is drawn by a script: its numbers are not static text, so the checker cannot judge them.</p>
<canvas id="chart" width="520" height="220" aria-label="Line coverage per project"></canvas>
<script>
  const table = document.getElementById('coverage-table');
  const body = table.tBodies[0];
  let sortedBy = null, ascending = true;
  function cellValue(row, index) {
    const text = row.cells[index].textContent.trim();
    const number = parseFloat(text);
    return Number.isNaN(number) ? text : number;
  }
  table.tHead.addEventListener('click', (event) => {
    const th = event.target.closest('th');
    if (!th) return;
    ascending = sortedBy === th.cellIndex ? !ascending : true;
    sortedBy = th.cellIndex;
    const rows = Array.from(body.rows).sort((a, b) => {
      const x = cellValue(a, sortedBy), y = cellValue(b, sortedBy);
      return (x > y ? 1 : x < y ? -1 : 0) * (ascending ? 1 : -1);
    });
    rows.forEach((row) => body.appendChild(row));
    draw();
  });
  function draw() {
    const canvas = document.getElementById('chart');
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.font = '12px system-ui, sans-serif';
    Array.from(body.rows).forEach((row, i) => {
      const x = 40 + i * 120;
      [[2, '#3b6cf6'], [3, '#94a3b8']].forEach(([col, colour], j) => {
        const value = cellValue(row, col), left = x + j * 26;
        ctx.fillStyle = colour;
        ctx.fillRect(left, 190 - value * 1.6, 22, value * 1.6);
        ctx.fillStyle = '#1e293b';
        ctx.fillText(value.toFixed(1), left - 2, 186 - value * 1.6);
      });
      ctx.fillText(cellValue(row, 0), x - 4, 206);
    });
  }
  draw();
</script>
</body>
</html>
"""
WEB_URL = "https://www.evosuite.org/"
PARTNER_LOG = "partner-ci.log"

# Project files: path -> (writer, content). The agents write them, as if pushed by a pipeline.
SOURCE_FILES = {
    "code/coverage_eval.py": ("agent:admin", COVERAGE_EVAL_PY),
    "code/run_pilot.sh": ("agent:admin", RUN_PILOT_SH),
    "data/coverage.csv": ("agent:alice", COVERAGE_CSV),
    "data/results.json": ("agent:alice", results_json(1)),
    "logs/flaky-run.log": ("agent:alice", flaky_log()),
}

SRC_HEADING = "\\paragraph{Pilot artefacts.}"
# what the main text of evosuite.org says (its news post); a page that changed leaves the claim out
SRC_WEB_SENTENCE = ("According to its project page, the fitness landscape EvoSuite faces is challenging, and "
                    "recent work improves the guidance of its search.")
# The sentences alice types after the coverage figure of sections/evaluation.tex, each cited by one claim.
# Evidence: (prefix, source, selector): prefix "file" (file:<path>#…, the source is made on first use) or
# "src" (the source found by path, name or URL); selector literal, (first, last) = the lines holding
# those markers in the head version, or ("p", marker) = the paragraph (note, web page) holding it.
# by: a person (claim route) or "agent:<user>" (link_evidence); review (state, reviewer, note) or None.
SOURCE_CLAIMS = [
    {"quote": "The evaluation script computes the median line coverage of each tool family over the subject projects.",
     "by": "agent:admin", "evidence": ("file", "code/coverage_eval.py", ("def median_line_coverage", "return round(")),
     "review": ("verified", "bob", "median_line_coverage() takes the median per family; main() calls it for both.")},
    {"quote": "Every kept test is rerun ten times, each run in a fresh process with a shuffled test order.",
     "by": "alice", "evidence": ("src", "code/run_pilot.sh", ("# Rerun every kept test", ">\"logs/")),
     "review": ("verified", "admin", None)},
    {"quote": "Before measuring, the pilot script warms up the build cache with one untimed compile per subject.",
     "by": "alice", "evidence": ("src", "code/run_pilot.sh", ("# Warm up", "done")),
     "review": ("verified", "bob", "The warm-up loop runs before the first subject.")},
    {"quote": "On jsoup, the generated tests reached 70.2\\% line coverage, close to the 74.5\\% of EvoSuite.",
     "by": "admin", "evidence": ("src", "data/coverage.csv", "row:3-4"),
     "review": ("verified", "alice", "Rows 3 and 4 of the coverage table.")},
    {"quote": "On flask, the generated tests covered 81.0\\% of the lines.",
     "by": "bob", "evidence": ("src", "data/coverage.csv", "cell:7:line_coverage"),
     "review": ("verified", "admin", None)},
    # the number check: 58.1 is not in the row (55.1); the mock judge says supported, the check caps it
    {"quote": "On httpie, Pynguin reached 58.1\\% line coverage.",
     "by": "agent:admin", "evidence": ("src", "data/coverage.csv", "row:6"), "review": None},
    {"quote": "Across the four subjects, the median line coverage of the generated tests was 66.3\\%, against 70.7\\% for the search-based tools.",
     "by": "admin", "evidence": ("src", "data/results.json", "key:/rq1/median_line_coverage"),
     "review": ("verified", "alice", "Matches results.json of the pilot run.")},
    {"quote": "Of 1,912 kept tests, 141 (7.4\\%) failed in at least one of the ten reruns.",
     "by": "agent:alice", "evidence": ("src", "data/results.json", "key:/rq3"),
     "review": ("verified", "bob", None)},
    {"quote": "In the logged flaky run, testParseDate of jsoup failed in 3 of 10 reruns because it compares against the system clock.",
     "by": "alice", "evidence": ("file", "logs/flaky-run.log", ("FAIL org.jsoup", "summary subject=jsoup")),
     "review": None},
    {"quote": "In Figure~\\ref{fig:coverage}, flask has the highest pilot coverage of the four subjects.",
     "by": "admin", "evidence": ("src", "figures/coverage.png", "rect:360,60,440,252"),
     "review": ("verified", "bob", "The rightmost bar (flask) is the tallest.")},
    {"quote": "We excluded the integration tests of httpie from the pilot because they need network access.",
     "by": "alice", "evidence": ("src", LAB_NOTE_TITLE, ("p", "integration tests of httpie")),
     "review": ("verified", "admin", "As decided in the group meeting (lab note).")},
    {"quote": "Only on flask did the generated tests beat the search-based tool, with 81.0\\% against 66.8\\%.",
     "by": "agent:admin", "evidence": ("src", ARTEFACT_TITLE, "el:row-flask"), "review": None},
    {"quote": "In the nightly CI of our industry partner, 4 of 52 kept generated tests failed intermittently within two weeks.",
     "by": "admin", "evidence": ("src", PARTNER_LOG, ("summary ", "summary ")),
     "review": ("verified", "alice", "Checked against the partner's export (confidential source).")},
]
SRC_WEB_CLAIM = {"quote": SRC_WEB_SENTENCE, "by": "alice", "evidence": ("src", WEB_URL, ("p", "fitness landscape faced by EvoSuite")),
                 "review": None}
# Groups: the coverage numbers join the existing RQ1 group, the rest a new group made by alice's agent.
SRC_RQ1 = ["On jsoup, the generated", "On flask, the generated tests covered", "On httpie, Pynguin reached",
           "Across the four subjects", "In Figure~\\ref{fig:coverage}, flask", "Only on flask did"]
SRC_ARTEFACTS = {"name": "Artefacts", "by": "agent:alice",
                 "description": "Statements about our pilot that rest on its artefacts rather than papers: the "
                                "scripts, data and logs in the tree, the lab note, the partner's CI export "
                                "(confidential) and the EvoSuite web page.",
                 "members": ["The evaluation script computes", "Every kept test is rerun", "Before measuring, the pilot",
                             "Of 1,912 kept tests", "In the logged flaky run", "We excluded the integration tests",
                             "In the nightly CI of our industry partner", SRC_WEB_SENTENCE[:40]]}


def sources_by(ctx: Ctx) -> list[dict]:
    return ctx.admin.get(ctx.p("/sources"))


def source_of(ctx: Ctx, ref: str) -> dict | None:
    """A live source by project file path, name or URL."""
    return next((s for s in sources_by(ctx) if ref in (s.get("path"), s.get("name"), s.get("url"))), None)


def source_text(ctx: Ctx, src: dict) -> str:
    raw = ctx.admin.get(ctx.p(f"/sources/{src['key']}/versions/{src['head']['version']}/raw"), raw=True)
    return raw.decode("utf-8")


def line_range(text: str, first: str, last: str) -> str:
    """``L<a>-L<b>``: the first line holding ``first`` up to the next line (from there) holding ``last``."""
    lines = text.split("\n")
    a = next(i for i, ln in enumerate(lines) if first in ln)
    b = next(i for i, ln in enumerate(lines) if i >= a and last in ln)
    return f"L{a + 1}" if a == b else f"L{a + 1}-L{b + 1}"


def unit_holding(ctx: Ctx, src: dict, marker: str, most: int = 40) -> str | None:
    """The first paragraph ``p:<n>`` of a note or web page whose text holds ``marker``."""
    for n in range(1, most + 1):
        try:
            got = ctx.admin.get(ctx.p(f"/sources/{src['key']}/content?selector=p:{n}"))
        except ApiError:
            return None
        if marker in (got.get("text") or ""):
            return f"p:{n}"
    return None


def source_address(ctx: Ctx, evidence: tuple) -> str | None:
    """The evidence address of a SOURCE_CLAIMS entry, resolved against the head of its source."""
    prefix, ref, sel = evidence
    if prefix == "file":
        text = file_text(ctx, ref)
        return f"file:{ref}#{line_range(text, *sel) if isinstance(sel, tuple) else sel}"
    src = source_of(ctx, ref)
    if src is None or not src.get("head"):
        return None
    if isinstance(sel, tuple):
        sel = unit_holding(ctx, src, sel[1]) if sel[0] == "p" else line_range(source_text(ctx, src), *sel)
    return f"src:{src['key']}#{sel}" if sel else None


def src_files(ctx: Ctx) -> None:
    """Scripts, data and a log in the project tree (written by the agent tokens, as a pipeline would)."""
    have = files_by_path(ctx)
    for path, (writer, content) in SOURCE_FILES.items():
        if path not in have:
            user_client(ctx, writer).tool("write_project_file", path=path, content=content)
            log(f"  {writer} wrote {path}")


def src_add(ctx: Ctx) -> None:
    """Sources by reference and by upload, each the way a member or an agent adds them."""
    if source_of(ctx, "code/run_pilot.sh") is None:
        ctx.agent("admin").tool("add_source", project_file="code/run_pilot.sh")
        log("  admin's agent added code/run_pilot.sh (add_source)")
    for path, who in (("data/coverage.csv", "alice"), ("data/results.json", "alice"),
                      ("figures/coverage.png", "admin")):
        if source_of(ctx, path) is None:
            user_client(ctx, who).post(ctx.p("/sources"), {"project_file": path})
            log(f"  {who} added {path} as a source")
    csv_src = source_of(ctx, "data/coverage.csv")
    if not (csv_src.get("settings") or {}).get("row_key"):
        ctx.users["alice"].put(ctx.p(f"/sources/{csv_src['key']}/settings"), {"row_key": ["project", "tool"]})
        log("  alice set the row key project + tool on coverage.csv")
    if source_of(ctx, LAB_NOTE_TITLE) is None:
        ctx.users["alice"].post(ctx.p("/sources/notes"), {"text": LAB_NOTE, "name": LAB_NOTE_TITLE})
        log("  alice wrote the lab note")
    if source_of(ctx, ARTEFACT_TITLE) is None:
        made = ctx.agent("admin").tool("publish_artefact", html=ARTEFACT_HTML, title=ARTEFACT_TITLE)["source"]
        log(f"  admin's agent published the HTML artefact {made['key']!r}")
    src_confidential(ctx)
    if source_of(ctx, WEB_URL) is None:
        made = ctx.users["alice"].post(ctx.p("/sources/links"), {"url": WEB_URL})
        log(f"  alice added the link {WEB_URL} (fetch {(made.get('fetch') or {}).get('state')})")


def src_confidential(ctx: Ctx) -> None:
    """admin uploads the partner's CI export and marks it confidential (people only)."""
    src = source_of(ctx, PARTNER_LOG)
    if src is None:
        src = ctx.admin.upload(ctx.p("/sources/upload"), {}, PARTNER_LOG, partner_log(1).encode(), "text/plain")
        log(f"  admin uploaded {PARTNER_LOG}")
    if not src.get("confidential"):
        ctx.admin.patch(ctx.p(f"/sources/{src['key']}"), {"confidential": True})
        log(f"  admin marked {PARTNER_LOG} confidential")


def src_text(ctx: Ctx) -> None:
    """alice types the paragraph after the coverage figure (and the web sentence once the page is there)."""
    text = file_text(ctx, EVAL)
    if SRC_HEADING not in text:
        rich_insert(ctx, EVAL, "\\end{figure}", "alice", ["", SRC_HEADING] + [s["quote"] for s in SOURCE_CLAIMS])
        return
    for before, spec in zip(SOURCE_CLAIMS, SOURCE_CLAIMS[1:], strict=False):  # sentences added later
        if spec["quote"] not in text and rich_find(ctx, spec) is None and before["quote"] in text:
            rich_insert(ctx, EVAL, before["quote"], "alice", [spec["quote"]])
            text = file_text(ctx, EVAL)


def src_make(ctx: Ctx, spec: dict) -> bool:
    """One claim citing a source span; False when its source is not ready."""
    address = source_address(ctx, spec["evidence"])
    if address is None:
        ctx.note(f"sources: no evidence yet for {spec['quote'][:50]!r} ({spec['evidence'][1]})")
        return False
    if spec["by"].startswith("agent:"):
        user_client(ctx, spec["by"]).tool("link_evidence", path=EVAL, quote=spec["quote"], evidence=[address])
    else:
        user_client(ctx, spec["by"]).post(ctx.p("/claims"), {**span(ctx, EVAL, spec["quote"]),
                                                             "evidence": [{"paper": address}]})
    log(f"  claim by {spec['by']} on {address}")
    return True


def src_web(ctx: Ctx) -> list[dict]:
    """The web claim, once the worker fetched the page (no internet: the source shows a failed fetch)."""
    def fetched():
        state = ((source_of(ctx, WEB_URL) or {}).get("fetch") or {}).get("state")
        return state if state in ("done", "failed") else None
    try:
        state = wait_for("the web link fetch", fetched, 60)
    except TimeoutError:
        state = "pending"
    if state != "done":
        fetch = (source_of(ctx, WEB_URL) or {}).get("fetch") or {}
        ctx.note(f"sources: {WEB_URL} not fetched ({state}: {fetch.get('error') or fetch.get('code')}); "
                 "no web claim. Refetch it in the Sources panel, then re-run --only sources")
        return []
    if SRC_WEB_SENTENCE not in file_text(ctx, EVAL):
        rich_insert(ctx, EVAL, SOURCE_CLAIMS[-1]["quote"], "alice", [SRC_WEB_SENTENCE])
    return [SRC_WEB_CLAIM]


def src_drift(ctx: Ctx) -> None:
    """New versions after the reviews: the cited span of results.json changes (`changed`, the diff in
    Verify), coverage_eval.py gains a header (cited lines move, the claim stays), the warm-up block of
    run_pilot.sh goes (lost), and the partner log gets newer nights after the cited summary (stays)."""
    if COVERAGE_EVAL_HEADER not in file_text(ctx, "code/coverage_eval.py"):
        ctx.agent("admin").tool("write_project_file", path="code/coverage_eval.py",
                   content=COVERAGE_EVAL_HEADER + file_text(ctx, "code/coverage_eval.py"))
        log("  admin's agent added a header to coverage_eval.py (cited lines move)")
    if RUN_PILOT_WARMUP in file_text(ctx, "code/run_pilot.sh"):
        ctx.agent("admin").tool("edit_project_file", path="code/run_pilot.sh", find=RUN_PILOT_WARMUP, replace="")
        log("  admin's agent removed the warm-up from run_pilot.sh (its citation is lost)")
    if '"2026-11-28"' not in file_text(ctx, "data/results.json"):
        ctx.agent("alice").tool("write_project_file", path="data/results.json", content=results_json(2))
        log("  alice's agent wrote the rerun's results.json (/rq1 changed, /rq3 not)")
    for path in ("code/coverage_eval.py", "code/run_pilot.sh", "data/results.json"):
        ctx.admin.post(ctx.p("/sources"), {"project_file": path})  # snapshot now (else: next checker run)
    partner = source_of(ctx, PARTNER_LOG)
    if partner and partner["head"]["seq"] < 2:
        ctx.admin.upload(ctx.p("/sources/upload"), {"key": partner["key"]}, PARTNER_LOG,
                         partner_log(2).encode(), "text/plain")
        log(f"  admin uploaded version 2 of {PARTNER_LOG} (nights appended after the cited summary)")


def src_groups(ctx: Ctx) -> None:
    """The coverage numbers join RQ1, the other claims the new group *Artefacts*."""
    claims = ctx.admin.get(ctx.p("/claims"))
    have = [p for p in SRC_RQ1 + SRC_ARTEFACTS["members"]
            if any(p in ((c.get("anchor") or {}).get("quote") or "") for c in claims)]
    group_fill(ctx, {"name": "RQ1 Coverage numbers", "by": "admin", "description": "",
                     "members": [p for p in SRC_RQ1 if p in have]}, claims)
    group_fill(ctx, {**SRC_ARTEFACTS, "members": [p for p in SRC_ARTEFACTS["members"] if p in have]},
               ctx.admin.get(ctx.p("/claims")))


def seed_sources(ctx: Ctx) -> None:
    """Evidence beyond papers (ADR 2): code and data in the tree (file: addresses, add_source, a CSV row
    key), the coverage figure as an image, a lab note, an HTML artefact published by an agent, a web link,
    a confidential upload; 13 claims on a new paragraph of the evaluation (one with a number the data
    does not hold), reviewed, then new versions that change, move and lose cited spans; grouped."""
    log("sources")
    src_files(ctx)
    src_add(ctx)
    src_text(ctx)
    specs = SOURCE_CLAIMS + src_web(ctx)
    for spec in specs:
        if rich_find(ctx, spec) is None:
            src_make(ctx, spec)
    ctx.admin.post(ctx.p("/verify/check"))
    wait_for_checker(ctx)
    for spec in specs:
        claim = rich_find(ctx, spec)
        if claim and spec["review"] and claim["review"]["state"] == "unverified":
            review_claim(ctx, claim, spec)
    src_drift(ctx)
    src_groups(ctx)
    ctx.admin.post(ctx.p("/verify/check"))
    for s in sources_by(ctx):
        c = s["citations"]
        log(f"  {s['kind']:<5} {s['key']:<22} v{(s.get('head') or {}).get('seq', '-')} "
            f"{c['claims']} claim(s), {c['changed']} changed, {c['lost']} lost"
            + (" [confidential]" if s["confidential"] else ""))
    snapshot(ctx, "pilot artefacts")


# ── sharing, tokens ────────────────────────────────────────────────────────────────────────────

SHARE_LINKS = [
    ("viewer", "Reviewer 2 (read only)", None, None),
    ("commenter", "External advisor (comments)", 30, None),
    ("editor", "Co-author laptop (edit)", 30, None),  # links last at most 30 days (ADR 3 §4)
    ("viewer", "Old workshop link (revoked)", None, "revoke"),
    ("viewer", "Seminar demo (expired)", 1, "expire"),
]


def seed_share_links(ctx: Ctx) -> None:
    log("share links")
    have = {link["label"]: link for link in ctx.admin.get(ctx.p("/share-links"))}
    for role, label, days, fate in SHARE_LINKS:
        if label in have:
            continue
        try:
            made = ctx.admin.post(ctx.p("/share-links"), {"role": role, "label": label, "expires_days": days})
        except ApiError as exc:
            ctx.note(f"share link {role!r} not supported by this server: {exc.status}")
            continue
        log(f"  {role:<9} {label}: {made.get('url')}")
        if role != "editor" and not fate:
            ctx.secrets.append(f"share link ({label}): {made.get('url')}")
        if fate == "revoke":
            ctx.admin.delete(ctx.p(f"/share-links/{made['id']}"))
        elif fate == "expire":
            expire_link(ctx, made["id"])


def expire_link(ctx: Ctx, link_id: str) -> None:
    """No API sets a past expiry: with --db-url the link is backdated in the database."""
    if not ctx.args.db_url:
        ctx.note("expired share link: pass --db-url to backdate it (no API for a past expiry)")
        return
    try:
        import psycopg  # only available under `uv run` in backend/
    except ImportError:
        ctx.note("expired share link: psycopg missing (run under `cd backend && uv run`)")
        return
    with psycopg.connect(ctx.args.db_url) as conn:
        conn.execute("UPDATE project_share_links SET expires_at = now() - interval '1 day' WHERE id = %s",
                     (link_id,))
    log("  backdated the expiry in the database")


def seed_tokens(ctx: Ctx) -> None:
    """A long-lived all-scope token for connecting an agent (secret printed once) plus a read-only one."""
    log("agent tokens")
    have = {t["name"] for t in ctx.admin.get(ctx.p("/tokens")) if not t.get("revoked_at")}
    if AGENT_TOKEN not in have:
        made = ctx.admin.post(ctx.p("/tokens"),
                              {"name": AGENT_TOKEN, "scopes": ALL_SCOPES, "expires_days": 90})
        ctx.secrets.append(f"agent token '{AGENT_TOKEN}' (all scopes, 90 days): {made['secret']}")
        ctx.args._git_token = made["secret"]
        agent = Client(ctx.args.base, token=made["secret"])
        for name in ("get_project", "list_project_papers", "list_claim_reviews"):
            agent.tool(name)  # fills the token's call log
        log("  created (secret printed at the end)")
    if "Literature reader (read only)" not in have:
        ctx.users["alice"].post(ctx.p("/tokens"), {"name": "Literature reader (read only)",
                                                   "scopes": ["read"], "expires_days": 30})


# ── chat and reports ───────────────────────────────────────────────────────────────────────────


def chat_turn(client: Client, ctx: Ctx, chat_id: str, message: str) -> None:
    """Post a message; the answer streams as SSE, read to the end."""
    client.call("POST", ctx.p(f"/chats/{chat_id}/messages"), {"message": message}, raw=True, timeout=300)


def seed_chat(ctx: Ctx) -> None:
    """Two chats against the (mock) model and a report shared with the project."""
    log("chat and report")
    chats = {c["title"]: c for c in ctx.admin.get(ctx.p("/chats"))}
    plan = [("Where do LLM test generators fail? (mock)",
             "What correctness problems do LLM-generated unit tests have? Cite the papers."),
            ("Coverage numbers per paper (mock)",
             "Which coverage numbers do TestPilot and TestGen-LLM report?")]
    for title, question in plan:
        if title in chats:
            continue
        chat = ctx.admin.post(ctx.p("/chats"), {"title": title})
        try:
            chat_turn(ctx.admin, ctx, chat["id"], question)
        except (ApiError, OSError) as exc:
            ctx.note(f"chat turn failed: {exc}")
        chats[title] = chat
        log(f"  chat: {title}")
    reports = {r["title"] for r in ctx.admin.get(ctx.p("/reports"))}
    title = "Correctness of LLM-generated tests (mock report)"
    if title not in reports:
        rep = ctx.admin.post(ctx.p("/reports"), {"title": title, "chat_id": chats[plan[0][0]]["id"],
                                                 "markdown": REPORT_MD})
        ctx.admin.post(ctx.p(f"/reports/{rep['id']}/share"), {"all": True})
        log("  report shared with the project")


REPORT_MD = """# Correctness of LLM-generated tests

*Demo report written by the seed script; the chat behind it ran against the mock model.*

- ChatGPT-written unit tests often fail to compile or fail when executed (ChatTester study).
- TestGen-LLM keeps only candidates that build, pass repeatedly and add coverage.
- Our internal pilot (confidential) found 7.4 % flaky tests among kept tests.

Open question: does iterative repair also reduce flakiness?
"""


# ── the other projects ─────────────────────────────────────────────────────────────────────────


def seed_other_projects(ctx: Ctx) -> None:
    """A literature-only project owned by alice (reuse prompt, missing PDFs, title search) and an
    archived one, so the project list has more than one row."""
    log("other projects")
    alice = ctx.users["alice"]
    small = find_project(alice, SMALL_TITLE)
    if small is None:
        small = alice.post("/api/projects", {"title": SMALL_TITLE, "manuscript": False,
                                             "description": "Literature only: papers about flaky tests."})
        join(alice, small["id"], ctx.user_ids["admin"], ctx.admin, "editor")
        join(alice, small["id"], ctx.user_ids["bob"], ctx.users["bob"], "viewer")
        # Left pending: carol sees it on her project list, alice under Share & members.
        alice.post(f"/api/projects/{small['id']}/invitations", {"user_id": ctx.user_ids["carol"], "role": "commenter"})
    sp = f"/api/projects/{small['id']}"
    held = alice.get(f"{sp}/papers")
    for identifier, note in (("arXiv:2402.09171", "Own row of this project (ADR 3 §2); PDF missing here."),
                             ("10.1145/3180155.3180164", "DeFlaker; PDF missing."),
                             ("An empirical analysis of flaky tests", "Luo et al., added by title.")):
        if len(held) >= 3:
            break
        try:
            row = alice.post(f"{sp}/papers", {"identifier": identifier, "note": note})
            log(f"  {SMALL_TITLE}: {identifier} reused={row.get('reused')}")
        except ApiError as exc:
            ctx.note(f"{SMALL_TITLE}: could not add {identifier}: {exc.status}")
    old = find_project(ctx.admin, ARCHIVED_TITLE)
    if old is None:
        old = ctx.admin.post("/api/projects", {"title": ARCHIVED_TITLE, "template": "article"})
        ctx.admin.patch(f"/api/projects/{old['id']}", {"archived": True})
        log(f"  {ARCHIVED_TITLE} (archived)")


# ── diagrams ───────────────────────────────────────────────────────────────────────────────────


def render_diagram(source: str) -> bytes | None:
    """The diagram's PDF from the app's own renderer (frontend/scripts/hylimo-pdf.ts, Node >= 22.18
    with the frontend's node_modules); None when that is not available here."""
    frontend = Path(__file__).resolve().parent.parent / "frontend"
    if shutil.which("node") is None or not (frontend / "node_modules" / "@hylimo" / "diagram").is_dir():
        return None
    done = subprocess.run(["node", "scripts/hylimo-pdf.ts"], cwd=frontend, input=source.encode(),
                          capture_output=True, timeout=300)
    if done.returncode != 0:
        raise RuntimeError(f"hylimo-pdf: {done.stderr.decode(errors='replace')[:300]}")
    return done.stdout


def seed_diagrams(ctx: Ctx) -> None:
    """A HyLiMo diagram of the approach (figures/approach.hyl), its PDF at the target its header names
    (rendered here and uploaded; a member's browser re-renders it after edits), and the figure in
    sections/approach.tex. The figure is added only once the PDF exists, so the build never breaks."""
    log("diagrams")
    have = files_by_path(ctx)
    if DIAGRAM_PATH not in have:
        ctx.admin.post(ctx.p("/files"), {"path": DIAGRAM_PATH, "content": DIAGRAM_HYL})
        have = files_by_path(ctx)
    pdf_file = have.get(DIAGRAM_PDF)
    stamp = lambda f: datetime.fromisoformat(f["updated_at"])  # noqa: E731
    if pdf_file is None or stamp(pdf_file) < stamp(have[DIAGRAM_PATH]):
        pdf = render_diagram(file_text(ctx, DIAGRAM_PATH))
        if pdf is None:
            ctx.note(f"{DIAGRAM_PDF} not rendered (needs node and frontend/node_modules); opening the "
                     "project in a browser renders it, then re-run --only diagrams for the figure")
            return
        ctx.admin.upload(ctx.p("/files/upload"), {"path": DIAGRAM_PDF}, "approach-diagram.pdf", pdf,
                         "application/pdf")
        log(f"  {DIAGRAM_PDF} rendered")
    approach = file_text(ctx, "sections/approach.tex")
    if DIAGRAM_PDF not in approach:
        write_file(ctx, ctx.agent("admin"), "sections/approach.tex", approach.rstrip("\n") + "\n" + DIAGRAM_FIGURE)
        snapshot(ctx, "approach diagram")


# ── draw.io diagram ────────────────────────────────────────────────────────────────────────────

DRAWIO_PATH = "figures/related-work-map.drawio"
DRAWIO_PDF = "figures/related-work-map.pdf"
DRAWIO_XML = """<!-- export: figures/related-work-map.pdf -->
<mxfile>
  <diagram id="map" name="Related work">
    <mxGraphModel grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="0" pageScale="1" pageWidth="850" pageHeight="1100" math="0" shadow="0">
      <root>
        <mxCell id="0" />
        <mxCell id="1" parent="0" />
        <mxCell id="root" parent="1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#f1f5f9;strokeColor=#334155;fontStyle=1;" value="Unit test generation" vertex="1">
          <mxGeometry x="400" y="20" width="180" height="44" as="geometry" />
        </mxCell>
        <mxCell id="llm" parent="1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#ccfbf1;strokeColor=#14b8a6;fontStyle=1;" value="LLM-based" vertex="1">
          <mxGeometry x="85" y="120" width="150" height="44" as="geometry" />
        </mxCell>
        <mxCell id="sbst" parent="1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#ccfbf1;strokeColor=#14b8a6;fontStyle=1;" value="Search-based" vertex="1">
          <mxGeometry x="445" y="120" width="150" height="44" as="geometry" />
        </mxCell>
        <mxCell id="bug" parent="1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#ccfbf1;strokeColor=#14b8a6;fontStyle=1;" value="Bug reproduction" vertex="1">
          <mxGeometry x="720" y="120" width="150" height="44" as="geometry" />
        </mxCell>
        <mxCell id="tp" parent="1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#dbeafe;strokeColor=#3b6cf6;" value="TestPilot (npm)" vertex="1">
          <mxGeometry x="0" y="210" width="150" height="44" as="geometry" />
        </mxCell>
        <mxCell id="ct" parent="1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#dbeafe;strokeColor=#3b6cf6;" value="ChatTester (Java)" vertex="1">
          <mxGeometry x="170" y="210" width="150" height="44" as="geometry" />
        </mxCell>
        <mxCell id="tg" parent="1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#dbeafe;strokeColor=#3b6cf6;" value="TestGen-LLM (Meta)" vertex="1">
          <mxGeometry x="85" y="290" width="150" height="44" as="geometry" />
        </mxCell>
        <mxCell id="es" parent="1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#dbeafe;strokeColor=#3b6cf6;" value="EvoSuite (Java)" vertex="1">
          <mxGeometry x="360" y="210" width="150" height="44" as="geometry" />
        </mxCell>
        <mxCell id="py" parent="1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#dbeafe;strokeColor=#3b6cf6;" value="Pynguin (Python)" vertex="1">
          <mxGeometry x="530" y="210" width="150" height="44" as="geometry" />
        </mxCell>
        <mxCell id="li" parent="1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#dbeafe;strokeColor=#3b6cf6;" value="LIBRO" vertex="1">
          <mxGeometry x="720" y="210" width="150" height="44" as="geometry" />
        </mxCell>
        <mxCell id="e1" parent="1" source="root" target="llm" style="endArrow=block;html=1;rounded=0;strokeColor=#64748b;" edge="1">
          <mxGeometry relative="1" as="geometry" />
        </mxCell>
        <mxCell id="e2" parent="1" source="root" target="sbst" style="endArrow=block;html=1;rounded=0;strokeColor=#64748b;" edge="1">
          <mxGeometry relative="1" as="geometry" />
        </mxCell>
        <mxCell id="e3" parent="1" source="root" target="bug" style="endArrow=block;html=1;rounded=0;strokeColor=#64748b;" edge="1">
          <mxGeometry relative="1" as="geometry" />
        </mxCell>
        <mxCell id="e4" parent="1" source="llm" target="tp" style="endArrow=block;html=1;rounded=0;strokeColor=#64748b;" edge="1">
          <mxGeometry relative="1" as="geometry" />
        </mxCell>
        <mxCell id="e5" parent="1" source="llm" target="ct" style="endArrow=block;html=1;rounded=0;strokeColor=#64748b;" edge="1">
          <mxGeometry relative="1" as="geometry" />
        </mxCell>
        <mxCell id="e6" parent="1" source="llm" target="tg" style="endArrow=block;html=1;rounded=0;strokeColor=#64748b;" edge="1">
          <mxGeometry relative="1" as="geometry" />
        </mxCell>
        <mxCell id="e7" parent="1" source="sbst" target="es" style="endArrow=block;html=1;rounded=0;strokeColor=#64748b;" edge="1">
          <mxGeometry relative="1" as="geometry" />
        </mxCell>
        <mxCell id="e8" parent="1" source="sbst" target="py" style="endArrow=block;html=1;rounded=0;strokeColor=#64748b;" edge="1">
          <mxGeometry relative="1" as="geometry" />
        </mxCell>
        <mxCell id="e9" parent="1" source="bug" target="li" style="endArrow=block;html=1;rounded=0;strokeColor=#64748b;" edge="1">
          <mxGeometry relative="1" as="geometry" />
        </mxCell>
      </root>
    </mxGraphModel>
  </diagram>
</mxfile>
"""
DRAWIO_FIGURE = r"""
\begin{figure}[t]
  \centering
  \includegraphics[width=\linewidth]{figures/related-work-map.pdf}
  \caption{Map of the related work: LLM-based and search-based generators and bug reproduction.}
  \label{fig:related-map}
\end{figure}
"""


def seed_drawio(ctx: Ctx) -> None:
    """A draw.io map of the related work (figures/related-work-map.drawio). Its PDF is drawn only in a
    browser (draw.io's SVG export, docs/develop/drawio.md): opening the project as a member renders it
    (the diagram sweep). Once the PDF exists, a re-run adds the figure to sections/related-work.tex."""
    log("drawio")
    have = files_by_path(ctx)
    if DRAWIO_PATH not in have:
        ctx.admin.post(ctx.p("/files"), {"path": DRAWIO_PATH, "content": DRAWIO_XML})
        have = files_by_path(ctx)
    if DRAWIO_PDF not in have:
        ctx.note(f"{DRAWIO_PDF} is drawn by the browser: open the project once, then re-run --only drawio")
        return
    related = file_text(ctx, "sections/related-work.tex")
    if DRAWIO_PDF not in related:
        write_file(ctx, ctx.agent("admin"), "sections/related-work.tex", related.rstrip("\n") + "\n" + DRAWIO_FIGURE)
        snapshot(ctx, "related-work map")


# ── driver ─────────────────────────────────────────────────────────────────────────────────────

SECTIONS = {
    "papers": seed_papers,
    "manuscript": seed_manuscript,
    "diagrams": seed_diagrams,
    "drawio": seed_drawio,
    "compile": seed_compile,
    "comments": seed_comments,
    "suggestions": seed_suggestions,
    "claims": seed_claims,
    "claims_rich": seed_claims_rich,
    "groups": seed_groups,
    "sources": seed_sources,
    "share": seed_share_links,
    "tokens": seed_tokens,
    "git": seed_git_push,
    "chat": seed_chat,
    "others": seed_other_projects,
}
# Later features plug in here as further sections (e.g. "track-changes"): a function taking Ctx, added
# to SECTIONS in the order it needs.


def reset(ctx: Ctx) -> None:
    for title, client in ((DEMO_TITLE, ctx.admin), (ARCHIVED_TITLE, ctx.admin)):
        project = find_project(client, title)
        if project:
            client.delete(f"/api/projects/{project['id']}")
            log(f"deleted {title}")
    try:
        alice = login(ctx.args.base, "alice", ctx.args.user_password)
        project = find_project(alice, SMALL_TITLE)
        if project:
            alice.delete(f"/api/projects/{project['id']}")
            log(f"deleted {SMALL_TITLE}")
    except ApiError:
        pass


def finish(ctx: Ctx) -> None:
    """Revoke the temporary tokens (also leftovers of an interrupted run), compile once more, print
    the summary."""
    if ctx.pid:
        for token in ctx.admin.get(ctx.p("/tokens")):
            if token["name"] == SEED_TOKEN and not token.get("revoked_at"):
                ctx.admin.delete(ctx.p(f"/tokens/{token['id']}"))
    if ctx.tokens:
        snapshot(ctx, "after review edits")
        seed_compile(ctx)
    base = ctx.args.base.rstrip("/")
    log("\n== demo ready ==")
    log(f"project:  {base}/p/{ctx.pid}")
    names = ", ".join(u for u, _d, _r in USERS)
    log(f"users:    {ctx.args.admin_user} / (your admin password); {names} / {ctx.args.user_password}")
    for line in ctx.secrets:
        log(line)
    if ctx.report:
        log("not seeded / problems:")
        for line in ctx.report:
            log(f"  - {line}")


def parse_args(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", default="http://localhost:5173", help="app address (Vite or API)")
    ap.add_argument("--origin", default=os.environ.get("PUBLIC_BASE_URL", ""),
                    help="the app's public URL (Origin of cookie requests); "
                         "default $PUBLIC_BASE_URL, else --base")
    ap.add_argument("--admin-user", default="admin")
    ap.add_argument("--admin-password", default="admin")
    ap.add_argument("--user-password", default=DEMO_PASSWORD, help="password of alice, bob, carol")
    ap.add_argument("--cache-dir", default="~/.cache/sqa-seed-demo", help="downloaded arXiv PDFs")
    ap.add_argument("--db-url", default="", help="optional: lets the seed backdate one share link")
    ap.add_argument("--reset", action="store_true", help="delete the demo projects first")
    ap.add_argument("--only", default="", help=f"comma-separated sections: {','.join(SECTIONS)}")
    args = ap.parse_args(argv)
    args._git_token = None
    return args


def main(argv: list[str]) -> int:
    global APP_ORIGIN
    args = parse_args(argv)
    public = urllib.parse.urlsplit(args.origin or args.base)
    APP_ORIGIN = f"{public.scheme}://{public.netloc}"
    ctx = Ctx(args, login(args.base, args.admin_user, args.admin_password))
    if args.reset:
        reset(ctx)
    only = [s for s in args.only.split(",") if s]
    unknown = set(only) - set(SECTIONS)
    if unknown:
        raise SystemExit(f"unknown sections: {', '.join(sorted(unknown))}")
    seed_users(ctx)
    seed_project(ctx)
    refresh_papers(ctx)
    try:
        for name, section in SECTIONS.items():
            if not only or name in only:
                section(ctx)
    finally:
        finish(ctx)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
