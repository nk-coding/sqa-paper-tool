"""The project's papers (``project_papers``, REORG §2) as the writing side and the agents need them.

- ``paper_ids``: the related work of a project — internal callers (members, the project chat) see
  every paper, external ones (agent tokens, share-link guests) only the non-confidential ones.
- ``holds`` / ``held``: is a paper (by id / any identifier) one of the project's, for this caller?
- ``add_by_identifier``: add a paper by DOI/arXiv id/title through the core's
  :func:`sqa_papers.project_papers.add` (register, reuse or a private copy; imported lazily) and
  bring the managed ``sqa-refs.bib`` up to date.
"""

from __future__ import annotations

from .. import papers
from ..access.common import AccessError


def paper_ids(conn, project_id: str, *, external: bool = False, ready_only: bool = False) -> list[str]:
    hidden = " AND NOT pp.confidential" if external else ""
    ready = " AND p.state = 'ready' AND p.current_file_id IS NOT NULL" if ready_only else ""
    return [str(r["paper_id"]) for r in conn.execute(
        "SELECT pp.paper_id FROM project_papers pp JOIN papers p ON p.id = pp.paper_id "
        f"WHERE pp.project_id = %s{hidden}{ready} ORDER BY pp.added_at, pp.paper_id",
        (str(project_id),)).fetchall()]


def holds(conn, project_id: str | None, paper_id, *, external: bool = False) -> bool:
    if not project_id or not paper_id:
        return False
    row = conn.execute("SELECT confidential FROM project_papers WHERE project_id = %s AND paper_id = %s",
                       (str(project_id), str(paper_id))).fetchone()
    return row is not None and not (external and row["confidential"])


def held(conn, project_id: str, identifier: str, *, external: bool = False) -> dict | None:
    """The project's own paper for an identifier (any of the store rows the identifier names);
    external callers never get a paper the project holds confidentially."""
    for pid in papers.candidate_ids(conn, identifier, project_id):
        if holds(conn, project_id, pid, external=external):
            return papers.get(conn, pid)
    return None


def add_by_identifier(conn, project_id: str, identifier: str, *, user_id: str | None, source: str,
                      external: bool = False, regenerate: bool = True,
                      by_agent: bool = False) -> tuple[dict, bool]:
    """``(paper, added)`` for a DOI/arXiv id/title: the project's own paper, else a newly held one (no
    PDF yet = missing in Related work; added by an agent token, ``by_agent``: confidential). External
    callers never reach a paper the project holds confidentially; nothing tells whether or where the
    paper exists elsewhere."""
    from .. import project_papers
    from . import refs

    raw = (identifier or "").strip()
    if not raw:
        raise AccessError("identifier is required", "invalid", 422)
    mine = held(conn, project_id, raw)
    if mine is not None:
        if external and not holds(conn, project_id, mine["id"], external=True):
            raise AccessError(f"Paper {raw!r} not found", "not_found", 404)
        return mine, False
    try:
        added = project_papers.add(conn, str(project_id), raw, user_id=user_id, source=source,
                                   by_agent=by_agent)
    except papers.PaperError as exc:
        raise AccessError(str(exc), "bad_identifier", 400) from exc
    if regenerate:
        refs.regenerate(conn, project_id)
    return papers.get(conn, str(added.row["id"])), not added.already
