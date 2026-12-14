"""Evidence follows the head version (ADR 2 §3, decision 2026-12-14: "follow the latest version").

When a source gets a new head, every ``current`` evidence row on an older version is mapped onto it
by the kind's resolver:

=================================  =============================================  ======================
outcome                            stored                                         the claim
=================================  =============================================  ======================
maps, same ``span_sha256``         version and selector advance silently          unchanged fingerprint
maps, different content            version, selector, new hash; ``prev_version_id``  ``changed``; due for
                                   and ``prev_selector`` keep the old ones         the checker
does not map                       ``state = 'lost'``, pinned to its last version  ``changed``;
                                                                                   ``cannot_judge``
=================================  =============================================  ======================

It runs in the transaction that makes the new version (code and notes are small); a row that would
land on a span the claim cites already is merged into it. Removing a source loses its evidence.
"""

from __future__ import annotations

import logging

from ..access.common import AccessError
from . import model, resolve

log = logging.getLogger(__name__)


def _announce(conn, project_id: str, claim_ids: set[str]) -> None:
    from ..writing import claims

    for claim_id in sorted(claim_ids):
        claims.changed(conn, project_id, claim_id)


def follow_row(conn, source: dict, row: dict, head: model.Version) -> str | None:
    """Map one evidence row onto ``head``; returns its selector afterwards (None: lost)."""
    resolver = resolve.for_kind(source["kind"])
    old = model.version_by_id(conn, row["version_id"])
    try:
        selector = resolver.follow_in(source, old, head, row["selector"])
        span = resolver.resolve(head, selector) if selector is not None else None
    except (AccessError, FileNotFoundError):
        log.info("source %s: evidence %s could not follow", source["key"], row["selector"], exc_info=True)
        span = None
    where = (row["claim_id"], row["source_id"], row["selector"])
    if span is None:
        conn.execute("UPDATE claim_source_evidence SET state = 'lost' "
                     "WHERE claim_id = %s AND source_id = %s AND selector = %s", where)
        return None
    if span.selector != row["selector"] and conn.execute(
            "SELECT 1 FROM claim_source_evidence WHERE claim_id = %s AND source_id = %s AND selector = %s",
            (row["claim_id"], row["source_id"], span.selector)).fetchone():
        conn.execute("DELETE FROM claim_source_evidence WHERE claim_id = %s AND source_id = %s "
                     "AND selector = %s", where)  # the claim cites that span already
        return span.selector
    moved_only = span.span_sha256 == row["span_sha256"]
    conn.execute(
        "UPDATE claim_source_evidence SET selector = %s, version_id = %s, span_sha256 = %s, "
        "prev_version_id = CASE WHEN %s THEN prev_version_id ELSE version_id END, "
        "prev_selector = CASE WHEN %s THEN prev_selector ELSE selector END "
        "WHERE claim_id = %s AND source_id = %s AND selector = %s",
        (span.selector, head.id, span.span_sha256, moved_only, moved_only, *where))
    return span.selector


def follow_source(conn, source: dict) -> set[str]:
    """Map every current evidence row of ``source`` onto its head; returns the claims touched."""
    if not source.get("head_version_id"):
        return set()
    head = model.version_by_id(conn, source["head_version_id"])
    rows = conn.execute("SELECT * FROM claim_source_evidence WHERE source_id = %s AND state = 'current' "
                        "AND version_id <> %s", (source["id"], head.id)).fetchall()
    for row in rows:
        follow_row(conn, source, row, head)
    touched = {str(r["claim_id"]) for r in rows}
    _announce(conn, str(source["project_id"]), touched)
    return touched


def lose_all(conn, source: dict) -> set[str]:
    """A removed source: all its evidence is lost (claims show ``changed``)."""
    rows = conn.execute("UPDATE claim_source_evidence SET state = 'lost' WHERE source_id = %s "
                        "AND state = 'current' RETURNING claim_id", (source["id"],)).fetchall()
    touched = {str(r["claim_id"]) for r in rows}
    _announce(conn, str(source["project_id"]), touched)
    return touched
