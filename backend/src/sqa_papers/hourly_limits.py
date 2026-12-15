"""Hourly allowances counted in the database (ADR 3 §10, docs/develop/auth.md "Guest quotas").

The API runs in several processes, so the counters live in ``usage_events`` (migration 021): one row
per counted action, keyed by a ``bucket`` (what is counted) and a ``subject`` (whose allowance: a
share link id or a user id). :func:`take` checks and counts under a transaction-scoped advisory
lock, so two processes cannot both take the last unit; rows older than the window are pruned on
the way.

- **Share links** (all holders of one link share it): ``LINK_COMPILES_PER_HOUR`` new builds and
  ``LINK_CHECKS_PER_HOUR`` queued model checks (``POST …/verify/check``). Members and agent tokens
  keep their own limits (the build cooldown, ``VERIFY_PER_HOUR``, the upload allowance).
- **Synchronous model calls** of members (``POST …/claims/{id}/check``, ``…/verify``,
  ``…/suggest-evidence``): ``USER_MODEL_CALLS_PER_HOUR`` per user over all projects.
"""

from __future__ import annotations

from .access.common import AccessError

WINDOW_SECONDS = 3600
LINK_COMPILES_PER_HOUR = 20
LINK_CHECKS_PER_HOUR = 5
USER_MODEL_CALLS_PER_HOUR = 60

LINK_COMPILE = "link_compile"
LINK_CHECK = "link_check"
USER_MODEL_CALL = "user_model_call"

LINK_QUOTA_CODE = "link_quota_exceeded"
USER_LIMIT_CODE = "model_rate_limited"


class LimitExceeded(AccessError):
    """HTTP 429; ``retry_after`` is the number of seconds until the oldest counted action leaves the
    window (at least 1)."""

    def __init__(self, detail: str, code: str, retry_after: int):
        super().__init__(detail, code, 429)
        self.retry_after = retry_after


def _lock(conn, bucket: str, subject: str) -> None:
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"usage:{bucket}:{subject}",))


def used(conn, bucket: str, subject: str) -> tuple[int, int]:
    """``(count, seconds until the oldest counted action expires)`` within the window."""
    conn.execute("DELETE FROM usage_events WHERE bucket = %s AND subject = %s"
                 " AND at <= now() - make_interval(secs => %s)", (bucket, subject, WINDOW_SECONDS))
    row = conn.execute(
        "SELECT count(*) AS n, ceil(extract(epoch FROM min(at) + make_interval(secs => %s) - now())) AS wait"
        " FROM usage_events WHERE bucket = %s AND subject = %s",
        (WINDOW_SECONDS, bucket, subject)).fetchone()
    return int(row["n"]), max(1, int(row["wait"] or 1))


def check(conn, bucket: str, subject: str, limit: int, *, code: str, what: str) -> None:
    """Lock the allowance and raise :class:`LimitExceeded` when ``limit`` actions were counted in the
    last hour. The lock is held until the transaction ends, so a following :func:`record` is safe."""
    _lock(conn, bucket, subject)
    n, wait = used(conn, bucket, subject)
    if n >= limit:
        raise LimitExceeded(f"{what}: at most {limit} per hour; try again in {wait} s.", code, wait)


def record(conn, bucket: str, subject: str) -> None:
    conn.execute("INSERT INTO usage_events (bucket, subject) VALUES (%s, %s)", (bucket, subject))


def take(conn, bucket: str, subject: str, limit: int, *, code: str, what: str) -> None:
    """:func:`check` and count one action."""
    check(conn, bucket, subject, limit, code=code, what=what)
    record(conn, bucket, subject)


def take_link(conn, bucket: str, link_id: str, limit: int, what: str) -> None:
    """One action against the allowance a share link's holders share."""
    take(conn, bucket, str(link_id), limit, code=LINK_QUOTA_CODE, what=f"This share link's {what}")


def take_model_call(conn, user_id: str) -> None:
    """One synchronous model call of a member (``USER_MODEL_CALLS_PER_HOUR`` per user)."""
    take(conn, USER_MODEL_CALL, str(user_id), USER_MODEL_CALLS_PER_HOUR, code=USER_LIMIT_CODE,
         what="Claim checks and evidence suggestions")
