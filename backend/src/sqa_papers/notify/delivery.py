"""Debounced delivery to mail and Rocket.Chat (ADR 6 §6), run by the worker every 60 s.

**Planning** (one worker at a time, under an advisory lock): for every verified, available channel
that is not off or paused, the person's unread notifications since the channel became active (and at
most :data:`STALE` old) that no bundle of that channel holds yet are collected:

- *soon*: per project, due when the newest is 10 min old (2 min with a mention) or the oldest 60 min;
- *hourly*: those from before the top of the hour, across projects;
- *daily*: those from before ``daily_hour`` in the person's time zone, across projects.

At most :data:`PER_HOUR` bundles per person and channel in an hour; the rest wait for the next sweep.

**Sending** claims one pending delivery at a time with ``FOR UPDATE SKIP LOCKED`` (several workers never
send the same row) and checks again: a notification read in the app meanwhile, or of a project the
person left, is left out, and a bundle with nothing left is skipped; a changed or unverified address,
a channel switched off, paused or no longer available skips it too. A failure retries after 1, 5, 30
min, 2 h and 12 h, then the delivery fails; :data:`PAUSE_AFTER` failed bundles in a row pause the
channel until its owner saves it again. Only confirmations ever go to an unverified address.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from .. import db
from . import render, transports, unsubscribe

log = logging.getLogger(__name__)

QUIET = timedelta(minutes=10)
QUIET_MENTION = timedelta(minutes=2)
MAX_WAIT = timedelta(minutes=60)
STALE = timedelta(days=3)
PER_HOUR = 12
BACKOFF = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=30), timedelta(hours=2),
           timedelta(hours=12))
PAUSE_AFTER = 5
SENDS_PER_SWEEP = 50
KEEP_DAYS = 30  # finished deliveries; longer than STALE, so nothing is sent twice after the purge
_PLAN_LOCK = "sqa-papers.notify.plan"

_CHANNELS = """SELECT c.* FROM notify_channels c JOIN users u ON u.id = c.user_id
 WHERE NOT u.disabled AND c.verified_at IS NOT NULL AND c.address <> '' AND c.cadence <> 'off'
   AND c.paused_at IS NULL AND c.channel = ANY(%s)"""

_WAITING = """SELECT n.id, n.project_id, n.reason, n.created_at FROM notifications n
  JOIN project_members m ON m.project_id = n.project_id AND m.user_id = n.user_id
 WHERE n.user_id = %(u)s AND n.read_at IS NULL AND n.created_at >= %(since)s AND n.created_at > %(stale)s
   AND NOT EXISTS (SELECT 1 FROM notification_deliveries d WHERE d.user_id = n.user_id
                   AND d.channel = %(ch)s AND d.kind = 'bundle' AND d.notification_ids @> ARRAY[n.id])
 ORDER BY n.created_at, n.id"""


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(UTC)


def soon_bundles(rows: list[dict], now: datetime) -> list[list[dict]]:
    """Per project, the notifications whose quiet period is over (or that waited long enough)."""
    by_project: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_project[str(r["project_id"])].append(r)
    due = []
    for group in by_project.values():
        quiet = QUIET_MENTION if any(r["reason"] == "mention" for r in group) else QUIET
        newest, oldest = max(r["created_at"] for r in group), min(r["created_at"] for r in group)
        if now - newest >= quiet or now - oldest >= MAX_WAIT:
            due.append(group)
    return due


def slot(channel: dict, now: datetime) -> datetime:
    """The latest digest time at or before ``now``: the top of the hour, or ``daily_hour`` locally."""
    if channel["cadence"] == "hourly":
        return now.replace(minute=0, second=0, microsecond=0)
    local = now.astimezone(ZoneInfo(channel["timezone"]))
    start = local.replace(hour=channel["daily_hour"], minute=0, second=0, microsecond=0)
    return start if start <= local else start - timedelta(days=1)


def due_bundles(channel: dict, rows: list[dict], now: datetime) -> list[list[dict]]:
    if channel["cadence"] == "soon":
        return soon_bundles(rows, now)
    before = slot(channel, now)
    digest = [r for r in rows if r["created_at"] < before]
    return [digest] if digest else []


def _sent_last_hour(conn, channel: dict, now: datetime) -> int:
    row = conn.execute("SELECT count(*) AS n FROM notification_deliveries WHERE user_id = %s AND channel = %s"
                       " AND kind = 'bundle' AND status <> 'skipped' AND created_at > %s",
                       (channel["user_id"], channel["channel"], now - timedelta(hours=1))).fetchone()
    return int(row["n"])


def _plan_channel(conn, channel: dict, now: datetime) -> int:
    rows = conn.execute(_WAITING, {"u": channel["user_id"], "ch": channel["channel"], "now": now,
                                   "since": channel["active_since"] or now, "stale": now - STALE}).fetchall()
    room = PER_HOUR - _sent_last_hour(conn, channel, now)
    bundles = due_bundles(channel, rows, now)[: max(room, 0)] if rows else []
    for group in bundles:
        project = group[0]["project_id"] if channel["cadence"] == "soon" else None
        conn.execute("INSERT INTO notification_deliveries (user_id, channel, kind, project_id, "
                     "notification_ids, address, created_at, next_attempt_at) "
                     "VALUES (%s, %s, 'bundle', %s, %s, %s, %s, %s)",
                     (channel["user_id"], channel["channel"], project, [r["id"] for r in group],
                      channel["address"], now, now))
    return len(bundles)


def plan(conn, now: datetime | None = None) -> int:
    """Queue the bundles that are due; the number queued (0 when another worker is planning)."""
    now = _now(now)
    locked = conn.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s)) AS ok", (_PLAN_LOCK,)).fetchone()
    if not locked["ok"]:
        return 0
    open_channels = [c for c in transports.CHANNELS if transports.available(c)]
    if not open_channels:
        return 0
    return sum(_plan_channel(conn, c, now) for c in conn.execute(_CHANNELS, (open_channels,)).fetchall())


_ITEMS = """SELECT n.id, n.reason, n.created_at, e.kind, e.actor_label, e.via, e.target_type, e.target_id,
       e.file_path, e.body, e.detail, n.project_id, p.title AS project_title
  FROM notifications n
  JOIN notification_events e ON e.id = n.event_id
  JOIN projects p ON p.id = n.project_id
  JOIN project_members m ON m.project_id = n.project_id AND m.user_id = n.user_id
  JOIN users u ON u.id = n.user_id AND NOT u.disabled
 WHERE n.id = ANY(%s) AND n.user_id = %s AND n.read_at IS NULL
 ORDER BY n.created_at, n.id"""


def _skip_reason(d: dict, channel: dict | None) -> str | None:
    if channel is None or channel["address"] != d["address"]:
        return "the address changed"
    if d["kind"] == "confirm":
        if channel["verified_at"] is not None or not channel["code_hash"] or channel["expired"]:
            return "the confirmation is no longer needed or expired"
        return None
    if channel["verified_at"] is None or channel["cadence"] == "off" or channel["paused_at"] is not None:
        return "the channel is unverified, off or paused"
    return None


def message_for(conn, d: dict, channel: dict) -> tuple[transports.Message | None, str | None]:
    """The rendered message of a delivery, or (None, why it is skipped)."""
    why = _skip_reason(d, channel)
    if why:
        return None, why
    if d["kind"] == "confirm":
        return render.confirmation(d["channel"], channel["language"], d["secret"] or ""), None
    rows = conn.execute(_ITEMS, (d["notification_ids"], d["user_id"])).fetchall()
    if not rows:
        return None, "read in the app or no longer a member"
    link = unsubscribe.url(str(d["user_id"]), d["channel"]) if d["channel"] == "mail" else None
    return render.bundle(rows, channel["language"], digest=d["project_id"] is None, unsubscribe=link), None


def _finish(conn, d: dict, status: str, now: datetime, error: str | None = None) -> None:
    conn.execute("UPDATE notification_deliveries SET status = %s, attempts = attempts + %s, sent_at = %s, "
                 "error = %s, secret = NULL WHERE id = %s",
                 (status, 0 if status == "skipped" else 1, now if status == "sent" else None, error, d["id"]))
    if d["kind"] == "bundle" and status == "sent":
        conn.execute("UPDATE notify_channels SET failures = 0 WHERE user_id = %s AND channel = %s",
                     (d["user_id"], d["channel"]))


def _failed(conn, d: dict, now: datetime, error: str) -> None:
    attempt = d["attempts"] + 1
    if attempt <= len(BACKOFF):
        conn.execute("UPDATE notification_deliveries SET attempts = %s, next_attempt_at = %s, error = %s "
                     "WHERE id = %s", (attempt, now + BACKOFF[attempt - 1], error, d["id"]))
        return
    _finish(conn, d, "failed", now, error)
    if d["kind"] == "bundle":
        conn.execute("UPDATE notify_channels SET failures = failures + 1, "
                     "paused_at = CASE WHEN failures + 1 >= %s THEN %s END, "
                     "pause_reason = CASE WHEN failures + 1 >= %s THEN %s END "
                     "WHERE user_id = %s AND channel = %s",
                     (PAUSE_AFTER, now, PAUSE_AFTER, error[:300], d["user_id"], d["channel"]))


def _claim(conn, now: datetime) -> dict | None:
    return conn.execute("SELECT * FROM notification_deliveries WHERE status = 'pending' "
                        "AND next_attempt_at <= %s ORDER BY next_attempt_at LIMIT 1 FOR UPDATE SKIP LOCKED",
                        (now,)).fetchone()


def send_next(now: datetime | None = None) -> bool:
    """Send (or skip, or retry later) one due delivery; False when none is due."""
    now = _now(now)
    with db.connection() as conn:
        d = _claim(conn, now)
        if d is None:
            return False
        channel = conn.execute("SELECT *, code_expires_at < %s AS expired FROM notify_channels WHERE "
                               "user_id = %s AND channel = %s", (now, d["user_id"], d["channel"])).fetchone()
        transport = transports.for_channel(d["channel"])
        message, why = message_for(conn, d, channel) if transport else (None, "the channel is not available")
        if message is None:
            _finish(conn, d, "skipped", now, why)
            return True
        try:
            transport.send(d["address"], message)
        except Exception as exc:  # noqa: BLE001 - any failure of the way out is retried
            log.warning("notification delivery %s failed: %s", d["id"], exc)
            _failed(conn, d, now, str(exc)[:500] or type(exc).__name__)
            return True
        _finish(conn, d, "sent", now)
    return True


def sweep(now: datetime | None = None) -> dict:
    """Plan what is due, then send up to :data:`SENDS_PER_SWEEP` deliveries."""
    with db.connection() as conn:
        planned = plan(conn, now)
    sent = 0
    while sent < SENDS_PER_SWEEP and send_next(now):
        sent += 1
    return {"planned": planned, "handled": sent}


def purge(conn) -> int:
    """Retention: finished deliveries after :data:`KEEP_DAYS` days (pending ones stay)."""
    return conn.execute("DELETE FROM notification_deliveries WHERE status <> 'pending' "
                        "AND created_at < now() - %s * interval '1 day'", (KEEP_DAYS,)).rowcount
