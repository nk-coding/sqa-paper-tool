"""Automatic builds: the server compiles a project after its sources change, without a browser.

Writers of compilable sources (``ydocs.store.append``, ``projects.registry.touch``, main file or
engine changes) mark the project row with ``sources_changed(urgent)``: ``sources_changed_at = now()``
and, unless a build is already pending, ``autobuild_since = now()``. A change that is finished in
one go is **urgent** and makes the build due at once (``autobuild_since = '-infinity'``): a
structural change (an upload, a diagram's exported PDF, a new, moved or deleted file), a new main
file or engine, and a text edit of at least ``BIG_EDIT`` characters (a paste, a cut block, an
inserted snippet, an agent's replacement). Typing waits for a short quiet period instead. A live
edit of a diagram source (``DIAGRAM_SOURCE``) marks nothing: the editing browser exports its PDF a
moment later, and that upload builds at once (agents' and pushed diagram edits do mark, so the
``build`` event lets a browser's sweep export them). The
worker (``worker_hook``) runs ``PARALLEL`` threads that claim due projects and compile them through
``service.compile``:

- due = urgent, or pending and quiet for ``DEBOUNCE`` seconds, or pending for ``MAX_DELAY`` seconds
  (so continuous typing still yields a build every few seconds);
- the threads do not poll: a trigger on ``projects`` sends ``NOTIFY autobuild`` whenever a change
  marks a project pending, one ``LISTEN`` connection per process wakes them (``_Waker``), and
  between notifications each sleeps until the next pending project falls due (``IDLE_POLL`` at
  most, in case the listener is down);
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

import psycopg

from .. import db
from ..config import settings

log = logging.getLogger(__name__)

DEBOUNCE = 1.0     # seconds without source changes before the automatic build starts
MAX_DELAY = 8.0    # seconds a pending change waits at most, even while typing continues
BIG_EDIT = 12      # characters inserted plus deleted that make a text edit urgent (a paste, a block)
IDLE_POLL = 5.0    # seconds a builder sleeps at most without a notification
PARALLEL = 2       # auto-build threads per worker process (compiler default: 2 runs at a time)
ACTIVE_HOURS = 24  # a compile target other than the main file is built automatically this long
CHANNEL = "autobuild"  # NOTIFY channel of the trigger in migration 036

# Diagram sources: TeX reads only their exported PDF, which the browser editing them uploads itself.
DIAGRAM_SOURCE = r"\.(hyl|drawio)$"


def sources_changed(urgent: bool, unless: str | None = None) -> str:
    """The ``SET`` fragment for a change of the sources; an urgent one makes the build due at once.
    ``unless``: an SQL condition under which the row is left unmarked."""
    since = "'-infinity'" if urgent else "coalesce(autobuild_since, now())"
    if unless is None:
        return f"sources_changed_at = now(), autobuild_since = {since}"
    return (f"sources_changed_at = CASE WHEN {unless} THEN sources_changed_at ELSE now() END,"
            f" autobuild_since = CASE WHEN {unless} THEN autobuild_since ELSE {since} END")


SOURCES_CHANGED = sources_changed(False)
SOURCES_CHANGED_NOW = sources_changed(True)


def is_big_edit(inserted: int, deleted: int) -> bool:
    """A text edit finished in one go (paste, cut, snippet) rather than typing."""
    return inserted + deleted >= BIG_EDIT
SETTLED = ("success", "failed", "timeout", "refused")

_CLAIM_SQL = """
UPDATE projects p SET autobuild_since = NULL
WHERE p.id = (
    SELECT id FROM projects
    WHERE autobuild_since IS NOT NULL AND deleted_at IS NULL
      AND (sources_changed_at <= now() - make_interval(secs => %(debounce)s)
           OR autobuild_since <= now() - make_interval(secs => %(max_delay)s))
    ORDER BY autobuild_since LIMIT 1 FOR UPDATE SKIP LOCKED)
RETURNING p.id, p.manuscript, p.settings, p.main_path, now() AS claimed_at
"""

_NEXT_DUE_SQL = """
SELECT extract(epoch FROM due - now()) AS wait FROM (
    SELECT min(least(sources_changed_at + make_interval(secs => %(debounce)s),
                     autobuild_since + make_interval(secs => %(max_delay)s))) AS due
    FROM projects WHERE autobuild_since IS NOT NULL AND deleted_at IS NULL) pending
"""

_STALE_SQL = """
WITH last AS (SELECT status, started_at, finished_at,
                     pdf_sha256 IS NOT NULL AND cite_labels IS NULL AS unlabelled FROM project_builds
              WHERE project_id = %(p)s AND main_path = %(m)s ORDER BY number DESC LIMIT 1),
     t AS (SELECT settled_at FROM project_build_targets WHERE project_id = %(p)s AND main_path = %(m)s)
UPDATE projects p SET autobuild_since = '-infinity'
WHERE p.id = %(p)s AND p.manuscript AND coalesce(p.settings->>'auto_compile', 'true') <> 'false'
  AND (EXISTS (SELECT 1 FROM last WHERE unlabelled)
       OR coalesce(p.sources_changed_at, 'infinity'::timestamptz) > greatest(
        coalesce((SELECT settled_at FROM t), '-infinity'::timestamptz),
        coalesce((SELECT started_at FROM last WHERE status IN ('success', 'failed')),
                 '-infinity'::timestamptz)))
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
    last change are settled (a ``success``/``failed`` build started after it, or ``settled_at``) and its
    PDF has its citation labels (``cite_labels``), a build of it runs, or its newest build ended less than
    ``VIEWER_MIN_INTERVAL`` s ago."""
    from . import service

    target = _known_target(conn, project_id, main_path)
    if target is None:
        return False
    requested(conn, project_id, target)
    cur = conn.execute(_STALE_SQL, {
        "p": str(project_id), "m": target,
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


def next_due_in() -> float | None:
    """Seconds until the next pending project falls due (0 if one is due), None if none is pending."""
    with db.connection() as conn:
        row = conn.execute(_NEXT_DUE_SQL, {"debounce": DEBOUNCE, "max_delay": MAX_DELAY}).fetchone()
    if row["wait"] is None:  # nothing pending ('-infinity' - now() is -infinity: due)
        return None
    return max(0.0, float(row["wait"]))


class _Waker:
    """Wakes every builder of the process when a notification arrives. A builder takes the
    generation before it looks for due projects, so a notification during that look is not lost."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._generation = 0

    def generation(self) -> int:
        with self._cond:
            return self._generation

    def ring(self) -> None:
        with self._cond:
            self._generation += 1
            self._cond.notify_all()

    def wait(self, generation: int, timeout: float) -> bool:
        """Until the generation moves past ``generation`` or ``timeout`` s passed; True if woken."""
        with self._cond:
            return self._cond.wait_for(lambda: self._generation != generation, timeout)


_waker = _Waker()


def _listen(stop: threading.Event) -> None:
    """Ring the waker for every ``NOTIFY autobuild``; reconnect after a failure."""
    while not stop.is_set():
        try:
            with psycopg.connect(settings.database_url, autocommit=True, connect_timeout=5) as conn:
                conn.execute(f"LISTEN {CHANNEL}")
                _waker.ring()  # changes made while nobody listened
                while not stop.is_set():
                    for _ in conn.notifies(timeout=IDLE_POLL):
                        _waker.ring()
        except psycopg.Error:
            log.warning("LISTEN %s failed; builders fall back to polling", CHANNEL, exc_info=True)
            stop.wait(IDLE_POLL)


def _loop(stop: threading.Event) -> None:
    while not stop.is_set():
        generation = _waker.generation()
        try:
            run_due()
            wait = next_due_in()
        except Exception:  # noqa: BLE001 - a DB or compiler hiccup must not end the loop
            log.exception("automatic build loop failed")
            wait = IDLE_POLL
        # A due project that could not be claimed (locked by a writer just now): look again soon.
        _waker.wait(generation, IDLE_POLL if wait is None else min(IDLE_POLL, max(wait, 0.05)))


_threads: list[threading.Thread] = []
_threads_lock = threading.Lock()


def _spawn(target, stop: threading.Event, name: str) -> threading.Thread:
    thread = threading.Thread(target=target, args=(stop,), name=name, daemon=True)
    thread.start()
    _threads.append(thread)
    return thread


def start(stop: threading.Event | None = None) -> list[threading.Thread]:
    """Start the listener and the auto-build threads once per process."""
    stop = stop or threading.Event()
    with _threads_lock:
        _threads[:] = [t for t in _threads if t.is_alive()]
        if not any(t.name == "autobuild-listen" for t in _threads):
            _spawn(_listen, stop, "autobuild-listen")
        while sum(t.name != "autobuild-listen" for t in _threads) < PARALLEL:
            _spawn(_loop, stop, f"autobuild-{len(_threads)}")
        return list(_threads)
