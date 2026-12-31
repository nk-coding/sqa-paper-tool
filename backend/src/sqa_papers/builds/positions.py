"""Position builds: exact PDF positions of anchored passages and source lines, per build.

SyncTeX knows source lines, not characters, and files a macro argument's text under its closing line;
word matching in the text layer fails on generated text. So after every build with a PDF the worker
compiles the same source snapshot once more as a **shadow build** whose copy of the sources carries
invisible markers (``markers``) and keeps the positions when the shadow PDF's layout equals the real
one (``layout``). The PDF the user sees and downloads is always the real one.

- **Queue.** ``initial`` gives a new build with a PDF ``positions_status = pending`` (or
  ``unavailable`` when ``PDF_POSITIONS=false``). One thread per worker process (``start``) claims
  the oldest pending build that finished at least ``DEBOUNCE`` seconds ago while no build and no
  position build of its project runs; a pending build of a target with a newer build that has a PDF
  is ``unavailable`` (superseded) instead.
- **Snapshot.** The live sources must still have the build's source key, else the build is
  ``unavailable`` (the newer sources get their own build and position build). Anchors are resolved
  against the same live text in the same transaction.
- **Compile** in the compile service's warm directory ``<warm id>-pos`` (aux files never mix with
  the real build's) as a background job: the service runs it only with a slot to spare, niced, and
  declines otherwise (``client.Busy``: pending again, retried after ``DEBOUNCE``). Same sandbox,
  limits and ``COMPILE_TIMEOUT``; at most ``PDF_POSITIONS_MAX_MARKERS`` markers.
- **Store** the positions as a JSON blob (``positions_sha256``): ``items`` by anchor id with
  ``start``/``end`` and ``sentences`` (``path, line, col, side, edge``) with ``pos = {page, x, y,
  h}`` in PDF points, top-left origin (``y`` the baseline, ``h`` the baselineskip there). A
  ``positions`` project event announces every final state.
- **Refresh.** Comments, claims and suggestions made after the position build are not in it, and
  compiling unchanged sources reuses the build. So a reused build whose positions do not know every
  anchor of the project (``anchors`` in the blob) is queued again (``refresh``). Its positions stay
  in use (``ready``) until the new ones are stored, and also when that attempt fails.
"""

from __future__ import annotations

import json
import logging
import threading

from .. import blobs, db
from ..config import settings
from . import client, layout, markers

log = logging.getLogger(__name__)

DEBOUNCE = 5.0               # seconds after a build (or a declined attempt) before its position build
POLL = 2.0                   # seconds between looks for pending position builds
SP_PER_BP = 65781.76         # TeX scaled points per PDF point
PT_PER_BP = 72.27 / 72       # TeX points per PDF point
OFF = "switched off (PDF_POSITIONS=false)"

_CLAIM_SQL = """
UPDATE project_builds b SET positions_status = 'running', positions_at = now()
WHERE b.id = (
    SELECT c.id FROM project_builds c
    WHERE c.positions_status = 'pending'
      AND c.positions_at <= now() - make_interval(secs => %(debounce)s)
      AND NOT EXISTS (SELECT 1 FROM project_builds r WHERE r.project_id = c.project_id
                      AND (r.status = 'running' OR r.positions_status = 'running'))
    ORDER BY c.positions_at LIMIT 1 FOR UPDATE SKIP LOCKED)
RETURNING b.id, b.project_id, b.number, b.engine, b.main_path, b.source_sha256, b.pdf_sha256,
          b.positions_sha256
"""

_SUPERSEDED_SQL = """
UPDATE project_builds b SET positions_at = now(),
       positions_status = CASE WHEN positions_sha256 IS NULL THEN 'unavailable' ELSE 'ready' END,
       positions_reason = CASE WHEN positions_sha256 IS NULL
                               THEN 'superseded by a newer build of this document' END
WHERE b.positions_status = 'pending' AND EXISTS (
    SELECT 1 FROM project_builds n WHERE n.project_id = b.project_id AND n.main_path = b.main_path
    AND n.number > b.number AND n.pdf_sha256 IS NOT NULL)
RETURNING b.project_id, b.number, b.main_path, b.positions_status
"""

_INTERRUPTED_SQL = """
UPDATE project_builds SET positions_at = now(),
       positions_status = CASE WHEN positions_sha256 IS NULL THEN 'unavailable' ELSE 'ready' END,
       positions_reason = CASE WHEN positions_sha256 IS NULL
                               THEN 'interrupted (the worker stopped during the position build)' END
WHERE positions_status = 'running' AND positions_at < now() - make_interval(secs => %s)
RETURNING project_id, number, main_path, positions_status
"""


def initial(has_pdf: bool) -> tuple[str | None, str | None]:
    """``(positions_status, positions_reason)`` of a build that just finished."""
    if not has_pdf:
        return None, None
    return ("pending", None) if settings.pdf_positions else ("unavailable", OFF)


def refresh(conn, build: dict) -> None:
    """Queue a reused build's position build again if its positions lack an anchor of the project."""
    sha = build.get("positions_sha256")
    if build.get("positions_status") != "ready" or not settings.pdf_positions:
        return
    if not sha or not blobs.exists(sha):
        return
    data = json.loads(blobs.path_for(sha).read_bytes())
    known = set(data.get("anchors", data.get("items", {})))  # blobs from before the refresh list no anchors
    rows = conn.execute("SELECT id FROM anchors WHERE project_id = %s",
                        (str(build["project_id"]),)).fetchall()
    if all(str(r["id"]) in known for r in rows):
        return
    conn.execute("UPDATE project_builds SET positions_status = 'pending', positions_at = now()"
                 " WHERE id = %s AND positions_status = 'ready'", (build["id"],))


def _publish(conn, project_id, number: int, main_path: str, status: str) -> None:
    from ..projects import events

    events.publish(conn, str(project_id), "positions",
                   {"number": number, "main_path": main_path, "status": api_status(status)})


def _settle(build: dict, status: str, reason: str | None = None, sha: str | None = None) -> None:
    if status == "unavailable" and build.get("positions_sha256"):
        log.info("positions of build %s/%s not refreshed: %s", build["project_id"], build["number"], reason)
        status, reason = "ready", None  # the ones it had stay valid
    with db.connection() as conn:
        conn.execute("UPDATE project_builds SET positions_status = %s, positions_reason = %s,"
                     " positions_sha256 = coalesce(%s, positions_sha256), positions_at = now() WHERE id = %s",
                     (status, reason, sha, build["id"]))
        if status != "pending":
            _publish(conn, build["project_id"], build["number"], build["main_path"], status)
    if status == "unavailable":
        log.info("positions of build %s/%s unavailable: %s", build["project_id"], build["number"], reason)


def _project_off(conn, project_id) -> bool:
    row = conn.execute("SELECT settings FROM projects WHERE id = %s", (str(project_id),)).fetchone()
    return bool(row) and (row["settings"] or {}).get("pdf_positions") is False


def _anchors(conn, project_id: str) -> tuple[list[dict], list[str]]:
    """The anchors with a place in the sources, and the ids of all (``refresh`` compares them)."""
    from .. import anchors

    resolved = anchors.resolve_many(conn, str(project_id))
    placed = [a for a in resolved.values()
              if a["state"] != "orphaned" and a["path"] and a["start"] is not None]
    return placed, [str(i) for i in resolved]


def _snapshot(build: dict) -> tuple[dict[str, bytes], list[dict], list[str]] | str:
    """The build's sources and anchors, or why there is no such snapshot any more."""
    from . import service

    with db.connection() as conn:
        if _project_off(conn, build["project_id"]):
            return "switched off for this project"
        try:
            srcs = service.sources(conn, str(build["project_id"]))
        except service.BuildError as exc:
            return exc.detail
        if service.source_key(build["engine"], build["main_path"], srcs) != build["source_sha256"]:
            return "the sources changed since this build (a newer build follows)"
        return srcs, *_anchors(conn, str(build["project_id"]))


def _pos(record: tuple[int, int, int, float], heights: list[float]) -> dict | None:
    page, x, y, h = record
    if not 1 <= page <= len(heights):
        return None
    return {"page": page, "x": round(x / SP_PER_BP, 2), "y": round(heights[page - 1] - y / SP_PER_BP, 2),
            "h": round(h / PT_PER_BP, 2)}


def assemble(inst: markers.Instrumented, records: dict, heights: list[float]) -> dict:
    """The stored positions: items with both ends recorded, sentences sorted by place."""
    items: dict[str, dict] = {}
    sentences: list[dict] = []
    for n, roles in inst.roles.items():
        pos = _pos(records[n], heights) if n in records else None
        if pos is None:
            continue
        for role in roles:
            if role[0] == "item":
                items.setdefault(role[1], {})[role[2]] = pos
            else:
                _, path, line, col, side, edge = role
                sentences.append({"path": path, "line": line, "col": col, "side": side, "edge": edge,
                                  "pos": pos})
    sentences.sort(key=lambda s: (s["path"], s["line"], s["col"], s["side"] != "start"))
    return {"items": {k: v for k, v in items.items() if "start" in v and "end" in v}, "sentences": sentences,
            "markers": {"requested": inst.requested, "placed": inst.placed, "recorded": len(records)}}


def _compile(build: dict, inst: markers.Instrumented) -> tuple[dict, dict[str, bytes]]:
    from . import service

    project = {"main_path": build["main_path"], "target": True}
    warm = f"{service.warm_id(str(build['project_id']), project)}-pos"
    return client.compile(warm, build["engine"], build["main_path"], inst.sources, settings.compile_timeout,
                          background=True)


def _outcome(build: dict, inst: markers.Instrumented, result: dict, outputs: dict[str, bytes],
             known: list[str]) -> tuple:
    """``("ready", None, sha)`` or ``("unavailable", reason, None)`` for a finished shadow compile."""
    if result.get("status") not in ("success", "failed") or "output.pdf" not in outputs:
        return "unavailable", f"the position build ended {result.get('status')} without a PDF", None
    if "output.sqapos" not in outputs:
        return "unavailable", "the compile service returned no position records (update it)", None
    real = blobs.path_for(build["pdf_sha256"]).read_bytes()
    reason = layout.difference(real, outputs["output.pdf"])
    if reason:
        return "unavailable", f"the layout differs from the real build: {reason}", None
    data = assemble(inst, markers.parse_records(outputs["output.sqapos"]), layout.page_heights(real))
    data["anchors"] = known
    return "ready", None, blobs.put(json.dumps(data, separators=(",", ":")).encode("utf-8"))


def run(build: dict) -> str:
    """Make the positions of a claimed build; returns the final status (``pending`` = retry later)."""
    snap = _snapshot(build)
    if isinstance(snap, str):
        _settle(build, "unavailable", snap)
        return "unavailable"
    srcs, anchors, known = snap
    inst = markers.instrument(srcs, build["main_path"], anchors, settings.pdf_positions_max_markers)
    if not inst.placed:
        _settle(build, "unavailable", "no safe place for a marker (no document body?)")
        return "unavailable"
    try:
        result, outputs = _compile(build, inst)
    except client.Busy:
        _settle(build, "pending")
        return "pending"
    except client.CompilerError as exc:
        _settle(build, "unavailable", f"compile service: {exc}"[:500])
        return "unavailable"
    status, reason, sha = _outcome(build, inst, result, outputs, known)
    _settle(build, status, reason, sha)
    return status


def _housekeeping() -> None:
    with db.connection() as conn:
        rows = conn.execute(_SUPERSEDED_SQL).fetchall()
        rows += conn.execute(_INTERRUPTED_SQL, (settings.compile_timeout + 120,)).fetchall()
        for r in rows:
            _publish(conn, r["project_id"], r["number"], r["main_path"], r["positions_status"])


def claim() -> dict | None:
    """Take one due pending build (status ``running``), or None."""
    _housekeeping()
    with db.connection() as conn:
        return conn.execute(_CLAIM_SQL, {"debounce": DEBOUNCE}).fetchone()


def run_due() -> int:
    """Claim and run due position builds until none is due or the compile service declines one (it is
    busy: look again after ``POLL``); returns how many reached a final state."""
    done = 0
    while (build := claim()) is not None:
        try:
            status = run(build)
        except Exception as exc:  # noqa: BLE001 - one broken build must not stop the queue
            log.exception("position build %s/%s failed", build["project_id"], build["number"])
            _settle(build, "unavailable", f"internal error: {type(exc).__name__}")
            status = "unavailable"
        if status == "pending":
            break
        done += 1
    return done


def _loop(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            run_due()
        except Exception:  # noqa: BLE001 - a DB or compiler hiccup must not end the loop
            log.exception("position build loop failed")
        stop.wait(POLL)


_thread: threading.Thread | None = None
_thread_lock = threading.Lock()


def start(stop: threading.Event | None = None) -> threading.Thread:
    """Start the position-build thread once per process."""
    global _thread
    with _thread_lock:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_loop, args=(stop or threading.Event(),), name="positions",
                                       daemon=True)
            _thread.start()
        return _thread


def api_status(status: str | None) -> str:
    return {"ready": "ready", "pending": "pending", "running": "pending"}.get(status or "", "unavailable")


def row_status(row: dict) -> str:
    """A build's status as the API says it: positions being refreshed are still ``ready``."""
    if row.get("positions_sha256") and row.get("positions_status") in ("pending", "running"):
        return "ready"
    return api_status(row.get("positions_status"))


def to_api(row: dict) -> dict:
    """``GET …/builds/{n}/positions``: ``{status, reason?, items, sentences}``."""
    status = row_status(row)
    out: dict = {"status": status, "items": {}, "sentences": []}
    if status == "unavailable":
        out["reason"] = row.get("positions_reason") or (
            "this build has no PDF" if not row.get("pdf_sha256") else "not recorded for this build")
    elif status == "ready":
        sha = row.get("positions_sha256")
        if not sha or not blobs.exists(sha):
            return {**out, "status": "unavailable", "reason": "the stored positions are missing"}
        data = json.loads(blobs.path_for(sha).read_bytes())
        out.update(items=data.get("items", {}), sentences=data.get("sentences", []))
    return out
