"""Agent tools for linking sentences to evidence and following their verification
(docs/develop/claim-verification.md, docs/agents/mcp.md "Linking evidence while writing").

Registered in the one tool registry of :mod:`.tools` (MCP and REST alike; imported at its end).
An agent links every sentence it writes that states something about the literature, reads the
checker's verdicts and the people's review states and notes, fixes rejected or unsupported links and
asks for a new check. It marks passages that still need evidence and removes such marks, as members do
(``writing.statements``). There is deliberately no tool that sets a review state: only people verify
(guard ``test_verify_agents_can_read_but_never_set_verified.py``).
"""

from __future__ import annotations

from ..sources.address import is_source_address
from .common import AccessError, Viewer
from .tools import Result, _project, _project_result, tool
from .visibility import is_guest

LINK_RULE = ("Link EVERY sentence you write that states something about the literature (what other work "
             "did, found or claimed), cited or not: a person verifies each link in the Verify mode. Anchor "
             "the claim on what its evidence supports: where a citation backs one term or clause, that "
             "clause with its cite (e.g. 'chaos engineering~\\cite{k}: it injects production faults into a "
             "running system', not the sentence that applies it to your own tool).")
MAX_EVIDENCE = 12


def _addresses(evidence: list[str] | str | None) -> list[str]:
    items = [evidence] if isinstance(evidence, str) else list(evidence or [])
    out = [str(a).strip() for a in items if str(a).strip()]
    if not out or any("#" not in a and not is_source_address(a) for a in out):
        raise AccessError("evidence: one or more item addresses ref#key (e.g. arxiv:2401.01234#s:12) or "
                          "source addresses (src:<key>#L10-L42, file:<path>#L10-L42)", "invalid", 422)
    if len(out) > MAX_EVIDENCE:
        raise AccessError(f"at most {MAX_EVIDENCE} evidence items per call", "invalid", 422)
    return list(dict.fromkeys(out))


def _claim_for(conn, who, path: str, quote: str | None, start: int | None, end: int | None) -> str:
    from ..writing import agent, claims
    from ..writing import project as P

    if quote:
        return agent.claim_at(conn, who, path, quote)
    if start is None or end is None:
        raise AccessError("give `quote` (exact, unique text of the sentence) or `start` and `end`",
                          "invalid", 422)
    row = P.text_file(conn, who.project_id, path=path)
    found = claims.covering(conn, who.project_id, str(row["id"]), int(start), int(end))
    if found:
        return found
    return str(claims.create(conn, who, file_id=str(row["id"]), start=int(start), end=int(end))["id"])


def _brief_claim(conn, who, claim_id: str) -> dict:
    """The claim as this caller may see it (the claims view decides which evidence that is)."""
    from ..writing import claims

    c = claims.get_claim(conn, who.project_id, claim_id, **claims.views(who))
    a = c.get("anchor") or {}
    return {"claim": str(c["id"]), "path": a.get("path"), "sentence": a.get("quote"),
            "evidence": [e["address"] for e in c["evidence"]], "review": c["review"], "check": c["check"]}


@tool("link_evidence", "projects:write",
      "Link a passage of a .tex file to its evidence: `quote` = the exact text the evidence supports (the "
      "sentence, or the clause a citation is attached to), unique in the "
      "file (or `start`/`end` offsets), `evidence` = item addresses ref#key from the project's papers (find "
      "them with search_papers / search_paper / find_statement) or source spans src:<key>#L10-L42 / "
      "file:<path>#L10-L42 (code, notes: list_sources, read_source). Creates the claim (or adds to the claim "
      "already covering the text) and queues the checker. " + LINK_RULE
      + " Returns the claim with its review state.")
def link_evidence(conn, viewer: Viewer, path: str, evidence: list[str], quote: str | None = None,
                  start: int | None = None, end: int | None = None, note: str = "") -> Result:
    from ..writing import claims

    _row, who = _project(conn, viewer, "editor")
    refs = _addresses(evidence)
    claim_id = _claim_for(conn, who, path, quote, start, end)
    for ref in refs:
        claims.add_evidence(conn, who, claim_id, ref, None, note)
    return _project_result(who, _brief_claim(conn, who, claim_id))


@tool("mark_needs_evidence", "projects:write",
      "Mark a passage of a text file as needing evidence: `quote` = its exact text, unique in `path`; "
      "`note` (optional) = why, or what evidence is missing. It is listed in the Verify queue (filter "
      "unsupported) until claims with evidence cover it (link_evidence). Nothing is marked automatically: "
      "mark what you cannot back yet instead of leaving it unlinked. The same passage marked again returns "
      "the existing mark.")
def mark_needs_evidence(conn, viewer: Viewer, path: str, quote: str, note: str = "") -> Result:
    from ..writing import statements
    from .project_tools.common import text_offset

    _row, who = _project(conn, viewer, "commenter")
    row, start, end = text_offset(conn, who, path, quote)
    out = statements.mark(conn, who, file_id=str(row["id"]), start=start, end=end, note=note)
    return _project_result(who, _brief_mark(out))


@tool("remove_needs_evidence", "projects:write",
      "Remove a needs-evidence mark (`statement` = its id from list_claim_reviews or mark_needs_evidence), "
      "e.g. when the passage describes your own work and needs no evidence. The text stays. `reason` is "
      "kept in the audit log.")
def remove_needs_evidence(conn, viewer: Viewer, statement: str, reason: str = "") -> Result:
    from ..writing import statements

    _row, who = _project(conn, viewer, "commenter", manuscript=False)
    statements.remove(conn, who, statement)
    return _project_result(who, {"statement": statement, "removed": True, "reason": reason})


@tool("dismiss_checker_proposal", "projects:write",
      "Dismiss the evidence the checker proposes for a `partly` claim (`check.proposal` in "
      "list_claim_reviews: an item that, together with the linked evidence, supports the sentence). "
      "The checker never proposes or attaches that item again for this claim. To take the proposal "
      "instead, add it with add_claim_evidence (paper = its address). `reason` is kept in the audit log.")
def dismiss_checker_proposal(conn, viewer: Viewer, claim: str, reason: str = "") -> Result:
    from ..writing import link_check

    _row, who = _project(conn, viewer, "commenter")
    out = link_check.dismiss_proposal(conn, who, claim)
    return _project_result(who, {**out, "reason": reason})


def _brief_mark(mark: dict) -> dict:
    a = mark.get("anchor") or {}
    return {"statement": str(mark["id"]), "path": a.get("path"), "sentence": a.get("quote"),
            "note": mark.get("note") or "", "existing": mark.get("existing", False)}


@tool("list_claim_reviews", "projects:read",
      "The Verify queue in reading order: every claim (sentence ↔ evidence) with the people's review "
      "state (unverified | verified | rejected | changed = edited since the review | orphaned = its "
      "sentence was deleted, never counted as verified: reattach_claim or delete_claim) and note, and the "
      "checker's verdict (supports | partly | does_not_support | cannot_judge, decisive evidence), plus "
      "passages marked as needing evidence that no claim with evidence covers yet (type statement, with "
      "the mark's note and who set it). `filter`: open "
      "(default) | unverified | changed | orphaned | rejected | verified | disagrees | unsupported | all; "
      "`ids` limits the items (not the counts) to these claims/statements; `group` (a validation group's id "
      "or name, or 'none' = ungrouped) limits items and counts to one group; `start_line`/`end_line` (with "
      "`path`) limit the items to passages that touch these lines, e.g. the paragraph you just edited "
      "(counts stay those of the path). Fix rejected "
      "ones as their note says (rewrite the sentence or replace_claim_evidence). " + LINK_RULE)
def list_claim_reviews(conn, viewer: Viewer, filter: str = "open", path: str | None = None,
                       ids: list[str] | None = None, group: str | None = None,
                       start_line: int | None = None, end_line: int | None = None) -> Result:
    from ..writing import groups, verify_queue

    _row, who = _project(conn, viewer, manuscript=False)
    if filter not in verify_queue.FILTERS:
        raise AccessError(f"filter must be one of {', '.join(verify_queue.FILTERS)}", "invalid", 422)
    if ids is not None and len(ids) > verify_queue.MAX_IDS:
        raise AccessError(f"at most {verify_queue.MAX_IDS} ids", "invalid", 422)
    if group and group != "none":
        group = str(groups.group_row(conn, who.project_id, group)["id"])
    if (start_line is not None or end_line is not None) and not path:
        raise AccessError("start_line and end_line need a path", "invalid", 422)
    out = verify_queue.queue(conn, who.project_id, external=viewer.external,
                             guest=is_guest(viewer), flt=filter, path=path, ids=ids, group=group)
    items = [i for i in out["items"] if _on_lines(i, start_line, end_line)]
    return _project_result(who, {"filter": filter, "counts": out["counts"],
                                 "items": [_compact(i) for i in items]})


def _on_lines(item: dict, start: int | None, end: int | None) -> bool:
    """Whether the item's passage touches lines ``start``–``end`` (1-based, inclusive; open ends)."""
    if start is None and end is None:
        return True
    ctx = item.get("context") or {}
    first, last = ctx.get("line"), ctx.get("end_line") or ctx.get("line")
    if first is None:  # orphaned: no place in the file
        return False
    return (start is None or last >= start) and (end is None or first <= end)


def _compact(item: dict) -> dict:
    a, ctx = item.get("anchor") or {}, item.get("context") or {}
    base = {"type": item["type"], "id": str(item["id"]), "path": a.get("path"), "line": ctx.get("line"),
            "sentence": a.get("quote"), "anchor_state": a.get("state")}
    if item["type"] == "statement":
        return {**base, "note": item.get("note") or "", "written_via": item.get("written_via"),
                "set_by": (item.get("set_by") or {}).get("display_name"),
                "hint": "marked as needing evidence: link_evidence on it, or remove_needs_evidence if it "
                        "needs none"}
    check = item.get("check") or {}
    # The rationale tells the agent why a link fails; review._check_view already leaves it out
    # where the caller may not see it (confidential evidence, stale results, guests).
    brief = {"verdict": check.get("verdict"), "stale": check.get("stale"),
             "rationale": check.get("rationale"),
             "decisive": (check.get("decisive") or {}).get("address"), "added": check.get("added"),
             **({"proposal": check["proposal"]} if check.get("proposal") else {}),
             **({"cites": [{"evidence": c["address"], "marker": c["marker"], "name": c["name"],
                            "in_project": (c.get("in_project") or {}).get("ref")} for c in check["cites"]]}
                if check.get("cites") else {})}
    out = {**base, "evidence": [e["address"] for e in item.get("evidence") or []], "review": item["review"],
           "check": brief if check else None, "created_via": item.get("created_via"),
           "group_id": item.get("group_id")}
    if item.get("proposals"):  # found in a cited work (find_cited_quotes): addresses only
        out["proposals"] = [{"id": p["id"], "address": p["address"], "score": p["score"]}
                            for p in item["proposals"]]
    if item["review"]["status"] == "orphaned":
        out["hint"] = "its sentence was deleted: reattach_claim to where the text is now, or delete_claim"
    elif out.get("proposals"):
        out["hint"] = ("passages of a cited work are proposed (proposals): read them with get_passage, "
                       "then add_claim_evidence with the address of each that holds, else "
                       "dismiss_evidence_proposal")
    elif check.get("proposal"):
        out["hint"] = ("the checker proposes check.proposal to close the gap: add_claim_evidence with its "
                       "address if it holds, else dismiss_checker_proposal")
    return out


@tool("request_claim_check", "projects:write",
      "Ask the checker to judge claims again now (ids from list_claim_reviews; empty = every claim whose "
      "sentence or evidence changed). It runs in the background: read list_claim_reviews afterwards.")
def request_claim_check(conn, viewer: Viewer, claims: list[str] | None = None) -> Result:
    from ..writing import claims as C
    from ..writing import link_check

    _row, who = _project(conn, viewer, "editor", manuscript=False)
    ids = [str(C.claim_row(conn, who.project_id, c)["id"]) for c in (claims or [])[:100]]
    job = link_check.enqueue(who.project_id, ids or None, conn=conn)
    return _project_result(who, {"queued": job is not None, "job_id": job, "claims": ids})


@tool("replace_claim_evidence", "projects:write",
      "Set a claim's evidence to exactly these addresses (ref#key, src:<key>#<selector>, file:<path>#…): "
      "missing ones are linked, others removed. Use it to fix a rejected or does_not_support link; the claim "
      "then shows as changed for the people who reviewed it and the checker runs again.")
def replace_claim_evidence(conn, viewer: Viewer, claim: str, evidence: list[str]) -> Result:
    from ..writing import claims
    from ..writing.evidence import detach_item, ident

    _row, who = _project(conn, viewer, "editor", manuscript=False)
    keep = set()
    for ref in _addresses(evidence):
        keep.add(ident(claims.add_evidence(conn, who, claim, ref, None)))
    current = claims.get_claim(conn, who.project_id, claim, **claims.views(who))["evidence"]
    for e in current:
        if ident(e) not in keep:
            detach_item(conn, claim, e)
    claims.changed(conn, who.project_id, claim, who)
    return _project_result(who, _brief_claim(conn, who, claim))


@tool("remove_claim_evidence", "projects:write",
      "Remove one evidence item from a claim: a paper address ref#key or a source address "
      "(src:<key>#<selector>, any version; file:<path>#<selector>).")
def remove_claim_evidence(conn, viewer: Viewer, claim: str, address: str) -> Result:
    from ..writing import claims

    _row, who = _project(conn, viewer, "editor", manuscript=False)
    claims.claim_row(conn, who.project_id, claim)
    claims.remove_evidence_item(conn, who, claim, address)
    return _project_result(who, _brief_claim(conn, who, claim))


@tool("update_claim", "projects:write",
      "Change a claim's kind (citation | free), cite keys or note.")
def update_claim(conn, viewer: Viewer, claim: str, kind: str | None = None,
                 cite_keys: list[str] | None = None, note: str | None = None) -> Result:
    from ..writing import claims

    _row, who = _project(conn, viewer, "editor", manuscript=False)
    claims.update(conn, who, claim, {"kind": kind, "cite_keys": cite_keys, "note": note})
    return _project_result(who, _brief_claim(conn, who, claim))


@tool("delete_claim", "projects:write", "Delete a claim (the sentence ↔ evidence link; the text stays).")
def delete_claim(conn, viewer: Viewer, claim: str) -> Result:
    from ..writing import claims

    _row, who = _project(conn, viewer, "editor", manuscript=False)
    claims.delete(conn, who, claim)
    return _project_result(who, {"claim": claim, "deleted": True})


@tool("reattach_claim", "projects:write",
      "Move a claim (orphaned, approximate, or on the wrong text) to a sentence: `path` + its exact unique "
      "`quote`. The claim keeps its evidence; changed text shows as changed to the people who reviewed it.")
def reattach_claim(conn, viewer: Viewer, claim: str, path: str, quote: str) -> Result:
    from ..writing import agent, claims
    from ..writing import project as P

    _row, who = _project(conn, viewer, "editor")
    row = P.text_file(conn, who.project_id, path=path)
    start = agent.find_unique(P.read_text(conn, row["id"]), quote)
    claims.reattach(conn, who, claim, file_id=str(row["id"]), start=start, end=start + len(quote))
    return _project_result(who, _brief_claim(conn, who, claim))
