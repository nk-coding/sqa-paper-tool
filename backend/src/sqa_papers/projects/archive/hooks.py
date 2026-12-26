"""Row changes the import makes before ids are rewritten (ADR 8 §2, §5).

- A review or sign-off whose person the import cannot name (unmatched, or an archive this instance
  cannot vouch for) is kept as ``review_original`` / ``signoff_original``, as a project copy keeps them
  (ADR 3 §7): shown with the name, never current. Nobody's name is put under a decision they did not make.
- Work that was running when the archive was made has no job any more: a running build ends as
  ``error``, a running chat turn as ``cancelled``, an analysis that had not finished as ``failed``.
- A hook may drop a row (``None``): a ``written_statements`` row of an archive made before migration 038
  (it has a ``state``) was recorded automatically, and those are gone (docs/develop/claim-verification.md).
- An uploaded source of an archive made before migration 042 has its detail split from its name, as that
  migration's data step does.
"""

from __future__ import annotations

from collections.abc import Callable

from ...sources import names
from ...sources.resolve import code

_REVIEW_RESET = {"review_state": "unverified", "review_note": "", "reviewed_by": None, "reviewed_at": None,
                 "review_fingerprint": None, "review_self": False, "review_rule": None}
_SIGNOFF_RESET = {"signoff_state": "none", "signoff_note": "", "signed_by": None, "signed_at": None,
                  "signoff_fingerprint": None, "signoff_self": False, "signoff_rule": None}


def _original(row: dict, state_col: str, note_col: str, by_col: str, at_col: str, people) -> dict:
    person = people.person(row.get(by_col))
    by = {"id": None, "username": person.get("username") or "",
          "display_name": person.get("display_name") or ""} if person else None
    return {"state": row.get(state_col), "note": row.get(note_col) or "", "by": by, "at": row.get(at_col),
            "project_id": None}


def _claims(row: dict, people) -> dict:
    if (row.get("review_state") or "unverified") != "unverified" and not people.named(row.get("reviewed_by")):
        original = _original(row, "review_state", "review_note", "reviewed_by", "reviewed_at", people)
        row = {**row, **_REVIEW_RESET, "review_original": original}
    return row


def _groups(row: dict, people) -> dict:
    if row.get("signoff_state") == "signed" and not people.named(row.get("signed_by")):
        original = _original(row, "signoff_state", "signoff_note", "signed_by", "signed_at", people)
        row = {**row, **_SIGNOFF_RESET, "signoff_original": original}
    return row


def _unfinished(column: str, running: tuple[str, ...], end: str, extra: dict | None = None):
    def hook(row: dict, _people) -> dict:
        return {**row, column: end, **(extra or {})} if row.get(column) in running else row
    return hook


def _statements(row: dict, _people) -> dict | None:
    return None if "state" in row else row


def _sources(row: dict, _people) -> dict:
    if row.get("origin") != "upload" or "detail" in row:
        return row
    name, detail = names.split(row.get("name"))
    fmt = code.language(name) if row.get("kind") == "code" else row.get("format")
    return {**row, "name": name, "detail": detail, "format": fmt}


HOOKS: dict[str, Callable[[dict, object], dict | None]] = {
    "claims": _claims,
    "validation_groups": _groups,
    "written_statements": _statements,
    "sources": _sources,
    "project_builds": _unfinished("status", ("running",), "error"),
    "chat_turns": _unfinished("status", ("running",), "cancelled"),
    "paper_files": _unfinished("status", ("queued", "processing"), "failed",
                               {"error": "the analysis had not finished when the project was exported"}),
    "papers": _unfinished("state", ("processing",), "failed"),
}
