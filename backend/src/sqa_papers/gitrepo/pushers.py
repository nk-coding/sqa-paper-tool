"""Who pushed what (ADR 3 §9, docs/develop/git-bridge.md#history-restore-versions).

The author and ``Co-authored-by`` trailers of a pushed commit are whatever the pusher wrote. The
server records the authenticated pusher of every pushed range (``git_pushes``: user, token or share
link, ``old..new``) before applying it, and the history marks the commits of those ranges: their git
authors are shown as unverified, beside the pusher the server knows. Commits the server makes
(snapshots, restores, versions) carry authors it derived itself.
"""

from __future__ import annotations

from pathlib import Path

from . import git

MAX_PUSHES = 100  # the history looks at the newest pushes only
MAX_COMMITS = 100_000  # commits per pushed range it marks (a first push brings a whole history)


def record(conn, access, old: str | None, new: str) -> None:
    conn.execute("INSERT INTO git_pushes (project_id, old_sha, new_sha, user_id, token_id, share_link_id) "
                 "VALUES (%s, %s, %s, %s, %s, %s)",
                 (access.project_id, None if not old or old == git.ZERO else old, new, access.user_id,
                  access.token_id, access.share_link_id))


def _pusher(row: dict) -> dict:
    name = row.get("display_name") or row.get("username") or "?"
    if row.get("share_link_id"):
        return {"name": f"{name if row.get('user_id') else 'Guest'} (guest)", "via": "share_link"}
    agent = row.get("token_id") and row.get("token_kind") != "git"  # a personal git token is the person
    return {"name": f"{name} (agent)" if agent else name, "via": "token" if agent else "user"}


def pushed_commits(conn, repo: Path, project_id: str) -> dict[str, dict]:
    """sha → the pusher of the range that brought it (the newest push wins)."""
    rows = conn.execute(
        "SELECT p.old_sha, p.new_sha, p.user_id, p.token_id, p.share_link_id, u.display_name, u.username, "
        "t.kind AS token_kind FROM git_pushes p LEFT JOIN users u ON u.id = p.user_id "
        "LEFT JOIN api_tokens t ON t.id = p.token_id WHERE p.project_id = %s "
        "ORDER BY p.id DESC LIMIT %s", (str(project_id), MAX_PUSHES)).fetchall()
    out: dict[str, dict] = {}
    for row in rows:
        spec = f"{row['old_sha']}..{row['new_sha']}" if row["old_sha"] else row["new_sha"]
        try:
            shas = git.run(repo, "rev-list", f"--max-count={MAX_COMMITS}", spec).decode().split()
        except git.GitError:
            continue  # a range git no longer has (rewritten history): nothing to mark
        for sha in shas:
            out.setdefault(sha, _pusher(dict(row)))
    return out


def mark(commits: list[dict], pushed: dict[str, dict]) -> list[dict]:
    """``pushed_by`` and ``authors_verified`` on every commit of the log."""
    for c in commits:
        c["pushed_by"] = pushed.get(c["sha"])
        c["authors_verified"] = c["pushed_by"] is None
    return commits
