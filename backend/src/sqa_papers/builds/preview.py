"""The PDF "with suggestions": the live sources with every pending suggestion applied to a copy
(``writing.suggestion_preview``), compiled in a warm directory of its own and kept in
``suggestion_previews``, never in ``project_builds`` (docs/develop/track-changes.md, "Preview PDF").

Made only when a member asks (``make``); identical inputs reuse the last result and concurrent requests
share the running compile. ``positions`` finds where the changes sit on the pages: on the first request it
compiles the same snapshot once more with position markers, like ``builds.positions`` does for a build.
No database connection is held while TeX runs.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time

from psycopg.types.json import Jsonb

from .. import blobs
from ..config import settings
from ..writing import suggestion_preview
from . import client, layout, markers, positions, service

log = logging.getLogger(__name__)

KEEP = 3              # finished previews kept per document (an open browser may still load the last one)
MARKS_PATIENCE = 20   # seconds a marks request waits for a busy compile service
MARKS_RUNNING = {"status": "running"}


def _snapshot(conn, project_id: str, main_path: str | None,
              ) -> tuple[dict, dict, suggestion_preview.Applied, str]:
    """``(project, sources with the changes, applied, key)`` of this moment."""
    project = service._project(conn, project_id, main_path)
    applied = suggestion_preview.applied(conn, project_id)
    srcs = service.sources(conn, project_id)
    for file_id, text in applied.texts.items():
        if applied.paths[file_id] in srcs:
            srcs[applied.paths[file_id]] = text.encode("utf-8")
    service._check_main(project, srcs)
    made_of = [service.source_key(project["engine"], project["main_path"], srcs), applied.changes,
               applied.skipped]
    key = hashlib.sha256(json.dumps(made_of, sort_keys=True).encode("utf-8")).hexdigest()
    return project, srcs, applied, key


def _claim(conn, project_id: str, main_path: str, key: str) -> tuple[str, dict]:
    """``reuse`` an identical preview, ``wait`` for the running one, or ``start`` a new row."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"preview:{project_id}",))
    conn.execute("UPDATE suggestion_previews SET status = 'error', finished_at = now() WHERE project_id = %s"
                 " AND status = 'running' AND started_at < now() - make_interval(secs => %s)",
                 (project_id, settings.compile_timeout + 120))
    last = conn.execute("SELECT * FROM suggestion_previews WHERE project_id = %s AND main_path = %s"
                        " ORDER BY started_at DESC LIMIT 1", (project_id, main_path)).fetchone()
    if last and last["status"] == "running":
        return "wait", last
    if last and last["key"] == key and last["status"] in service.REUSABLE:
        return "reuse", last
    return "start", conn.execute("INSERT INTO suggestion_previews (project_id, main_path, key)"
                                 " VALUES (%s, %s, %s) RETURNING *", (project_id, main_path, key)).fetchone()


def _warm(project_id: str, project: dict) -> str:
    return f"{service.warm_id(project_id, project)}-prev"


def _finish(conn, row: dict, project: dict, applied: suggestion_preview.Applied, result: dict,
            outputs: dict[str, bytes]) -> dict:
    pdf = blobs.put(outputs["output.pdf"]) if "output.pdf" in outputs else None
    synctex = blobs.put(outputs["output.synctex.gz"]) if pdf and "output.synctex.gz" in outputs else None
    diagnostics = service._diagnostics(result, outputs, project["main_path"])
    errors = [d for d in diagnostics if d["severity"] == "error"]
    detail = {"changes": applied.changes, "skipped": applied.skipped, "anchors": applied.anchors,
              "texts": applied.texts, "errors": errors[:20]}
    row = conn.execute("UPDATE suggestion_previews SET status = %s, finished_at = now(), pdf_sha256 = %s,"
                       " synctex_sha256 = %s, detail = %s WHERE id = %s RETURNING *",
                       (result["status"], pdf, synctex, Jsonb(detail), row["id"])).fetchone()
    conn.execute("DELETE FROM suggestion_previews WHERE project_id = %s AND main_path = %s AND id NOT IN"
                 " (SELECT id FROM suggestion_previews WHERE project_id = %s AND main_path = %s"
                 "  ORDER BY started_at DESC LIMIT %s)",
                 (row["project_id"], row["main_path"], row["project_id"], row["main_path"], KEEP))
    return row


def _run(conn_factory, project_id: str, row: dict, project: dict, srcs: dict[str, bytes],
         applied: suggestion_preview.Applied) -> dict:
    result, outputs = {"status": "error", "detail": "internal error"}, {}
    try:
        result, outputs = client.compile(_warm(project_id, project), project["engine"], project["main_path"],
                                         srcs, settings.compile_timeout)
    except client.CompilerError as exc:
        log.warning("suggestion preview %s: %s", project_id, exc)
        result = {"status": "error", "detail": str(exc)}
    finally:
        with conn_factory() as conn:
            row = _finish(conn, row, project, applied, result, outputs)
    return row


def make(conn_factory, project_id: str, main_path: str | None = None) -> dict:
    """The preview of this moment's text and suggestions (at most COMPILE_TIMEOUT per compile)."""
    deadline = time.monotonic() + settings.compile_timeout + 60
    while time.monotonic() < deadline:
        with conn_factory() as conn:
            project, srcs, applied, key = _snapshot(conn, project_id, main_path)
            decision, row = _claim(conn, project_id, project["main_path"], key)
        if decision == "start":
            row = _run(conn_factory, project_id, row, project, srcs, applied)
        if decision != "wait":
            return to_api(row)
        time.sleep(service.WAIT_POLL)
    raise service.BuildError(503, "another preview of this project is still running", "busy")


def get(conn, project_id: str, preview_id: str) -> dict | None:
    return conn.execute("SELECT * FROM suggestion_previews WHERE project_id = %s AND id = %s",
                        (project_id, preview_id)).fetchone()


def to_api(row: dict) -> dict:
    base = f"{settings.base_path}/api/projects/{row['project_id']}/suggestion-preview/{row['id']}"
    detail = row["detail"] or {}
    return {
        "id": str(row["id"]), "status": row["status"], "main_path": row["main_path"],
        "pdf_url": f"{base}/output.pdf" if row["pdf_sha256"] else None,
        "synctex_url": f"{base}/output.synctex.gz" if row["synctex_sha256"] else None,
        "positions_url": f"{base}/positions" if row["pdf_sha256"] else None,
        **{k: detail.get(k, [] if k in ("changes", "skipped", "errors") else {})
           for k in ("changes", "skipped", "errors", "anchors", "texts")},
    }


# ── where the changes sit on the pages ─────────────────────────────────────────────────────────


def _word_beside(text: str, at: int) -> tuple[int, int, str]:
    """The word after ``at`` on its line, else the one before it, and the side of it (``start``/``end``)
    where a deletion at ``at`` stands."""
    line_end = text.find("\n", at) if "\n" in text[at:] else len(text)
    start = at
    while start < line_end and not text[start].isalnum():
        start += 1
    if start < line_end:
        end = start
        while end < line_end and text[end].isalnum():
            end += 1
        return start, end, "start"
    end = at
    while end > 0 and not text[end - 1].isalnum() and text[end - 1] != "\n":
        end -= 1
    start = end
    while start > 0 and text[start - 1].isalnum():
        start -= 1
    return start, end, "end"


def _marked_anchors(applied: suggestion_preview.Applied) -> tuple[list[dict], dict[str, str]]:
    """The passages to find (a deletion: the word beside it), and per deletion the side it stands at."""
    out, sides = [], {}
    text_of = {c["anchor_id"]: applied.texts[c["file_id"]] for c in applied.changes}
    for anchor_id, a in applied.anchors.items():
        start, end = a["start"], a["end"]
        if start == end and anchor_id in text_of:
            start, end, sides[anchor_id] = _word_beside(text_of[anchor_id], start)
        out.append({"id": anchor_id, "path": a["path"], "start": start, "end": end})
    return sorted(out, key=lambda a: a["id"] not in text_of), sides  # the changes first (marker limit)


def _shadow(warm: str, project: dict, inst: markers.Instrumented) -> tuple[dict, dict[str, bytes]]:
    """The marker compile in the background lane; a busy service is asked again for a while."""
    deadline = time.monotonic() + MARKS_PATIENCE
    while True:
        try:
            return client.compile(f"{warm}-pos", project["engine"], project["main_path"], inst.sources,
                                  settings.compile_timeout, background=True)
        except client.Busy:
            if time.monotonic() > deadline:
                raise
            time.sleep(1)


def _find(conn_factory, project_id: str, row: dict) -> dict:
    """``{status, reason?, items}``: the page positions of the preview's anchors."""
    def none(reason: str) -> dict:
        return {"status": "unavailable", "reason": reason, "items": {}}

    if not settings.pdf_positions:
        return none(positions.OFF)
    with conn_factory() as conn:
        project, srcs, applied, key = _snapshot(conn, project_id, row["main_path"])
    if key != row["key"]:
        return none("the text or the suggestions changed since this preview")
    passages, sides = _marked_anchors(applied)
    inst = markers.instrument(srcs, row["main_path"], passages,
                              settings.pdf_positions_max_markers)
    if not inst.placed:
        return none("no safe place for a marker")
    result, outputs = _shadow(_warm(project_id, project), project, inst)
    if "output.pdf" not in outputs or "output.sqapos" not in outputs:
        return none(f"the position build ended {result.get('status')} without positions")
    real = blobs.path_for(row["pdf_sha256"]).read_bytes()
    if reason := layout.difference(real, outputs["output.pdf"]):
        return none(f"the layout differs: {reason}")
    records = markers.parse_records(outputs["output.sqapos"])
    found = positions.assemble(inst, records, layout.page_heights(real))
    items = {k: dict.fromkeys(("start", "end"), v[sides[k]]) if k in sides else v
             for k, v in found["items"].items()}
    return {"status": "ready", "items": items}


def _claim_marks(conn, row: dict) -> tuple[bool, dict | None]:
    """``(mine, answer)``: this request looks for the positions, or the stored answer (None: wait)."""
    now = conn.execute("SELECT positions FROM suggestion_previews WHERE id = %s FOR UPDATE",
                       (row["id"],)).fetchone()
    if now is None:
        return False, {"status": "unavailable", "reason": "a newer preview replaced this one", "items": {}}
    if now["positions"] is None:
        conn.execute("UPDATE suggestion_previews SET positions = %s WHERE id = %s",
                     (Jsonb(MARKS_RUNNING), row["id"]))
        return True, None
    return False, None if now["positions"] == MARKS_RUNNING else now["positions"]


def positions_of(conn_factory, project_id: str, row: dict) -> dict:
    """Where the preview's anchors sit (``items`` by anchor id), found on the first request."""
    deadline = time.monotonic() + settings.compile_timeout + 60
    while time.monotonic() < deadline:
        with conn_factory() as conn:
            mine, answer = _claim_marks(conn, row)
        if mine:
            answer = None
            try:
                answer = _find(conn_factory, project_id, row)
            except (client.CompilerError, service.BuildError) as exc:
                log.info("positions of suggestion preview %s: %s", row["id"], exc)
            finally:  # nothing found because the service was busy or down: the next request tries again
                with conn_factory() as conn:
                    conn.execute("UPDATE suggestion_previews SET positions = %s WHERE id = %s",
                                 (Jsonb(answer) if answer else None, row["id"]))
            answer = answer or {"status": "unavailable", "reason": "the compile service is busy", "items": {}}
        if answer:
            return {**answer, "sentences": []}
        time.sleep(service.WAIT_POLL)
    return {"status": "unavailable", "reason": "still running", "items": {}, "sentences": []}
