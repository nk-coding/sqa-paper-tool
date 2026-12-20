"""Who may see which paper (docs/REORG.md §3): papers are seen through the projects that hold them.

- A member (session user, internal) sees the papers of the projects they are a member of (any
  role, confidential ones included); with ``project_id`` set, only that project's papers.
- Agent tokens see the papers of *their* project, confidential ones included (decision 2026-12-11,
  docs/PLAN.md §10), as long as their user is still a member there. How much of a paper they get is
  :func:`whole_paper_allowed`: a non-confidential paper whole (full text, PDF), a confidential one
  only as capped, budgeted excerpts (:mod:`.budget`).
- Share-link guests see every paper of their link's project, confidential ones included (ADR 10: the
  flag protects the PDF and full text, which guests never get of any paper), signed in or not: a
  session never adds membership to a link (:func:`is_guest`).
- Every paper row belongs to one project (ADR 3 §2): another project never links it, so nothing of
  one project's papers reaches another (only the analysis of byte-identical uploads is reused).

Project sources (ADR 2) follow the same rules through the ``source_*`` twins below: everyone sees that
they exist; members read all, agent tokens confidential ones only as capped, budgeted excerpts
(:func:`whole_source_allowed`), share-link guests only open ones (``sources.service.content_refused``).

A viewer is anything with ``user_id``, ``project_id``, ``external`` and, for tokens, ``token_id``
(attributes or dict keys): :class:`~.common.Viewer`, a ``ProjectViewer``, or ``{"user_id": …, …}``.
``external`` comes from the one definition, :func:`~.common.is_external` (a token, a share link or
nobody signed in). An external viewer without ``token_id`` is treated as a guest (the safe side).
"""

from __future__ import annotations

from typing import Any

_NOTHING = ("SELECT NULL::uuid AS paper_id WHERE false", [])


def _get(viewer: Any, name: str, default=None):
    return viewer.get(name, default) if isinstance(viewer, dict) else getattr(viewer, name, default)


def _parts(viewer: Any) -> tuple[str | None, str | None, bool]:
    uid, pid, ext = _get(viewer, "user_id"), _get(viewer, "project_id"), _get(viewer, "external", False)
    return (str(uid) if uid else None), (str(pid) if pid else None), bool(ext)


def is_token(viewer: Any) -> bool:
    return bool(_get(viewer, "external", False) and _get(viewer, "token_id"))


def is_guest(viewer: Any) -> bool:
    """A share-link guest, signed in or not (any external viewer that is not an agent token)."""
    return bool(_get(viewer, "external", False)) and not is_token(viewer)


def is_confidential(conn, project_id: str | None, paper_id: str | None) -> bool:
    """The project holds the paper confidentially (unknown project or paper: True, the safe side)."""
    if not project_id or not paper_id:
        return True
    row = project_paper(conn, str(project_id), str(paper_id))
    return row is None or bool(row["confidential"])


def whole_paper_allowed(conn, viewer: Any, paper_id: str | None) -> bool:
    """May ``viewer`` get this paper whole (full text, PDF, no caps or budget)? Internal viewers: yes;
    agent tokens: for papers their project holds non-confidentially; guests: never."""
    if not _get(viewer, "external", False):
        return True
    if not is_token(viewer) or not can_see_paper(conn, viewer, paper_id):
        return False
    return not is_confidential(conn, _get(viewer, "project_id"), paper_id)


def visible_ids_sql(viewer: Any) -> tuple[str, list]:
    """``(sql, params)`` of a SELECT yielding the column ``paper_id`` of every paper ``viewer`` may see.

    Use as ``p.id IN (<sql>)``; params go in the same position."""
    user_id, project_id, external = _parts(viewer)
    if external:
        if not project_id:
            return _NOTHING
        sql = "SELECT pp.paper_id FROM project_papers pp WHERE pp.project_id = %s"
        params: list = [project_id]
        if is_token(viewer) and user_id:  # its user must still be a member of the token's project
            sql += (" AND EXISTS (SELECT 1 FROM project_members m WHERE m.project_id = pp.project_id"
                    " AND m.user_id = %s)")
            params.append(user_id)
        return sql, params
    if not user_id:
        return _NOTHING
    sql = ("SELECT pp.paper_id FROM project_papers pp JOIN project_members m"
           " ON m.project_id = pp.project_id AND m.user_id = %s")
    if project_id:
        return sql + " WHERE pp.project_id = %s", [user_id, project_id]
    return sql, [user_id]


def visible_paper_ids(conn, viewer: Any) -> list[str]:
    sql, params = visible_ids_sql(viewer)
    return [str(r["paper_id"]) for r in conn.execute(f"SELECT DISTINCT paper_id FROM ({sql}) v", params)]


def can_see_paper(conn, viewer: Any, paper_id: str | None) -> bool:
    if not paper_id:
        return False
    sql, params = visible_ids_sql(viewer)
    row = conn.execute(f"SELECT EXISTS (SELECT 1 FROM ({sql}) v WHERE v.paper_id = %s) AS ok",
                       [*params, str(paper_id)]).fetchone()
    return bool(row["ok"])


def first_visible(conn, viewer: Any, paper_ids: list[str]) -> str | None:
    """The first of ``paper_ids`` (in order) that ``viewer`` may see."""
    if not paper_ids:
        return None
    sql, params = visible_ids_sql(viewer)
    seen = {str(r["paper_id"]) for r in conn.execute(
        f"SELECT paper_id FROM ({sql}) v WHERE v.paper_id = ANY(%s::uuid[])", [*params, list(paper_ids)])}
    return next((pid for pid in paper_ids if pid in seen), None)


def project_paper(conn, project_id: str, paper_id: str) -> dict | None:
    """The ``project_papers`` row (confidential, note, source, …) or None if the project does not hold it."""
    return conn.execute(
        "SELECT project_id, paper_id, added_by, added_at, source, confidential, note, bibtex_key, entry"
        " FROM project_papers WHERE project_id = %s AND paper_id = %s",
        (str(project_id), str(paper_id)),
    ).fetchone()


# ── project sources (the twins of the paper rules above) ────────────────────────────────


def source_visible(viewer: Any, source: dict) -> bool:
    """The source exists for ``viewer``: not removed (confidential ones exist for everyone, ADR 10)."""
    return not source.get("removed_at")


def whole_source_allowed(viewer: Any, source: dict) -> bool:
    """May ``viewer`` get this source whole (all text, raw bytes, no caps or budget)? Internal viewers:
    yes; agent tokens and guests: open sources only."""
    if not _get(viewer, "external", False):
        return True
    return source_visible(viewer, source) and not source.get("confidential")
