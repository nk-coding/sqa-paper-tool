"""The validation report of a project's groups (ADR 2 §7; docs/develop/claim-verification.md).

:func:`collect` gathers what the report says, :mod:`.report_formats` writes it as Markdown, LaTeX,
HTML or a zip with the cited excerpts under ``evidence/``. Per group: name, description, sign-off
(who, when, note, current or changed) and counts. Per claim: sentence, file:line, the people's review
(status, who, when, note), the checker's verdict and rationale, and every evidence item with its
address and version, kind, title, BibTeX key (papers) and the cited excerpt.

A report is made to leave the house (reviewers, a replication package), so it follows the external
rules whoever exports it (ADR 10): evidence of confidential papers and confidential sources is listed
with address, title, key, locator and version, but its excerpt is withheld (``excerpt_withheld``); the
checker's rationale appears only when the check is current, and on claims with confidential evidence
only when it quotes none of it (``review.quotes_none_of``, the rule for agent tokens). Reviewers appear by
display name. The report states the project's review rule (ADR 3 §5) and marks every self-verification
(the claim's author or last editor verified it) and self-sign-off, under any rule.
Share-link guests get no export: they read no paper text (ADR 10, answer 2), and a report quotes it.
"""

from __future__ import annotations

from datetime import UTC, datetime

from ..access.common import AccessError
from ..sources import names
from . import groups, refs, review, verify_queue

MAX_EXCERPT = 2000
UNGROUPED = "Ungrouped"


def person_name(person: dict | None) -> str | None:
    if not person:
        return None
    return person.get("display_name") or person.get("username")


def _page(locator) -> int | None:
    if isinstance(locator, dict):
        return locator.get("page")
    if isinstance(locator, list) and locator and isinstance(locator[0], dict):
        return locator[0].get("page")
    return None


def _excerpt(text) -> str:
    flat = " ".join(str(text or "").split())
    return flat if len(flat) <= MAX_EXCERPT else flat[:MAX_EXCERPT].rsplit(" ", 1)[0] + " …"


def paper_entry(e: dict, keys: dict[str, str]) -> dict:
    return {"type": "paper", "address": e["address"], "kind": e.get("kind"), "name": e.get("title"),
            "ref": e.get("paper_ref"), "version": e.get("file_version"),
            "bibtex_key": keys.get(str(e.get("paper_id"))), "page": _page(e.get("locator")),
            "url": None, "fetched_at": None, "state": "current", "lines": None,
            "excerpt": _excerpt(e.get("text"))}


LINE_KINDS = ("code", "data", "html")  # excerpts that keep their lines (code, rows, JSON, logs, HTML)


def _source_excerpt(e: dict) -> str:
    """Code, data and HTML static text keep their line breaks (cited lines, a table's header and rows
    `` | ``-joined, pretty JSON; cut at a line end); other kinds read as prose."""
    text = str(e.get("text") or "").rstrip()
    if e.get("kind") not in LINE_KINDS:
        return _excerpt(text)
    return text if len(text) <= MAX_EXCERPT else text[:MAX_EXCERPT].rsplit("\n", 1)[0] + "\n…"


def image_note(locator: dict) -> str:
    """What an image item says instead of an excerpt: the cited rectangle and the image's size."""
    (x0, y0, x1, y1), size = (locator.get("rects") or [[0, 0, 0, 0]])[0], locator.get("image") or {}
    whole = f"{size.get('width', '?')}×{size.get('height', '?')} px"
    if [x0, y0] == [0, 0] and [x1, y1] == [size.get("width"), size.get("height")]:
        return f"The whole image ({whole}); an image has no text, the crop shows what is cited."
    return (f"Image region {x1 - x0}×{y1 - y0} px at ({x0}, {y0}) of a {whole} image; an image has no "
            "text, the crop shows what is cited.")


def source_entry(e: dict) -> dict:
    """Source evidence (``src:<key>@<version>#<selector>``, ADR 2 §2) as ``evidence.for_claims`` gives it:
    the project path or name, version ``v<seq>`` (the address carries the hash), the selector as
    ``lines`` (any selector: ``L3-L5``, ``row:3-7``, ``key:/rq1``) and the cited span. Web fields
    (``url``, ``fetched_at``) arrive with the web kind. Images have a note for an excerpt and ``image``
    (version id, box) for the crop the HTML and the zip show."""
    seq = e.get("version_seq")
    image = e.get("kind") == "image" and (e.get("locator") or {}).get("kind") == "rect"
    out = {"type": "source", "address": e["address"], "kind": e.get("kind"),
           "name": e.get("path") or names.full(e.get("name"), e.get("detail")) or e.get("source_key"),
           "ref": e.get("source_key"),
           "version": f"v{seq}" if seq else e.get("version"), "bibtex_key": None, "page": None,
           "url": e.get("url"), "fetched_at": e.get("fetched_at"), "state": e.get("state") or "current",
           "lines": _where(e), "excerpt": image_note(e["locator"]) if image else _source_excerpt(e)}
    if image and not e.get("confidential"):
        out["image"] = {"version_id": str(e["version_id"]), "box": e["locator"]["rects"][0]}
    return out


def _where(e: dict) -> str | None:
    """Where in the source: the selector; for HTML artefacts the element, and that only its static text
    was cited (what a reader sees before the page's scripts run); for images the rect or the whole."""
    selector = e.get("selector") or None
    if e.get("kind") == "image":
        return selector or "whole image"
    if e.get("kind") != "html":
        return selector
    return f"element #{selector[3:]}, static text" if selector else "whole page, static text"


def evidence_entry(e: dict, keys: dict[str, str]) -> dict:
    is_source = bool(e.get("source_key")) or str(e.get("address") or "").startswith("src:")
    return source_entry(e) if is_source else paper_entry(e, keys)


def _withheld(entry: dict) -> dict:
    """A confidential item in the report: where it is, never its text or pixels."""
    return {**entry, "excerpt": "", "excerpt_withheld": True, "image": None}


def _rationale(check: dict, evidence: list[dict]) -> str | None:
    """The checker's rationale when current; with confidential evidence only if it is all paper text
    and the rationale quotes none of it."""
    text = check.get("rationale") if check and not check.get("stale") else None
    secret = [e for e in evidence if e.get("confidential")]
    if not text or not secret:
        return text
    texts = [str(e.get("text") or "") for e in secret]
    return text if review._filterable(evidence) and review.quotes_none_of(text, texts) else None


def claim_entry(c: dict, keys: dict[str, str]) -> dict:
    """One claim of the report: every evidence item, confidential ones without their excerpt."""
    evidence = c.get("evidence") or []
    check = c.get("check") or {}
    current = bool(check) and not check.get("stale")
    anchor, review_ = c.get("anchor") or {}, c.get("review") or {}
    return {"id": str(c["id"]), "sentence": anchor.get("quote") or "", "path": anchor.get("path"),
            "line": (c.get("context") or {}).get("line"), "anchor_state": anchor.get("state"),
            "review": {"status": review_.get("status") or "unverified", "note": review_.get("note") or "",
                       "by": person_name(review_.get("by")), "at": review_.get("at"),
                       "self": bool(review_.get("self"))},
            "check": {"verdict": groups.verdict_of(c), "rationale": _rationale(check, evidence),
                      "checked_at": check.get("checked_at") if current else None},
            "evidence": [_withheld(evidence_entry(e, keys)) if e.get("confidential")
                         else evidence_entry(e, keys) for e in evidence]}


def _group_part(g: dict, members: list[dict], keys: dict[str, str]) -> dict:
    """One part of the report; ``signoff`` is None for the ungrouped claims (nobody signs them off)."""
    signoff = g["signoff"]
    return {"id": str(g["id"]) if g.get("id") else None, "name": g["name"], "description": g["description"],
            "signoff": signoff and {"status": signoff["status"], "note": signoff["note"],
                                    "by": person_name(signoff.get("by")), "at": signoff.get("at"),
                                    "self": bool(signoff.get("self")), "rule": signoff.get("rule")},
            "progress": groups.progress(members), "claims": [claim_entry(c, keys) for c in members]}


def _ungrouped() -> dict:
    return {"id": None, "name": UNGROUPED, "description": "", "signoff": None}


def _pin_images(conn, parts: list[dict]) -> None:
    """Give every image entry the sha256 of its version, so the formats can crop without a database."""
    entries = [e for g in parts for c in g["claims"] for e in c["evidence"] if e.get("image")]
    if not entries:
        return
    rows = conn.execute("SELECT id, sha256 FROM source_versions WHERE id = ANY(%s::uuid[])",
                        ([e["image"]["version_id"] for e in entries],)).fetchall()
    shas = {str(r["id"]): r["sha256"] for r in rows}
    for e in entries:
        e["image"]["sha256"] = shas.get(e["image"]["version_id"])


def collect(conn, project_id: str, group: str | None = None) -> dict:
    """The report of one group (``group``: id or name) or of every group in order (then the ungrouped
    claims follow as a last part, if there are any). Claims in reading order."""
    title = conn.execute("SELECT title, review_rule FROM projects WHERE id = %s",
                         (str(project_id),)).fetchone()
    if title is None:
        raise AccessError("Project not found", "not_found", 404)
    items = [i for i in verify_queue.queue(conn, project_id)["items"] if i["type"] == "claim"]
    by_group = groups.members_by_group(items)
    listed = groups.list_groups(conn, project_id)["groups"]
    if group:
        wanted = str(groups.group_row(conn, project_id, group)["id"])
        listed = [g for g in listed if str(g["id"]) == wanted]
    keys = refs.managed_keys(conn, project_id)
    parts = [_group_part(g, by_group.get(str(g["id"]), []), keys) for g in listed]
    if not group and by_group.get(None):
        parts.append(_group_part(_ungrouped(), by_group[None], keys))
    _pin_images(conn, parts)
    return {"project": title["title"], "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "scope": "group" if group else "all", "review_rule": title["review_rule"], "groups": parts}
