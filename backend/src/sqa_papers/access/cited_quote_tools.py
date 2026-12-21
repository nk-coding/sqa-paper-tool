"""Agent tools for finding the passages of a cited work (ADR 12 §6–§7, ``writing.cited_quotes``):
parity with the reference card's *Add to Literature* in the readers and the proposals under a claim's
evidence (docs/develop/agent-parity.md).

Registered in the one tool registry of :mod:`.tools` (MCP and REST alike; imported at its end). A
search's result names passages by address only: their text is read with ``get_passage``, so a
confidential cited work reaches a token only as capped, budgeted excerpts (ADR 10).
"""

from __future__ import annotations

from .common import AccessError, Viewer
from .resolve import get_paper
from .tools import Result, _project, _project_result, tool


def _brief(search: dict, ref: str) -> dict:
    """A search with its passages as addresses (no text)."""
    result = search.get("result") or {}
    passages = [{"address": f"{ref}#{p['key']}", "page": p.get("page"), "score": p.get("score")}
                for p in result.get("passages") or []]
    return {"id": search["id"], "status": search["status"], "claim": search["claim_id"],
            "paper_id": search["paper_id"], "label": result.get("label"),
            "rationale": result.get("rationale"), "passages": passages, "error": search.get("error")}


@tool("find_cited_quotes", "projects:write",
      "Find the passages of a cited work that back a citing sentence. `paper` is an analysed project paper, "
      "`sentence` the key of one of its sentences (s:N) and `reference` the key (ref:M) of the entry its "
      "marker names (get_passage / list_references show both). The work is added to the project's "
      "Literature when it is not there yet (by DOI, else arXiv id, else title). With `claim` (an id from "
      "list_claim_reviews) the passages found become evidence proposals of that claim. A work without an "
      "analysed PDF makes the search wait (status waiting) until one is uploaded; else it runs (status "
      "running): follow it with get_cited_quotes.")
def find_cited_quotes(conn, viewer: Viewer, paper: str, sentence: str, reference: str,
                      claim: str | None = None) -> Result:
    from ..writing import cited_quotes

    _row, who = _project(conn, viewer, "editor", manuscript=False)
    citing = get_paper(conn, viewer, paper)
    out = cited_quotes.request(conn, who, who.project_id, str(citing["id"]), sentence, reference, claim)
    target = out["paper"] or {}
    paper_brief = {k: target.get(k) for k in ("id", "ref", "title", "state")}
    return _project_result(who, {"search": _brief(out["search"], target.get("ref", "")),
                                 "added": out["added"], "paper": paper_brief})


@tool("get_cited_quotes", "projects:read",
      "A search started with find_cited_quotes: status (waiting | running | done | failed), the judge's "
      "label and rationale, and the passages found as addresses (read them with get_passage). With a claim, "
      "they are its evidence proposals (list_claim_reviews: `proposals`).")
def get_cited_quotes(conn, viewer: Viewer, search: int) -> Result:
    from ..writing import cited_quotes

    _row, who = _project(conn, viewer, manuscript=False)
    row = cited_quotes.view(cited_quotes.get(conn, who.project_id, int(search)))
    ref = conn.execute("SELECT ref FROM papers WHERE id = %s", (row["paper_id"],)).fetchone()
    return _project_result(who, {"search": _brief(row, ref["ref"] if ref else "")})


@tool("dismiss_evidence_proposal", "projects:write",
      "Dismiss a passage proposed as evidence of a claim (`proposals` in list_claim_reviews, found in a "
      "cited work by find_cited_quotes): it is not proposed again. To take it instead, add_claim_evidence "
      "with its address. `reason` is kept in the audit log.")
def dismiss_evidence_proposal(conn, viewer: Viewer, claim: str, proposal: int, reason: str = "") -> Result:
    from ..writing import cited_quotes

    _row, who = _project(conn, viewer, "commenter")
    if not str(proposal).isdigit():
        raise AccessError("proposal is the number list_claim_reviews gives", "invalid", 422)
    cited_quotes.dismiss(conn, who.project_id, claim, int(proposal))
    return _project_result(who, {"claim": claim, "dismissed": int(proposal), "reason": reason})
