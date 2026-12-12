"""Automatic builds: the server compiles a project after its sources change, without a browser.

Writers of compilable sources (``ydocs.store.append``, ``projects.registry.touch``, main file or
engine changes) set ``SOURCES_CHANGED`` on the project row: ``sources_changed_at = now()`` and,
unless a build is already pending, ``autobuild_since = now()``. The worker (``worker_hook``) runs
``PARALLEL`` threads that claim due projects and compile them through ``service.compile``:

- due = pending and quiet for ``DEBOUNCE`` seconds, or pending for ``MAX_DELAY`` seconds (so
  continuous typing still yields a build now and then);
- the claim clears ``autobuild_since`` in one ``UPDATE … FOR UPDATE SKIP LOCKED`` statement, so
  with several worker processes each pending project is claimed once; changes after the claim
  mark it pending again;
- projects without a manuscript or with ``settings.auto_compile = false`` are claimed and
  skipped (the mark is dropped);
- the targets are the project's main file plus every **active** compile target: another root
  document compiled or viewed (``requested``) within ``ACTIVE_HOURS``, kept in
  ``project_build_targets``;
- each build runs as ``SYSTEM``: ``started_by`` NULL, editor-level (no viewer cooldown). Sources
  identical to the target's newest finished build are reused, a running build is waited for, the
  per-project advisory lock of ``service`` serialises it with browser compiles, and ``build``
  events reach open browsers as for any build.

After a build that settles a target's sources (``success``/``failed``/``timeout``, new or reused,
or a refusal such as a missing main file) its ``settled_at`` is set to the claim time.
``request_if_stale`` (called when a project's build list is read, i.e. when it is opened, view
links included) makes a build due at once if the last source change is neither settled nor covered
by the target's newest finished build; ``error`` builds are retried at most every
``VIEWER_MIN_INTERVAL`` s after they ended. Only source changes (writers) and opening a stale
project mark it, so the DoS guards of ``service`` stay meaningful: a reader can at most cause the
builds that the current sources need.
"""

from __future__ import annotations

import logging
import threading

from .. import db
from ..config import settings

log = logging.getLogger(__name__)

DEBOUNCE = 3.0     # seconds without source changes before the automatic build starts
MAX_DELAY = 30.0   # seconds a pending change waits at most, even while typing continues
POLL = 1.0         # seconds between looks for due projects when nothing is due
PARALLEL = 2       # auto-build threads per worker process (compiler default: 2 runs at a time)
ACTIVE_HOURS = 24  # a compile target other than the main file is built automatically this long

SOURCES_CHANGED = "sources_changed_at = now(), autobuild_since = coalesce(autobuild_since, now())"
SETTLED = ("success", "failed", "timeout", "refused")

_CLAIM_SQL = """
UPDATE projects p SET autobuild_since = NULL
WHERE p.id = (
    SELECT id FROM projects
    WHERE autobuild_since IS NOT NULL
      AND (sources_changed_at <= now() - make_interval(secs => %(debounce)s)
           OR autobuild_since <= now() - make_interval(secs => %(max_delay)s))
    ORDER BY autobuild_since LIMIT 1 FOR UPDATE SKIP LOCKED)
RETURNING p.id, p.manuscript, p.settings, p.main_path, now() AS claimed_at
"""

_STALE_SQL = """
WITH last AS (SELECT status, started_at, finished_at FROM project_builds
              WHERE project_id = %(p)s AND main_path = %(m)s ORDER BY number DESC LIMIT 1),
     t AS (SELECT settled_at FROM project_build_targets WHERE project_id = %(p)s AND main_path = %(m)s)
UPDATE projects p SET autobuild_since = now() - make_interval(secs => %(max_delay)s)
WHERE p.id = %(p)s AND p.manuscript AND coalesce(p.settings->>'auto_compile', 'true') <> 'false'
  AND coalesce(p.sources_changed_at, 'infinity'::timestamptz) > greatest(
        coalesce((SELECT settled_at FROM t), '-infinity'::timestamptz),
        coalesce((SELECT started_at FROM last WHERE status IN ('success', 'failed')),
                 '-infinity'::timestamptz))
  AND NOT EXISTS (SELECT 1 FROM last WHERE
        coalesce(finished_at, started_at) > now() - make_interval(secs => %(cooldown)s)
        OR (status = 'running' AND started_at > now() - make_interval(secs => %(stale)s)))
"""

_REQUESTED_SQL = """
INSERT INTO project_build_targets (project_id, main_path) VALUES (%s, %s)
ON CONFLICT (project_id, main_path) DO UPDATE SET requested_at = now()
"""

_SETTLED_SQL = """
INSERT INTO project_build_targets AS t (project_id, main_path, requested_at, settled_at)
VALUES (%(p)s, %(m)s, %(at)s, %(at)s)
ON CONFLICT (project_id, main_path) DO UPDATE SET settled_at = greatest(t.settled_at, excluded.settled_at)
"""


class _System:
    """The principal of automatic builds: the server (no user), editor-level."""

    user = None

    def can(self, role: str) -> bool:
        return True


SYSTEM = _System()


def wants_builds(project: dict) -> bool:
    """No automatic builds without a compile service (``COMPILER_URL`` empty): a compile on request
    still answers with the reason (``client.NOT_CONFIGURED``)."""
    auto_compile = (project["settings"] or {}).get("auto_compile") is not False
    return bool(settings.compiler_url) and bool(project["manuscript"]) and auto_compile


def requested(conn, project_id: str, main_path: str) -> None:
    """A compile target was compiled or viewed: keep it active for ``ACTIVE_HOURS``."""
    conn.execute(_REQUESTED_SQL, (str(project_id), main_path))


def _known_target(conn, project_id: str, main_path: str | None) -> str | None:
    """The project's main file (no ``main_path``) or ``main_path`` if it is an existing .tex text file."""
    row = conn.execute("SELECT main_path FROM projects WHERE id = %s", (str(project_id),)).fetchone()
    if row is None or not main_path or main_path == row["main_path"]:
        return row and row["main_path"]
    hit = conn.execute("SELECT 1 FROM project_files WHERE project_id = %s AND path = %s AND kind = 'text'",
                       (str(project_id), main_path)).fetchone()
    return main_path if hit and main_path.endswith(".tex") else None


def request_if_stale(conn, project_id: str, main_path: str | None = None) -> bool:
    """Record the target as viewed and make an automatic build due now unless its sources as of their
    last change are settled (a ``success``/``failed`` build started after it, or ``settled_at``), a
    build of it runs, or its newest build ended less than ``VIEWER_MIN_INTERVAL`` s ago."""
    from . import service

    target = _known_target(conn, project_id, main_path)
    if target is None:
        return False
    requested(conn, project_id, target)
    cur = conn.execute(_STALE_SQL, {
        "p": str(project_id), "m": target, "max_delay": MAX_DELAY,
        "cooldown": service.VIEWER_MIN_INTERVAL, "stale": settings.compile_timeout + 120,
    })
    return cur.rowcount > 0


def claim_due() -> dict | None:
    """Take one due project (clearing its mark), or None."""
    with db.connection() as conn:
        return conn.execute(_CLAIM_SQL, {"debounce": DEBOUNCE, "max_delay": MAX_DELAY}).fetchone()


def active_targets(project: dict) -> list[str]:
    """The main file first, then the other targets requested within ``ACTIVE_HOURS``."""
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT main_path FROM project_build_targets WHERE project_id = %s AND main_path <> %s"
            " AND requested_at > now() - make_interval(hours => %s) ORDER BY main_path",
            (str(project["id"]), project["main_path"], ACTIVE_HOURS),
        ).fetchall()
    return [project["main_path"], *(r["main_path"] for r in rows)]


def build(project_id: str, main_path: str | None = None) -> dict | None:
    """Compile a target as ``SYSTEM``. A target that cannot be built (missing, no root document, too
    large) gives ``{"status": "refused"}``; a busy project is logged and None."""
    from . import service

    try:
        return service.compile(db.connection, str(project_id), SYSTEM, main_path)
    except service.BuildError as exc:
        log.info("automatic build of %s (%s) refused: %s", project_id, main_path, exc.detail)
        return {"status": "refused"} if exc.status in (413, 422) else None


def _build_targets(project: dict) -> int:
    built = 0
    for target in active_targets(project):
        result = build(project["id"], target)
        if result is not None and result["status"] in SETTLED:
            with db.connection() as conn:
                conn.execute(_SETTLED_SQL, {"p": str(project["id"]), "m": target,
                                            "at": project["claimed_at"]})
        built += result is not None and result["status"] != "refused"
    return built


def run_due() -> int:
    """Claim and build due projects until none is due; returns how many builds were made or reused."""
    built = 0
    while (project := claim_due()) is not None:
        if wants_builds(project):
            built += _build_targets(project)
    return built


def _loop(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            run_due()
        except Exception:  # noqa: BLE001 - a DB or compiler hiccup must not end the loop
            log.exception("automatic build loop failed")
        stop.wait(POLL)


_threads: list[threading.Thread] = []
_threads_lock = threading.Lock()


def start(stop: threading.Event | None = None) -> list[threading.Thread]:
    """Start the auto-build threads once per process."""
    stop = stop or threading.Event()
    with _threads_lock:
        _threads[:] = [t for t in _threads if t.is_alive()]
        while len(_threads) < PARALLEL:
            thread = threading.Thread(target=_loop, args=(stop,), name=f"autobuild-{len(_threads)}",
                                      daemon=True)
            thread.start()
            _threads.append(thread)
        return list(_threads)
