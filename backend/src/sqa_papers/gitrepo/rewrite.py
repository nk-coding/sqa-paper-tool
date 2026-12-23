"""Pushes whose history does not build on ``main`` (docs/develop/git-bridge.md, "Replacing the history").

- **The first push** of an existing repository: while a project holds nothing but its starter files,
  ``main`` is hidden from pushers, so a plain ``git push`` creates it. :func:`set_aside` takes the
  server's own first snapshot off ``main`` for that.
- **Force pushes**, by project owners only (never through a share link): :func:`hold` keeps the old
  ``main`` under ``refs/backup/<n>`` before git runs, :func:`keep_replaced` adds the live state on top,
  so nothing that was there is lost, not even in a crash between the two; the history panel lists it
  and restores from it. After a push that replaced nothing, :func:`release` drops the reference.

Both run under the project's git lock, before the push reaches the live documents.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import bridge, git, tree
from . import repo as repo_mod
from .snapshot import collect

BACKUPS = "refs/backup/"
_COMMAND = re.compile(rb"^([0-9a-f]{40}) ([0-9a-f]{40}) ([^\x00\n]+)")
_MAX_COMMANDS = 64 * 1024  # the ref updates a push starts with; one is allowed (pre-receive)


def commands(body: Path) -> list[tuple[str, str, str]]:
    """``(old, new, ref)`` of the ref updates at the start of a ``receive-pack`` request (pkt-lines up to
    the first flush)."""
    with body.open("rb") as fh:
        data = fh.read(_MAX_COMMANDS)
    out, at = [], 0
    while at + 4 <= len(data):
        try:
            size = int(data[at:at + 4], 16)
        except ValueError:
            break
        if size < 4:  # flush
            break
        if m := _COMMAND.match(data[at + 4:at + size]):
            out.append((m.group(1).decode(), m.group(2).decode(), m.group(3).decode("utf-8", "replace")))
        at += size
    return out


def untouched(conn, project_id: str) -> bool:
    """Whether the project holds nothing but its template's starter files and nothing was ever pushed."""
    templates = bridge.optional("sqa_papers.projects.templates")
    if templates is None or conn.execute("SELECT 1 FROM git_pushes WHERE project_id = %s LIMIT 1",
                                         (project_id,)).fetchone():
        return False
    rows = conn.execute("SELECT id, path, kind FROM project_files WHERE project_id = %s"
                        " AND kind <> 'folder' AND generated IS NULL", (project_id,)).fetchall()
    if any(r["kind"] != "text" for r in rows):
        return False
    return templates.is_starter({r["path"]: lambda r=r: bridge.ydocs().read_text(conn, str(r["id"]))
                                 for r in rows})


def _keep(repo: Path, commit: str) -> str:
    taken = [int(n) for n in git.text(repo, "for-each-ref", "--format=%(refname:lstrip=2)", BACKUPS).split()]
    ref = f"{BACKUPS}{max(taken, default=0) + 1}"
    git.run(repo, "update-ref", ref, commit, git.ZERO)
    return ref


def set_aside(conn, repo: Path, project_id: str, body: Path) -> str | None:
    """Take ``main`` away when this push creates it in an untouched project; returns the old commit
    (:func:`put_back` restores it when the push fails)."""
    head = repo_mod.main_head(repo)
    creates = any(old == git.ZERO and ref == "refs/heads/main" for old, _new, ref in commands(body))
    if head is None or not creates or not untouched(conn, project_id):
        return None
    if git.text(repo, "rev-list", "--count", head) != "1":  # someone worked here and put it all back
        _keep(repo, head)
    git.run(repo, "update-ref", "-d", "refs/heads/main", head)
    return head


def put_back(repo: Path, head: str) -> None:
    if repo_mod.main_head(repo) is None:
        git.run(repo, "update-ref", "refs/heads/main", head, git.ZERO)


def drop_empty_folders(conn, project_id: str) -> None:
    """The template's folders whose files a first push replaced (git knows no empty folders)."""
    while conn.execute(
            "DELETE FROM project_files f WHERE f.project_id = %s AND f.kind = 'folder' AND NOT EXISTS"
            " (SELECT 1 FROM project_files c WHERE c.project_id = f.project_id"
            "  AND left(c.path, length(f.path) + 1) = f.path || '/')", (project_id,)).rowcount:
        pass
    conn.commit()


def replaced(repo: Path, before: str | None, after: str) -> bool:
    """Whether ``after`` does not build on ``before``: a force push."""
    return bool(before) and not git.succeeds(repo, "merge-base", "--is-ancestor", before, after)


def hold(repo: Path, before: str | None, body: Path) -> str | None:
    """Keep ``main`` before a push that may replace it → the ref."""
    moves = any(old == before and ref == "refs/heads/main" for old, _new, ref in commands(body))
    return _keep(repo, before) if before and moves else None


def release(repo: Path, ref: str) -> None:
    git.run(repo, "update-ref", "-d", ref)


def keep_replaced(conn, repo: Path, project_id: str, ref: str, before: str, after: str, who: str) -> None:
    """Add the live state (edits not committed yet included) to the replaced history ``ref`` holds."""
    message = f"State before the force push of {after[:8]} by {who}\n"
    commit = git.text(repo, "commit-tree", tree.build(repo, collect(conn, project_id)), "-p", before,
                      input=message.encode(), env={"GIT_AUTHOR_NAME": git.COMMITTER[0],
                                                   "GIT_AUTHOR_EMAIL": git.COMMITTER[1]})
    git.run(repo, "update-ref", ref, commit, before)


def backups(repo: Path) -> list[str]:
    """The newest commit of every replaced history, the latest force push first."""
    out = git.text(repo, "for-each-ref", "--format=%(refname:lstrip=2) %(objectname)", BACKUPS)
    kept = [line.split() for line in out.splitlines()]
    return [sha for _n, sha in sorted(kept, key=lambda k: -int(k[0]))]
