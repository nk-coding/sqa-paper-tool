"""Where an annotation came from: the git snapshot that shows an anchor's original passage.

An anchor stores the text it was first placed on (``original_quote``, ``original_path``, ``created_at``,
migration 030). This finds the commit of the project repository that holds that text in that file,
closest to the moment the anchor was made: the first snapshot at or after it (the live text is
snapshotted after edits), else the last one before it. The answer carries the text around the passage:
the whole file for the browser (shown in a read-only editor), a few lines for agents.
"""

from __future__ import annotations

from datetime import datetime

from ..access.common import AccessError
from ..gitrepo import history
from ..gitrepo import repo as repo_mod

MAX_COMMITS = 300  # commits of the file looked at
MAX_READS = 60  # file versions read while searching
CONTEXT_LINES = 8


def _row(conn, project_id: str, anchor_id: str) -> dict:
    row = conn.execute(
        "SELECT a.original_quote, a.created_at, coalesce(a.original_path, f.path) AS path "
        "FROM anchors a LEFT JOIN project_files f ON f.id = a.file_id "
        "WHERE a.id = %s AND a.project_id = %s", (anchor_id, project_id)).fetchone()
    if row is None:
        raise AccessError("Anchor not found", "not_found", 404)
    return row


def _candidates(commits: list[dict], created: datetime) -> list[dict]:
    """The file's commits from the anchor's moment onwards (oldest first), then those before it (newest
    first)."""
    def at(c: dict) -> datetime:
        return datetime.fromisoformat(c["at"])

    after = [c for c in reversed(commits) if at(c) >= created]
    before = [c for c in commits if at(c) < created]
    return (after + before)[:MAX_READS]


def excerpt(text: str, start: int, end: int, context: int | None = CONTEXT_LINES) -> dict:
    """The passage ``text[start:end]`` with up to ``context`` whole lines before and after it (``None``:
    the whole file)."""
    if context is None:
        return {"first_line": 1, "passage_line": text.count("\n", 0, start) + 1,
                "before": text[:start], "passage": text[start:end], "after": text[end:]}
    line_start = text.rfind("\n", 0, start) + 1
    before_lines = text[:line_start].split("\n")[:-1][-context:] if context else []
    before_from = line_start - sum(len(line) + 1 for line in before_lines)
    passage_line = text.count("\n", 0, start) + 1
    return {"first_line": passage_line - len(before_lines), "passage_line": passage_line,
            "before": text[before_from:start], "passage": text[start:end],
            "after": "\n".join(text[end:].split("\n")[:context + 1])}


def find(conn, project_id: str, anchor_id: str, context: int | None = CONTEXT_LINES) -> dict:
    """``{sha, at, path, first_line, passage_line, before, passage, after}`` of the snapshot that shows
    the anchor's original passage (``context``: lines around it, ``None`` = the whole file);
    ``AccessError`` 404 when no snapshot of the file holds it."""
    row = _row(conn, str(project_id), str(anchor_id))
    quote, path = row["original_quote"] or "", row["path"]
    repo = repo_mod.ensure(project_id)
    if quote and path:
        for commit in _candidates(history.log(repo, MAX_COMMITS, path), row["created_at"]):
            data = repo_mod.file_at(repo, commit["sha"], path)
            text = data.decode("utf-8", errors="replace") if data is not None else ""
            at = text.find(quote)
            if at >= 0:
                return {"sha": commit["sha"], "at": commit["at"], "path": path,
                        **excerpt(text, at, at + len(quote), context)}
    raise AccessError("No snapshot in the history shows this passage.", "not_in_history", 404)
