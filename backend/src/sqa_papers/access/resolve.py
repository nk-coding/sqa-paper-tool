"""Identifier → paper for the access layer, through :mod:`.visibility`.

A paper the viewer may not see (other project, confidential for externals) resolves to
"not found", exactly like a paper that does not exist (no existence oracle). An identifier names
one row per project that holds the work (ADR 3 §2); a viewer bound to a project looks only at its
rows, otherwise the first one the viewer may see wins.
"""

from __future__ import annotations

from .. import papers
from .common import AccessError, Viewer, not_found
from .visibility import can_see_paper, first_visible, visible_ids_sql

_STATE_HINT = {
    "registered": "No PDF yet; a project member has to upload it (it shows as missing PDF in Related work).",
    "pdf_uploaded": "PDF uploaded, analysis queued.",
    "processing": "Analysis in progress; try again in a minute.",
    "failed": "Analysis failed; a human has to look at it.",
}


def visible(paper: dict | None, viewer: Viewer, conn=None) -> bool:
    """Whether ``viewer`` may see ``paper`` (prefer :func:`.visibility.can_see_paper` with your conn)."""
    if not paper:
        return False
    if conn is not None:
        return can_see_paper(conn, viewer, str(paper["id"]))
    from .. import db

    with db.connection() as own:
        return can_see_paper(own, viewer, str(paper["id"]))


def get_paper(conn, viewer: Viewer, identifier: str) -> dict:
    """The paper for any identifier (uuid, ref, alias, DOI/arXiv id or URL, exact title)."""
    scope = getattr(viewer, "project_id", None)
    pid = first_visible(conn, viewer, papers.candidate_ids(conn, str(identifier or ""), scope))
    paper = papers.get(conn, pid) if pid else None
    if not paper:
        raise not_found(f"Paper {identifier!r}")
    return paper


def require_ready(paper: dict) -> str:
    """The current file id of an analysed paper, else a 409 telling the agent what is missing."""
    if paper["state"] != "ready" or not paper.get("current_file_id"):
        hint = _STATE_HINT.get(paper["state"], "Not analysed.")
        raise AccessError(f"Paper {paper['ref']} is not ready: {hint}", "not_ready", 409)
    return str(paper["current_file_id"])


def state_hint(state: str) -> str:
    return _STATE_HINT.get(state, "Ready." if state == "ready" else "")


def find_papers(conn, viewer: Viewer, query: str, limit: int = 10) -> list[dict]:
    """Exact identifier/title match first, then a search over the papers ``viewer`` may see."""
    scope = getattr(viewer, "project_id", None)
    pid = first_visible(conn, viewer, papers.candidate_ids(conn, query, scope))
    if pid:
        return [papers.get(conn, pid)]
    return papers.list_papers(conn, q=query, limit=limit, within=visible_ids_sql(viewer))["items"]
