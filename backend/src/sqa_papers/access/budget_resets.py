"""The lifetime excerpt budget seen from the project owner (ADR 3 §8): who has used how much of which
confidential paper, and the reset.

Only the project's owner lists and resets (``api/routes/project_budgets.py``; agent tokens and share
links never: docs/develop/agent-parity.md lists it as excluded). The list shows members of the project
only, and only confidential papers the project holds. A reset is kept in ``excerpt_budget_resets`` (who,
for whom, how much had been used) and written to ``audit_log`` (tool ``excerpt_budget_reset``, no
token, no characters); the lifetime sum starts again after it (:func:`.budget.lifetime_used`). The 24 h
rate is not reset.
"""

from __future__ import annotations

import json

from .audit import clean_detail
from .budget import lifetime_cap, lifetime_used
from .common import AccessError, jsonable

RESET_TOOL = "excerpt_budget_reset"

_USAGE_SQL = """
SELECT a.user_id, a.paper_id, sum(a.chars_returned)::bigint AS used, max(a.at) AS last_at,
       u.username, u.display_name, p.title, p.ref
FROM audit_log a
JOIN project_papers pp ON pp.paper_id = a.paper_id AND pp.project_id = %(project)s AND pp.confidential
JOIN project_members m ON m.project_id = %(project)s AND m.user_id = a.user_id
JOIN users u ON u.id = a.user_id
JOIN papers p ON p.id = a.paper_id
WHERE a.chars_returned > 0
  AND a.at > coalesce((SELECT max(r.at) FROM excerpt_budget_resets r
                       WHERE r.user_id = a.user_id AND r.paper_id = a.paper_id), '-infinity'::timestamptz)
GROUP BY a.user_id, a.paper_id, u.username, u.display_name, p.title, p.ref
ORDER BY max(a.at) DESC
LIMIT 500
"""


def usage(conn, project_id: str) -> list[dict]:
    """Lifetime use per member and confidential paper of the project (since the last reset)."""
    rows = conn.execute(_USAGE_SQL, {"project": str(project_id)}).fetchall()
    caps: dict[str, int] = {}
    out = []
    for r in rows:
        pid = str(r["paper_id"])
        if pid not in caps:
            caps[pid] = lifetime_cap(conn, pid)
        out.append({"user_id": r["user_id"], "username": r["username"], "display_name": r["display_name"],
                    "paper_id": r["paper_id"], "paper_title": r["title"], "paper_ref": r["ref"],
                    "used": int(r["used"]), "cap": caps[pid], "last_at": r["last_at"]})
    return jsonable(out)


def reset(conn, project_id: str, paper_id: str, user_id: str, by: str) -> dict:
    """Start ``user_id``'s lifetime budget on ``paper_id`` again; audited. The paper must be one the
    project holds confidentially and the user a member (else not_found)."""
    held = conn.execute(
        "SELECT 1 FROM project_papers pp JOIN project_members m ON m.project_id = pp.project_id "
        "WHERE pp.project_id = %s AND pp.paper_id = %s AND pp.confidential AND m.user_id = %s",
        (project_id, paper_id, user_id)).fetchone()
    if held is None:
        raise AccessError("No confidential paper of this project for that member.", "not_found", 404)
    used = lifetime_used(conn, user_id, paper_id)
    row = conn.execute(
        "INSERT INTO excerpt_budget_resets (project_id, paper_id, user_id, reset_by, used_chars) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id, at", (project_id, paper_id, user_id, by, used)).fetchone()
    detail = clean_detail({"user_id": user_id, "used_before": used, "reset_id": row["id"]})
    conn.execute(
        "INSERT INTO audit_log (user_id, token_id, tool, paper_id, chars_returned, status, detail, "
        "project_id) VALUES (%s, NULL, %s, %s, 0, 'ok', %s::jsonb, %s)",
        (by, RESET_TOOL, paper_id, json.dumps(detail, default=str), project_id))
    return jsonable({"user_id": user_id, "paper_id": paper_id, "used_before": used, "at": row["at"]})
