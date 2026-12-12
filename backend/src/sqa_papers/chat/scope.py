"""The chat's paper scope (its project's papers) and the ONE place that talks to ``sqa_papers.access``.

Stream D owns ``access``; the chat calls it as the internal principal (no excerpt caps, no budget,
confidential papers allowed). Everything the access layer returns is normalised here into plain
item dicts ``{paper_id, ref, title, key, kind, label, page, text, locator, section_key, score}`` so
the rest of the chat package does not depend on its exact shapes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .. import db

_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
_PIDX = re.compile(r"^P(\d+)$", re.I)


@dataclass
class Scope:
    name: str
    papers: list[dict] = field(default_factory=list)  # {id, ref, title, year, state, authors, ...}

    @property
    def ids(self) -> list[str]:
        return [str(p["id"]) for p in self.papers]

    def resolve(self, value: Any) -> dict:
        """A paper of the scope by ``P<n>``, uuid, ref (case-insensitive) or unique ref/title suffix."""
        text = str(value or "").strip()
        if not text:
            raise LookupError("paper is missing")
        m = _PIDX.match(text)
        if m and 1 <= int(m.group(1)) <= len(self.papers):
            return self.papers[int(m.group(1)) - 1]
        low = text.lower()
        for p in self.papers:
            if str(p["id"]) == low or str(p.get("ref") or "").lower() == low:
                return p
        hits = [p for p in self.papers if low in str(p.get("ref") or "").lower()]
        hits = hits or [p for p in self.papers if low in str(p.get("title") or "").lower()]
        if len(hits) == 1:
            return hits[0]
        raise LookupError(
            f"paper {text!r} is not in this chat's scope" if not hits else f"{text!r} is ambiguous"
        )


_PAPER_COLS = (
    "p.id, p.ref, p.title, p.year, p.state, p.authors, p.venue, p.doi, p.arxiv_id, p.current_file_id"
)


def load_scope(project_id: str, paper_ids: list[str] | None = None) -> Scope:
    """The project's papers (internal: confidential ones included), named after the project, with the
    project's managed citation keys. ``paper_ids`` narrows the scope to some of them."""
    with db.connection() as conn:
        row = conn.execute("SELECT title FROM projects WHERE id = %s", (str(project_id),)).fetchone()
        rows = conn.execute(
            f"SELECT {_PAPER_COLS}, k.key AS bibtex_key FROM project_papers pp "
            "JOIN papers p ON p.id = pp.paper_id "
            "LEFT JOIN project_bib_keys k ON k.project_id = pp.project_id AND k.paper_id = p.id "
            "AND k.source = 'managed' WHERE pp.project_id = %s "
            "ORDER BY p.year, p.title, p.id",
            (str(project_id),),
        ).fetchall()
    wanted = {str(p) for p in paper_ids or []}
    papers = [dict(r) for r in rows if not wanted or str(r["id"]) in wanted]
    return Scope(name=f"project {row['title']!r}" if row else "project", papers=papers)


# --------------------------------------------------------------------------- access adapter
# Stream D's service layer: ``access.items.*(conn, file_id, …)``, ``access.search.search_papers(conn,
# paper_ids, query, k)`` / ``search_file(conn, file_id, query, k)``, ``access.verify.verify(paper,
# file_id, claim)``. All calls are made as the internal principal (no caps, no budget, no audit).


def _as_list(res: Any, *keys: str) -> list:
    if res is None:
        return []
    if isinstance(res, list):
        return res
    if isinstance(res, dict):
        for k in keys:
            if isinstance(res.get(k), list):
                return res[k]
        return [res]
    return list(res)


def _page(it: dict) -> int | None:
    loc = it.get("locator") or {}
    page = it.get("page") or (loc.get("page") if isinstance(loc, dict) else None) or it.get("page_from")
    try:
        return int(page) if page is not None else None
    except (TypeError, ValueError):
        return None


def norm_item(it: Any, paper: dict) -> dict:
    """An access-layer result (dict or object) as the chat's plain item dict."""
    if not isinstance(it, dict):
        it = dict(getattr(it, "__dict__", {}) or {})
    loc = it.get("locator") or (
        {"page": it.get("page"), "rects": it.get("rects")} if it.get("rects") else None
    )
    return {
        "paper_id": str(it.get("paper_id") or paper.get("id")),
        "ref": it.get("ref") or paper.get("ref"),
        "title": paper.get("title"),
        "key": it.get("key") or it.get("item_key") or "?",
        "kind": it.get("kind") or "sentence",
        "label": it.get("label")
        or it.get("section_label")
        or it.get("section_key")
        or it.get("section")
        or "",
        "page": _page(it),
        "text": it.get("text") or it.get("caption") or it.get("quote") or it.get("snippet") or "",
        "locator": loc,
        "section_key": it.get("section_key") or it.get("section"),
        "score": it.get("score"),
        "data": it.get("data"),
    }


def _file_id(paper: dict) -> str:
    fid = paper.get("current_file_id")
    if not fid:
        raise LookupError(f"{paper.get('ref')} has no analysed PDF yet")
    return str(fid)


def search(scope: Scope, query: str, k: int, paper: dict | None = None) -> list[dict]:
    from ..access import search as s

    by_id = {str(p["id"]): p for p in scope.papers}
    with db.connection() as conn:
        if paper:
            hits = s.search_file(conn, _file_id(paper), query, k)
        else:
            ids = [str(p["id"]) for p in scope.papers if p.get("current_file_id")]
            hits = s.search_papers(conn, ids, query, k)
    return [norm_item(h, by_id.get(str(_get(h, "paper_id")), paper or {})) for h in _as_list(hits, "hits")]


def _get(obj: Any, key: str) -> Any:
    return obj.get(key) if isinstance(obj, dict) else getattr(obj, key, None)


def outline(paper: dict) -> list[dict]:
    from ..access import items

    with db.connection() as conn:
        res = items.outline(conn, _file_id(paper))
    return [norm_item(x, paper) for x in _as_list(res, "outline", "sections")]


def list_items(paper: dict, kind: str) -> list[dict]:
    from ..access import items

    with db.connection() as conn:
        res = items.list_items(conn, _file_id(paper), kind)
    return [norm_item(x, paper) for x in _as_list(res, "items")]


def get_item(paper: dict, key: str) -> dict:
    from ..access import items

    with db.connection() as conn:
        return norm_item(items.get_item(conn, _file_id(paper), key), paper)


def passage(paper: dict, key: str, around: int) -> list[dict]:
    from ..access import items

    with db.connection() as conn:
        res = items.sentence_window(conn, _file_id(paper), key, around)
    return [norm_item(x, paper) for x in _as_list(res, "items", "sentences")]


def section_items(paper: dict, section_key: str) -> list[dict]:
    """Paragraph items of a section and its subsections, in reading order (stream B's ``items``)."""
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT key, kind, label, text, locator, section_key FROM items WHERE file_id = %s "
            "AND kind = 'paragraph' AND (section_key = %s OR section_key LIKE %s) ORDER BY ordinal, id",
            (_file_id(paper), section_key, section_key + ".%"),
        ).fetchall()
    return [norm_item(dict(r), paper) for r in rows]


def verify_claim(paper: dict, claim: str) -> dict:
    from ..access import verify

    res = verify.verify(paper, _file_id(paper), claim)
    return res if isinstance(res, dict) else dict(getattr(res, "__dict__", {}) or {})
