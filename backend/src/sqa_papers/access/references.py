"""Citation markers resolved (ADR 12 §3–§5): which work a marker like "[34]" in an analysed paper
means, and whether that work is a paper of the project.

- ``references_of``: a paper's reference list, each entry with the project paper it is (``match``),
  found by DOI, then arXiv id, then normalised title plus year. Nothing is looked up outside; the match
  is computed on request from the project's own papers (cheap: one query), not stored.
- ``markers_of``: every marker of a paper with its boxes, for the hover card in a paper PDF.
- ``marker_label``: the marker as a reader writes it alone ("[43," of a list → "[43]").
"""

from __future__ import annotations

import re

from ..ingest.grobid import _clean_arxiv
from . import items

_TITLE_MIN = 12  # a normalised title shorter than this matches nothing (too generic)


def marker_label(marker: str) -> str:
    """A piece of a printed list or range ("[43,", "46,", "42]") as it reads on its own ("[43]");
    an author-year marker keeps its words ("(Smith et al., 2020" → "Smith et al., 2020")."""
    core = re.sub(r"^[\s\[(,;]+|[\s\]),;.]+$", "", marker or "")
    if not core:
        return (marker or "").strip()
    return f"[{core}]" if re.fullmatch(r"[\d\s,–—-]+[a-z]?", core) else core


def _title_key(title: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def _doi_key(doi: str | None) -> str:
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", (doi or "").strip().lower())


class ProjectPapers:
    """The project's papers by DOI, arXiv id and title (with year), for matching references."""

    def __init__(self, conn, project_id: str) -> None:
        rows = conn.execute(
            "SELECT p.id, p.ref, p.title, p.year, p.doi, p.arxiv_id FROM project_papers pp "
            "JOIN papers p ON p.id = pp.paper_id WHERE pp.project_id = %s", (str(project_id),)).fetchall()
        self.by_doi: dict[str, dict] = {}
        self.by_arxiv: dict[str, dict] = {}
        self.by_title: dict[str, list[dict]] = {}
        for r in rows:
            paper = {"paper_id": str(r["id"]), "ref": r["ref"], "title": r["title"], "year": r["year"]}
            if r["doi"]:
                self.by_doi[_doi_key(r["doi"])] = paper
            if r["arxiv_id"]:
                self.by_arxiv[(_clean_arxiv(r["arxiv_id"]) or r["arxiv_id"]).lower()] = paper
            if len(key := _title_key(r["title"])) >= _TITLE_MIN:
                self.by_title.setdefault(key, []).append(paper)

    def match(self, ref: dict | None) -> dict | None:
        """The project paper a parsed reference is, with how it was found, or None."""
        if not ref:
            return None
        if (doi := _doi_key(ref.get("doi"))) and doi in self.by_doi:
            return {**self.by_doi[doi], "how": "doi"}
        if (arxiv := (_clean_arxiv(ref.get("arxiv")) or "").lower()) and arxiv in self.by_arxiv:
            return {**self.by_arxiv[arxiv], "how": "arxiv"}
        year = ref.get("year")
        for paper in self.by_title.get(_title_key(ref.get("title")), []):
            if not year or not paper["year"] or abs(int(year) - int(paper["year"])) <= 1:
                return {**paper, "how": "title"}
        return None


def references_of(conn, project_id: str, file_id: str, paper_id: str) -> list[dict]:
    """A paper's reference list, each entry with ``match`` (the project paper it is, never itself)."""
    papers = ProjectPapers(conn, project_id)
    out = []
    for entry in items.list_items(conn, file_id, "reference"):
        hit = papers.match(entry.get("reference"))
        out.append({**entry, "match": hit if hit and hit["paper_id"] != str(paper_id) else None})
    return out


def markers_of(conn, file_id: str) -> list[dict]:
    """Every citation marker of a paper with its page boxes: ``{sentence, ref_key, marker, label, page,
    rects}``, in reading order (a marker naming several references: one entry each)."""
    rows = conn.execute(
        "SELECT s.key AS sentence, r.key AS ref_key, c.marker, c.locator FROM item_citations c "
        "JOIN items s ON s.id = c.sentence_id JOIN items r ON r.id = c.ref_id "
        "WHERE c.file_id = %s ORDER BY s.ordinal, c.start_offset, r.ordinal", (file_id,)).fetchall()
    return [{"sentence": r["sentence"], "ref_key": r["ref_key"], "marker": r["marker"],
             "label": marker_label(r["marker"]), "page": (r["locator"] or {}).get("page"),
             "rects": (r["locator"] or {}).get("rects") or []} for r in rows]
