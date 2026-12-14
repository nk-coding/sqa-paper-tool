"""Web link sources (ADR 2 §9, stream S2): *Add link* and *Refetch* queue a ``source_fetch`` job; the
worker fetches (``sources.fetch``), never the API request.

``add_link`` checks the URL's static rules at once (scheme, port, userinfo, length, names, allow/deny:
a 422 names what is wrong), counts against the upload allowance (``limits.check_fetches``), creates the
source (kind ``web``, origin ``url``, open) without a version and queues the job. The job resolves and
vets the addresses, fetches, extracts the text layer and stores the body as the new head version, its
fetch facts in the version's ``meta`` (``url``, ``final_url``, ``status``, ``content_type``, ``etag``,
``last_modified``, ``redirects``, ``fetched_at``). Identical bytes make no version and only refresh the
facts (``fetched_at``). A new version moves the evidence (``follow``: quote relocation).

The state of the last fetch is ``sources.settings.fetch`` (``brief()['fetch']``):
``{state: queued | fetching | done | failed, job_id, requested_at, requested_via, finished_at,
error, code, new_version, version}``. A failed fetch keeps the head (if any); a refused first fetch
leaves a source without versions that can be refetched or removed.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from urllib.parse import urlsplit

from psycopg.types.json import Jsonb

from .. import db, jobs
from ..access.common import AccessError
from ..access.project_tools import limits
from ..writing import evidence as paper_evidence
from ..writing.project import Who
from . import fetch, follow, model, resolve, service

log = logging.getLogger(__name__)

JOB = limits.FETCH_JOB
BUSY = ("queued", "fetching")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _writer(who: Who) -> None:
    if who.user_id is None:
        raise AccessError("share-link guests cannot change sources", "forbidden", 403)
    who.require("editor")


def _set_fetch(conn, source_id: str, state: dict, *, merge: bool = True) -> None:
    sql = ("UPDATE sources SET settings = jsonb_set(settings, '{fetch}', "
           + ("coalesce(settings->'fetch', '{}'::jsonb) || %s" if merge else "%s") + "), updated_at = now() "
           "WHERE id = %s")
    conn.execute(sql, (Jsonb(state), str(source_id)))


def placeholder_name(url: str) -> str:
    """``https://www.example.org/docs/guide.html`` → ``example.org/docs/guide.html`` (until the title)."""
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    return (host + parts.path.rstrip("/"))[:model.MAX_NAME] or "link"


def _queue(conn, who: Who, source: dict) -> dict:
    limits.check_fetches(conn, who.user_id)
    job_id = jobs.enqueue(JOB, {"source_id": str(source["id"]), "project_id": str(who.project_id),
                                "user_id": who.user_id, "via": paper_evidence.via_of(who)}, conn=conn)
    _set_fetch(conn, source["id"], {"state": "queued", "job_id": job_id, "requested_at": _now(),
                                    "requested_via": paper_evidence.via_of(who), "error": None, "code": None,
                                    "finished_at": None}, merge=True)
    return service.brief(model.get(conn, who.project_id, str(source["id"])))


def _enabled() -> None:
    if not fetch.policy().enabled:
        raise AccessError("fetching is disabled on this server", "disabled", 409)


def add_link(conn, who: Who, url: str) -> dict:
    """A new web source for ``url`` with its fetch queued; a link the project has already answers that
    source (``existing: true``, nothing fetched: use refetch)."""
    _writer(who)
    _enabled()
    target = fetch.check_url(url, fetch.policy())
    text = str(target.url)
    found = conn.execute("SELECT id FROM sources WHERE project_id = %s AND kind = 'web' AND url = %s "
                         "AND removed_at IS NULL", (str(who.project_id), text)).fetchone()
    if found:
        return {**service.brief(model.get(conn, who.project_id, str(found["id"]))), "existing": True}
    source = model.create(conn, who.project_id, kind="web", name=placeholder_name(text), origin="url",
                          fmt="html", created_by=who.user_id, created_via=paper_evidence.via_of(who))
    conn.execute("UPDATE sources SET url = %s WHERE id = %s", (text, source["id"]))
    return {**_queue(conn, who, source), "existing": False}


def refetch(conn, who: Who, ident: str) -> dict:
    """Queue a new fetch of a web source (one at a time: a queued or running fetch is answered as is)."""
    _writer(who)
    source = service.get(conn, who, ident)
    if source["kind"] != "web":
        raise AccessError(f"source {source['key']!r} is not a web link", "conflict", 409)
    _enabled()
    if ((source.get("settings") or {}).get("fetch") or {}).get("state") in BUSY:
        return service.brief(source)
    return _queue(conn, who, source)


# ── the worker side ───────────────────────────────────────────────────────────────────────────

def _store(source_id: str, got: fetch.Fetched, payload: dict) -> dict:
    """The fetched body as the head version (or the facts refreshed), evidence followed; in one
    transaction."""
    resolver = resolve.for_kind("web")
    prepared = resolver.prepare_body(got.body, got.format, got.mime, got.charset)
    prepared = resolve.Prepared(prepared.mime, prepared.format, {**prepared.meta, **got.meta()},
                                prepared.text_layer)
    with db.connection() as conn:
        source = model.get(conn, payload["project_id"], source_id)
        first = not source.get("head_version_id")
        ver, changed = model.add_version(conn, source, got.body, created_by=payload.get("user_id"),
                                         created_via=payload.get("via") or "user", prepared=prepared)
        conn.execute("UPDATE source_versions SET meta = meta || %s WHERE id = %s",
                     (Jsonb(got.meta()), ver.id))
        title = prepared.meta.get("title")
        if first and title:
            conn.execute("UPDATE sources SET name = %s WHERE id = %s", (title[:model.MAX_NAME], source_id))
        if changed:
            follow.follow_source(conn, model.get(conn, payload["project_id"], source_id))
        state = {"state": "done", "finished_at": _now(), "error": None, "code": None, "new_version": changed,
                 "version": ver.short, "seq": ver.seq}
        _set_fetch(conn, source_id, state)
    return state


def run(payload: dict) -> dict:
    """The ``source_fetch`` job: fetch the source's URL and store it (a refusal is recorded on the
    source, not retried)."""
    source_id = str(payload.get("source_id") or "")
    with db.connection() as conn:
        row = conn.execute("SELECT url, removed_at FROM sources WHERE id = %s AND kind = 'web'",
                           (source_id,)).fetchone()
        if row is None or row["removed_at"] is not None or not row["url"]:
            return {"skipped": "source gone"}
        _set_fetch(conn, source_id, {"state": "fetching", "started_at": _now()})
    try:
        got = fetch.fetch(row["url"], fetch.policy())
        return _store(source_id, got, payload)
    except AccessError as exc:
        failure = {"state": "failed", "finished_at": _now(), "error": exc.detail, "code": exc.code}
    except Exception:  # noqa: BLE001 - recorded on the source; the job itself is done
        log.exception("source_fetch %s failed", source_id)
        failure = {"state": "failed", "finished_at": _now(), "error": "the fetch failed", "code": "failed"}
    with db.connection() as conn:
        _set_fetch(conn, source_id, failure)
    return failure


@jobs.handler(JOB)
def source_fetch(payload: dict) -> dict:
    return run(payload)
