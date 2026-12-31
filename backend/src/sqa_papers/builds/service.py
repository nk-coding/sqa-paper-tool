"""Builds: materialise the live sources, compile them in the compile service, keep the artifacts.

One ``project_builds`` row per compile with an incrementing ``number`` per project. PDF, SyncTeX
(project-relative paths) and the log (main ``.log`` + ``.blg`` + latexmk output) are blobs; the
parsed diagnostics and their counts live on the row. A ``build`` project event is published when a
build starts and when it ends. No database connection is held while TeX runs.

Compiles are cheap to ask for (viewers, view links and ``projects:read`` tokens may), so they are
deduplicated per project under the ``builds:<project>`` advisory lock:

- the source key (SHA-256 over engine, main file and the manifest of the materialised sources) is
  stored on the row (``source_sha256``, not part of the API); if the newest build finished with
  the same key as ``success``/``failed``, it is returned without compiling;
- a build with a PDF but without citation labels (from before migration 041) is not reused;
- while a build of the project runs, further requests wait for it: viewer-level callers get that
  build, editors get it if the key matches and otherwise compile again once it is done;
- below editor, a new build starts at most every ``VIEWER_MIN_INTERVAL`` seconds per project (429);
- a share link starts at most ``hourly_limits.LINK_COMPILES_PER_HOUR`` new builds an hour, shared by
  all its holders (ADR 3 §10; 429 ``link_quota_exceeded``); reused and awaited builds are free.

**Compile targets.** A build compiles the project's main file or another root document (a ``.tex``
file with ``\\documentclass``, ``main_path`` of ``compile``). Reuse and waiting are per target (the
source key includes the main file); the lock and the viewer cooldown stay per project. Each target
other than the project main compiles in its own warm directory of the compile service
(``<project>-<hash of the path>``), so the aux files of two documents never mix.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager

from psycopg.types.json import Jsonb

from .. import blobs, hourly_limits
from ..config import settings
from ..projects import paths
from . import cite_labels, client, logparse, positions

log = logging.getLogger(__name__)

ConnFactory = Callable[[], AbstractContextManager]
_COLUMNS = """id, project_id, number, status, engine, main_path, started_by, started_at, finished_at,
              duration_ms, pdf_sha256, synctex_sha256, log_sha256, diagnostics, counts, source_sha256,
              positions_status, positions_reason, positions_sha256,
              (pdf_sha256 IS NOT NULL AND cite_labels IS NULL) AS unlabelled"""
REUSABLE = ("success", "failed")   # deterministic outcomes; error/timeout builds are retried
VIEWER_MIN_INTERVAL = 10           # seconds between builds started below editor role, per project
WAIT_POLL = 0.5                    # seconds between checks while waiting for a running build
_ROOT_RE = re.compile(rb"^[^%\n]*\\documentclass\b", re.MULTILINE)


class BuildError(Exception):
    """A build cannot start (``status`` is the HTTP status the route answers with)."""

    def __init__(self, status: int, detail: str, code: str, retry_after: int | None = None):
        super().__init__(detail)
        self.status, self.detail, self.code, self.retry_after = status, detail, code, retry_after


def _public_counts(row: dict) -> dict:
    return {k: v for k, v in (row["counts"] or {}).items() if not k.startswith("_")}


def source_key(engine: str, main_path: str, srcs: dict[str, bytes]) -> str:
    """What a build depends on: engine, main file and every source file's hash."""
    payload = json.dumps({"engine": engine, "main": main_path, "manifest": client.manifest_of(srcs)},
                         sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def to_api(row: dict, with_diagnostics: bool = True) -> dict:
    base = f"{settings.base_path}/api/projects/{row['project_id']}/builds/{row['number']}"
    out = {
        "id": str(row["id"]), "number": row["number"], "status": row["status"], "engine": row["engine"],
        "main_path": row["main_path"], "started_at": row["started_at"], "finished_at": row["finished_at"],
        "duration_ms": row["duration_ms"], "counts": _public_counts(row),
        "pdf_url": f"{base}/output.pdf" if row["pdf_sha256"] else None,
        "synctex_url": f"{base}/output.synctex.gz" if row["synctex_sha256"] else None,
        "log_url": f"{base}/log" if row["log_sha256"] else None,
        # exact PDF positions from the position build (builds/positions.py): ready | pending | unavailable
        "positions": positions.row_status(row) if row.get("positions_status") else None,
        "positions_url": f"{base}/positions" if row.get("positions_status") else None,
    }
    if with_diagnostics:
        out["diagnostics"] = row["diagnostics"] or []
    return out


def _project(conn, project_id: str, main_path: str | None = None) -> dict:
    """The project row; ``main_path`` (a compile target) replaces the project's main file."""
    row = conn.execute("SELECT id, main_path, engine FROM projects WHERE id = %s",
                       (str(project_id),)).fetchone()
    if not row:
        raise BuildError(404, "no such project", "not_found")
    if main_path and main_path != row["main_path"]:
        try:
            target = paths.normalise(main_path)
        except paths.Invalid as exc:
            raise BuildError(422, f"invalid compile target: {exc}", "invalid_main_file") from exc
        if not target.endswith(".tex"):
            raise BuildError(422, "a compile target must be a .tex file", "invalid_main_file")
        row = {**row, "main_path": target, "target": True}
    return row


def is_root(data: bytes) -> bool:
    """A root document: a ``\\documentclass`` outside a comment."""
    return bool(_ROOT_RE.search(data))


def targets(conn, project_id: str) -> list[dict]:
    """``[{path, main}]``: the project's main file and every other ``.tex`` root document."""
    from ..projects import store

    main = _project(conn, project_id)["main_path"]
    out = [{"path": main, "main": True}]
    for row in store.list_files(conn, str(project_id)):
        if row["kind"] == "text" and row["path"].endswith(".tex") and row["path"] != main \
                and _compilable(row["path"]) and is_root(store.read_raw(conn, row)):
            out.append({"path": row["path"], "main": False})
    return out


def _compilable(path: str) -> bool:
    """The compile service reserves ``sqa-out/`` (build output) and ``.sqa*`` names (metadata) and
    refuses option-like ``-`` segments (rejected for new files; older ones are left out)."""
    parts = path.split("/")
    return parts[0] != "sqa-out" and not any(p.startswith((".sqa", "-")) for p in parts)


def _check_main(project: dict, srcs: dict[str, bytes]) -> None:
    main = project["main_path"]
    if not paths.is_safe_main(main) or main.split("/")[0] == "sqa-out":
        raise BuildError(422, f"the main file name {main!r} cannot be compiled: use letters, digits, "
                         "'_', '.', '+', '-' and inner spaces only", "invalid_main_file")
    if main not in srcs:
        raise BuildError(422, f"the main file {main} does not exist", "no_main_file")
    if project.get("target") and not is_root(srcs[main]):
        raise BuildError(422, f"{main} is not a root document (no \\documentclass)", "not_a_root_document")


def sources(conn, project_id: str) -> dict[str, bytes]:
    """``{path: bytes}`` of every file (folders skipped); refuses projects over the size cap."""
    from ..projects import materialize  # stream A; imported lazily

    out = {f["path"]: f["data"] for f in materialize.files(conn, project_id)
           if f["kind"] != "folder" and _compilable(f["path"])}
    total = sum(len(d) for d in out.values())
    if total > settings.compile_max_project_mb * 1024 * 1024:
        raise BuildError(413, f"the project is larger than {settings.compile_max_project_mb} MB",
                         "too_large")
    return out


def _publish(conn, project_id: str, row: dict) -> None:
    try:
        from ..projects import events
    except ImportError:  # pragma: no cover - stream A not installed
        return
    events.publish(conn, str(project_id), "build", {
        "number": row["number"], "status": row["status"], "counts": _public_counts(row),
        "id": str(row["id"]), "main_path": row["main_path"],
    })


def _latest_locked(conn, project_id: str, main_path: str) -> dict | None:
    """Newest build of the target under the per-project lock (stale ``running`` rows are closed
    first); ``recent``: any build of the project started within ``VIEWER_MIN_INTERVAL``."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"builds:{project_id}",))
    conn.execute(
        """UPDATE project_builds SET status = 'error', finished_at = now()
           WHERE project_id = %s AND status = 'running' AND started_at < now() - make_interval(secs => %s)""",
        (str(project_id), settings.compile_timeout + 120),
    )
    return conn.execute(
        f"""SELECT {_COLUMNS}, EXISTS (SELECT 1 FROM project_builds r WHERE r.project_id = b.project_id
                   AND r.started_at > now() - make_interval(secs => %s)) AS recent
            FROM project_builds b WHERE project_id = %s AND main_path = %s
            ORDER BY number DESC LIMIT 1""",
        (VIEWER_MIN_INTERVAL, str(project_id), main_path),
    ).fetchone()


def _claim(conn, project_id: str, project: dict, key: str, limited: bool,
           user_id: str | None, link_id: str | None = None) -> tuple[str, dict]:
    """``("reuse"|"wait"|"start", row)``: reuse an identical finished build, wait for a running
    one, or insert the ``running`` row of a new build (429 for viewers within the interval)."""
    last = _latest_locked(conn, project_id, project["main_path"])
    if last and last["status"] == "running":
        return "wait", last
    if last and last["status"] in REUSABLE and last["source_sha256"] == key \
            and not last["unlabelled"]:
        return "reuse", last
    recent = last["recent"] if last else _any_recent(conn, project_id)
    if limited and recent:
        raise BuildError(429, f"this project was compiled less than {VIEWER_MIN_INTERVAL} s ago; "
                         "try again shortly", "rate_limited", retry_after=VIEWER_MIN_INTERVAL)
    if link_id:
        _take_link_compile(conn, link_id)
    return "start", conn.execute(
        f"""INSERT INTO project_builds (project_id, number, status, engine, main_path, started_by,
                                        source_sha256)
            VALUES (%s, (SELECT coalesce(max(number), 0) + 1 FROM project_builds WHERE project_id = %s),
                    'running', %s, %s, %s, %s)
            RETURNING {_COLUMNS}""",
        (str(project_id), str(project_id), project["engine"], project["main_path"], user_id, key),
    ).fetchone()


def _take_link_compile(conn, link_id: str) -> None:
    try:
        hourly_limits.take_link(conn, hourly_limits.LINK_COMPILE, link_id,
                                hourly_limits.LINK_COMPILES_PER_HOUR, "compiles")
    except hourly_limits.LimitExceeded as exc:
        raise BuildError(429, exc.detail, exc.code, retry_after=exc.retry_after) from exc


def _any_recent(conn, project_id: str) -> bool:
    return conn.execute(
        "SELECT EXISTS (SELECT 1 FROM project_builds WHERE project_id = %s"
        " AND started_at > now() - make_interval(secs => %s)) AS recent",
        (str(project_id), VIEWER_MIN_INTERVAL),
    ).fetchone()["recent"]


def _log_text(result: dict, outputs: dict[str, bytes]) -> str:
    parts = [outputs.get("output.log", b"").decode("utf-8", "replace")]
    if "output.blg" in outputs:
        parts.append("===== output.blg =====\n" + outputs["output.blg"].decode("utf-8", "replace"))
    if result.get("latexmk_output"):
        parts.append("===== latexmk =====\n" + result["latexmk_output"])
    return "\n\n".join(p for p in parts if p)


def _diagnostics(result: dict, outputs: dict[str, bytes], main_path: str) -> list[dict]:
    log_text = outputs.get("output.log", b"").decode("utf-8", "replace")
    blg = outputs.get("output.blg", b"").decode("utf-8", "replace") or None
    diags = logparse.parse(log_text, blg, main_path)
    if result["status"] == "timeout":
        diags.insert(0, _diag(f"Compilation stopped after {settings.compile_timeout} s (timeout)."))
    elif result["status"] == "error":
        diags.insert(0, _diag(result.get("detail") or "The compile service failed."))
    elif result["status"] == "failed" and not any(d["severity"] == "error" for d in diags):
        tail = (result.get("latexmk_output") or "").strip().splitlines()[-6:]
        diags.insert(0, _diag("Compilation failed.", "\n".join(tail) or None))
    return diags


def _diag(message: str, raw: str | None = None) -> dict:
    out = {"severity": "error", "file": None, "line": None, "message": message, "source": "latex"}
    if raw:
        out["raw"] = raw
    return out


def _finish(conn, row: dict, result: dict, outputs: dict[str, bytes], main_path: str,
            labels: dict[str, str]) -> dict:
    diags = _diagnostics(result, outputs, main_path)
    counts = logparse.counts(diags)
    pdf = blobs.put(outputs["output.pdf"]) if "output.pdf" in outputs else None
    synctex = blobs.put(outputs["output.synctex.gz"]) if pdf and "output.synctex.gz" in outputs else None
    log_text = _log_text(result, outputs)
    log_sha = blobs.put(log_text.encode("utf-8")) if log_text else None
    pos_status, pos_reason = positions.initial(pdf is not None)
    return conn.execute(
        f"""UPDATE project_builds SET status = %s, finished_at = now(), duration_ms = %s,
                   pdf_sha256 = %s, synctex_sha256 = %s, log_sha256 = %s, diagnostics = %s, counts = %s,
                   positions_status = %s, positions_reason = %s, positions_at = now(), cite_labels = %s
            WHERE id = %s RETURNING {_COLUMNS}""",
        (result["status"], result.get("duration_ms"), pdf, synctex, log_sha, Jsonb(diags),
         Jsonb(counts), pos_status, pos_reason, Jsonb(labels), row["id"]),
    ).fetchone()


def warm_id(project_id: str, project: dict) -> str:
    """The compile service's directory: the project's own for its main file, one per other target."""
    if not project.get("target"):
        return str(project_id)
    return f"{project_id}-{hashlib.sha256(project['main_path'].encode('utf-8')).hexdigest()[:12]}"


def _run(project_id: str, project: dict, srcs: dict[str, bytes]) -> tuple[dict, dict[str, bytes]]:
    try:
        return client.compile(warm_id(project_id, project), project["engine"], project["main_path"], srcs,
                              settings.compile_timeout)
    except client.CompilerError as exc:
        log.warning("compile %s: %s", project_id, exc)
        return {"status": "error", "detail": str(exc), "duration_ms": None}, {}


def _limited(viewer) -> bool:
    """Viewer-level callers (view links, ``projects:read`` tokens, viewers, commenters)."""
    can = getattr(viewer, "can", None)
    return not (callable(can) and can("editor"))


def _decide(conn_factory: ConnFactory, project_id: str, user_id: str | None, limited: bool,
            main_path: str | None, link_id: str | None = None) -> tuple[str, dict, dict[str, bytes], dict]:
    from . import auto

    with conn_factory() as conn:
        project = _project(conn, project_id, main_path)
        srcs = sources(conn, project_id)
        _check_main(project, srcs)
        key = source_key(project["engine"], project["main_path"], srcs)
        auto.requested(conn, project_id, project["main_path"])
        decision, row = _claim(conn, project_id, project, key, limited, user_id, link_id)
        if decision == "start":
            _publish(conn, project_id, row)
        elif decision == "reuse":
            positions.refresh(conn, row)  # comments made since then get their place in the PDF
    return decision, project, srcs, row


def _wait_for(conn_factory: ConnFactory, build_id, deadline: float) -> dict:
    """Poll until build ``build_id`` is no longer running."""
    while time.monotonic() < deadline:
        with conn_factory() as conn:
            row = conn.execute(f"SELECT {_COLUMNS} FROM project_builds WHERE id = %s",
                               (build_id,)).fetchone()
        if row is None or row["status"] != "running":
            return row
        time.sleep(WAIT_POLL)
    raise BuildError(503, "another build of this project is still running", "busy")


def _execute(conn_factory: ConnFactory, project_id: str, project: dict, srcs: dict[str, bytes],
             row: dict) -> dict:
    result, outputs = {"status": "error", "detail": "internal error", "duration_ms": None}, {}
    try:
        result, outputs = _run(project_id, project, srcs)
    finally:
        labels = cite_labels.of_build(outputs)  # reads the PDF: before a connection is taken
        with conn_factory() as conn:
            row = _finish(conn, row, result, outputs, project["main_path"], labels)
            _publish(conn, project_id, row)
    return row


def compile(conn_factory: ConnFactory, project_id: str, viewer,  # noqa: A001 - contract name
            main_path: str | None = None) -> dict:
    """Compile the live state of the project (≤ COMPILE_TIMEOUT) for its main file or the root
    document ``main_path`` and return the Build, or the target's newest build when it was made from
    identical sources (see the module docstring)."""
    user = getattr(viewer, "user", None)
    limited = _limited(viewer)
    deadline = time.monotonic() + settings.compile_timeout + 60
    while True:
        decision, project, srcs, row = _decide(conn_factory, project_id, user.id if user else None,
                                               limited, main_path, getattr(viewer, "share_link_id", None))
        if decision == "reuse":
            return to_api(row)
        if decision == "start":
            return to_api(_execute(conn_factory, project_id, project, srcs, row))
        finished = _wait_for(conn_factory, row["id"], deadline)
        if limited and finished is not None:
            return to_api(finished)


def start(conn_factory: ConnFactory, project_id: str, viewer, main_path: str | None = None) -> dict:
    """Like ``compile`` but returns at once (external agents poll ``get``): the reused build, the
    running build of the target, or the new ``running`` build, compiled in a background thread. A
    running build made from other sources is returned as it is; ask again once it has finished."""
    user = getattr(viewer, "user", None)
    link_id = getattr(viewer, "share_link_id", None)
    decision, project, srcs, row = _decide(conn_factory, project_id, user.id if user else None,
                                           _limited(viewer), main_path, link_id)
    if decision == "start":
        threading.Thread(target=_execute, args=(conn_factory, project_id, project, srcs, row),
                         name=f"build-{project_id}", daemon=True).start()
    return to_api(row)


def latest(conn, project_id: str) -> dict | None:
    """The newest build of the project's main file (with diagnostics) or None."""
    row = conn.execute(
        f"""SELECT {_COLUMNS} FROM project_builds b WHERE project_id = %s
            AND main_path = (SELECT main_path FROM projects WHERE id = b.project_id)
            ORDER BY number DESC LIMIT 1""",
        (str(project_id),),
    ).fetchone()
    return to_api(row) if row else None


def get(conn, project_id: str, number: int | str, main_path: str | None = None) -> dict | None:
    """Raw row of build ``number`` (``"latest"`` for the newest, of the target ``main_path`` if given)."""
    if number == "latest" and main_path:
        sql, args = "AND main_path = %s ORDER BY number DESC LIMIT 1", (str(project_id), main_path)
    elif number == "latest":
        sql, args = "ORDER BY number DESC LIMIT 1", (str(project_id),)
    else:
        sql, args = "AND number = %s", (str(project_id), int(number))
    return conn.execute(f"SELECT {_COLUMNS} FROM project_builds WHERE project_id = %s {sql}",
                        args).fetchone()


def list_builds(conn, project_id: str, limit: int = 20, main_path: str | None = None) -> list[dict]:
    """Newest first; ``main_path``: only the builds of that compile target."""
    where, args = ("AND main_path = %s", (main_path,)) if main_path else ("", ())
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM project_builds WHERE project_id = %s {where} ORDER BY number DESC LIMIT %s",
        (str(project_id), *args, max(1, min(limit, 200))),
    ).fetchall()
    return [to_api(r, with_diagnostics=False) for r in rows]


_wordcounts: dict[str, tuple[str, dict]] = {}   # project → (source key, counts), this process
_wordcounts_guard = threading.Lock()
_WORDCOUNT_CACHE = 256


def wordcount(conn_factory: ConnFactory, project_id: str, main_path: str | None = None) -> dict:
    """texcount over the live sources (the main file or compile target ``main_path`` and everything it
    \\input/\\includes); unchanged sources answer from a per-process cache instead of running texcount
    again."""
    with conn_factory() as conn:
        project = _project(conn, project_id, main_path)
        srcs = sources(conn, project_id)
    _check_main(project, srcs)
    key = source_key("texcount", project["main_path"], srcs)
    cache_key = f"{project_id}:{project['main_path']}"
    cached = _wordcounts.get(cache_key)
    if cached and cached[0] == key:
        return cached[1]
    try:
        counts = client.wordcount(warm_id(project_id, project), project["main_path"], srcs)
    except client.CompilerError as exc:
        raise BuildError(503, str(exc), "compiler_unavailable") from exc
    if "error" in counts:
        raise BuildError(502, f"texcount failed: {counts['error'][:300]}", "wordcount_failed")
    with _wordcounts_guard:
        if len(_wordcounts) >= _WORDCOUNT_CACHE:
            _wordcounts.pop(next(iter(_wordcounts)))
        _wordcounts[cache_key] = (key, counts)
    return counts
