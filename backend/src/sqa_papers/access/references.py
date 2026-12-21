"""Citation markers resolved (ADR 12 §3–§5): which work a marker like "[34]" in an analysed paper
means, and whether that work is a paper of the project.

- ``references_of``: a paper's reference list, each entry with the project paper it is (``match``),
  found by DOI, then arXiv id, then normalised title plus year. Nothing is looked up outside; the match
  is computed on request from the project's own papers (cheap: one query), not stored.
- ``markers_of``: every marker of a paper with its boxes, for the hover card in a paper PDF.
- ``marker_label``: the marker as a reader writes it alone ("[43," of a list → "[43]").
- ``cited_works``: the works claim evidence sentences cite, for the checker's hint (§8).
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


def short_name(ref: dict) -> str:
    """"Vaswani et al., 2017" for a parsed reference (surname of the first author; "and" for two)."""
    surnames = [str(a).split()[-1] for a in ref.get("authors") or [] if str(a).split()]
    who = (surnames[0] if len(surnames) == 1 else f"{surnames[0]} and {surnames[1]}" if len(surnames) == 2
           else f"{surnames[0]} et al." if surnames else "")
    year = ref.get("year")
    return ", ".join(str(x) for x in (who, year) if x) or (ref.get("title") or "")[:60]


def cited_works(conn, project_id: str, evidence: list[dict]) -> list[dict]:
    """The works the claim's paper evidence cites in its own sentence ("[34] showed X", ADR 12 §8): one
    entry per evidence item and reference, ``{address, paper_id, item_key, marker, ref_key, name, title,
    year, in_project}`` (``in_project``: the project paper it is, ``{paper_id, ref}``, or None)."""
    cited = [e for e in evidence
             if e.get("type", "paper") == "paper" and e.get("citations") and e.get("file_id")]
    if not cited:
        return []
    papers = ProjectPapers(conn, project_id)
    lists: dict[str, dict[str, dict]] = {}
    out = []
    for e in cited:
        fid = str(e["file_id"])
        if fid not in lists:
            lists[fid] = {r["key"]: r for r in items.list_items(conn, fid, "reference")}
        seen = set()
        for c in e["citations"]:
            entry = lists[fid].get(c["ref_key"])
            if not entry or c["ref_key"] in seen:
                continue
            seen.add(c["ref_key"])
            ref = entry.get("reference") or {}
            hit = papers.match(ref)
            hit = hit if hit and hit["paper_id"] != str(e["paper_id"]) else None
            out.append({"address": e["address"], "paper_id": str(e["paper_id"]), "item_key": e["item_key"],
                        "marker": marker_label(c["marker"]), "ref_key": c["ref_key"], "name": short_name(ref),
                        "title": ref.get("title"), "year": ref.get("year"),
                        "in_project": {"paper_id": hit["paper_id"], "ref": hit["ref"]} if hit else None})
    return out
