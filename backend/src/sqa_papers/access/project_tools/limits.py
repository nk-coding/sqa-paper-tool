"""Rate limits for agent operations that cost storage or compute (docs/develop/agent-parity.md).

Counted per user over all their tokens from ``audit_log`` (the same rows the call log shows), so the
MCP/REST tools and the REST routes a token may call directly share one allowance.
"""

from __future__ import annotations

from ..common import AccessError

UPLOADS_PER_HOUR = 120
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # decoded size of one base64 upload through a tool
FETCH_JOB = "source_fetch"  # web link fetches (ADR 2 §9) count against the same allowance

UPLOAD_ACTIONS = (
    "upload_project_file", "upload_paper_pdf", "upload_source", "publish_artefact",
    "project:POST /projects/{project_id}/files/upload",  # REST routes, as projects.access audits them
    "project:POST /projects/{project_id}/papers/upload",
)


def _recent(conn, user_id: str | None, actions: tuple[str, ...]) -> int:
    row = conn.execute(
        "SELECT count(*) AS n FROM audit_log WHERE user_id = %s AND token_id IS NOT NULL "
        "AND tool = ANY(%s) AND status = 'ok' AND at > now() - interval '1 hour'",
        (user_id, list(actions))).fetchone()
    return int(row["n"])


def _fetches(conn, user_id: str | None) -> int:
    """Web link fetches the user asked for in the last hour (as a member or through any token)."""
    if user_id is None:
        return 0
    row = conn.execute("SELECT count(*) AS n FROM jobs WHERE kind = %s AND payload->>'user_id' = %s "
                       "AND created_at > now() - interval '1 hour'", (FETCH_JOB, str(user_id))).fetchone()
    return int(row["n"])


def check_uploads(conn, user_id: str | None, *, logged_already: bool = True) -> None:
    """Refuse an agent upload (or a web link fetch, :func:`check_fetches`) beyond ``UPLOADS_PER_HOUR``.
    REST routes are audited before their body runs (``logged_already``), tools after."""
    allowed = UPLOADS_PER_HOUR + (1 if logged_already else 0)
    if _recent(conn, user_id, UPLOAD_ACTIONS) + _fetches(conn, user_id) >= allowed:
        raise AccessError(f"More than {UPLOADS_PER_HOUR} uploads and link fetches in the last hour; "
                          "try again later.",
                          "rate_limited", 429)


def check_fetches(conn, user_id: str | None) -> None:
    """Refuse a web link fetch (members and tokens alike) once uploads and fetches of the last hour
    reach ``UPLOADS_PER_HOUR``; checked before the ``source_fetch`` job is queued."""
    check_uploads(conn, user_id, logged_already=False)
