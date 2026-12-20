"""The project's papers (``project_papers``, REORG §2) as the writing side and the agents need them.

- ``paper_ids``: the related work of a project, confidential papers included for every caller (ADR 10:
  the flag protects a paper's PDF and full text, not that it exists).
- ``holds`` / ``held``: is a paper (by id / any identifier) one of the project's?
- ``add_by_identifier``: add a paper by DOI/arXiv id/title through the core's
  :func:`sqa_papers.project_papers.add` (register, reuse or a private copy; imported lazily) and
  bring the managed ``sqa-refs.bib`` up to date.
"""

from __future__ import annotations

from .. import papers
from ..access.common import AccessError


def paper_ids(conn, project_id: str, *, ready_only: bool = False) -> list[str]:
    ready = " AND p.state = 'ready' AND p.current_file_id IS NOT NULL" if ready_only else ""
    return [str(r["paper_id"]) for r in conn.execute(
        "SELECT pp.paper_id FROM project_papers pp JOIN papers p ON p.id = pp.paper_id "
        f"WHERE pp.project_id = %s{ready} ORDER BY pp.added_at, pp.paper_id",
        (str(project_id),)).fetchall()]


def holds(conn, project_id: str | None, paper_id) -> bool:
    if not project_id or not paper_id:
        return False
    row = conn.execute("SELECT 1 FROM project_papers WHERE project_id = %s AND paper_id = %s",
                       (str(project_id), str(paper_id))).fetchone()
    return row is not None


def held(conn, project_id: str, identifier: str) -> dict | None:
    """The project's own paper for an identifier (any of the store rows the identifier names)."""
    for pid in papers.candidate_ids(conn, identifier, project_id):
        if holds(conn, project_id, pid):
            return papers.get(conn, pid)
    return None


def add_by_identifier(conn, project_id: str, identifier: str, *, user_id: str | None, source: str,
                      regenerate: bool = True, by_agent: bool = False) -> tuple[dict, bool]:
    """``(paper, added)`` for a DOI/arXiv id/title: the project's own paper, else a newly held one (no
    PDF yet = missing in Related work; added by an agent token, ``by_agent``: confidential). Nothing
    tells whether or where the paper exists elsewhere."""
    from .. import project_papers
    from . import refs

    raw = (identifier or "").strip()
    if not raw:
        raise AccessError("identifier is required", "invalid", 422)
    mine = held(conn, project_id, raw)
    if mine is not None:
        return mine, False
    try:
        added = project_papers.add(conn, str(project_id), raw, user_id=user_id, source=source,
                                   by_agent=by_agent)
    except papers.PaperError as exc:
        raise AccessError(str(exc), "bad_identifier", 400) from exc
    if regenerate:
        refs.regenerate(conn, project_id)
    return papers.get(conn, str(added.row["id"])), not added.already
