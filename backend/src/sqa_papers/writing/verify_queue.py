"""The Verify queue: every claim (sentence ↔ evidence link) and every uncovered needs-evidence mark of the
project in reading order (``doc_order``), each with a few source lines around its sentence, plus
counts and progress. The Verify mode, the ``list_claim_reviews`` agent tool and its filters share it.
"""

from __future__ import annotations

import bisect

from . import claims, doc_order, statements
from . import project as P
from .review import DISAGREES

AROUND = 3          # context lines before and after the sentence
MAX_LINE = 600
MAX_IDS = 200       # items one ``ids`` request may name
FILTERS = ("open", "unverified", "changed", "orphaned", "rejected", "verified", "disagrees", "unsupported",
           "all")


class _Lines:
    """A text split into lines once, with each line's start offset (many contexts per file)."""

    def __init__(self, text: str) -> None:
        self.lines = text.split("\n")
        self.starts = [0]
        for line in self.lines[:-1]:
            self.starts.append(self.starts[-1] + len(line) + 1)

    def line_of(self, offset: int) -> int:
        """1-based line number holding ``offset``."""
        return bisect.bisect_right(self.starts, offset)


def context(text: str | _Lines, start: int, end: int, around: int = AROUND) -> dict:
    """``{line, end_line, lines: [{no, text}]}``: the sentence's lines and ``around`` lines each side."""
    split = text if isinstance(text, _Lines) else _Lines(text)
    first, last = split.line_of(start), split.line_of(max(start, end - 1))
    lo, hi = max(1, first - around), min(len(split.lines), last + around)
    return {"line": first, "end_line": last,
            "lines": [{"no": n, "text": split.lines[n - 1][:MAX_LINE]} for n in range(lo, hi + 1)]}


def matches(item: dict, flt: str) -> bool:
    if flt == "all":
        return True
    if item["type"] == "statement":
        return flt in ("open", "unsupported")
    status = item["review"]["status"]
    check = item.get("check") or {}
    if status == "orphaned":  # its sentence is gone: only re-attaching it helps
        return flt in ("open", "orphaned")
    if flt == "open":
        return status in ("unverified", "changed")
    if flt == "disagrees":
        return check.get("verdict") in DISAGREES and not check.get("stale")
    if flt == "unsupported":
        return not item["evidence"]
    return status == flt


def _with_context(conn, project_id: str, items: list[dict]) -> None:
    texts: dict[str, _Lines] = {}
    for item in items:
        a = item.get("anchor") or {}
        fid = a.get("file_id")
        if not fid or a.get("state") == "orphaned":
            item["context"] = None
            continue
        if fid not in texts:
            texts[fid] = _Lines(P.read_text(conn, fid))
        item["context"] = context(texts[fid], a.get("start") or 0, a.get("end") or 0)


def counts(items: list[dict]) -> dict:
    out = {f: sum(1 for i in items if matches(i, f)) for f in FILTERS}
    claim_items = [i for i in items if i["type"] == "claim"]
    out.update(claims=len(claim_items), statements=len(items) - len(claim_items),
               done=sum(1 for i in claim_items if i["review"]["status"] == "verified"),
               reviewed_verified=sum(1 for i in claim_items if i["review"]["state"] == "verified"),
               reviewed_rejected=sum(1 for i in claim_items if i["review"]["state"] == "rejected"),
               changed_evidence_only=sum(1 for i in claim_items if _evidence_only(i)))
    return out


def _evidence_only(item: dict) -> bool:
    """A ``changed`` claim whose text is as reviewed: only its evidence moved on (one-step re-confirm)."""
    review = item["review"]
    return review["status"] == "changed" and (review.get("changed") or {}).get("text") is False


def in_group(item: dict, group: str) -> bool:
    """``group``: a group id, or ``none`` (ungrouped claims and the needs-evidence marks)."""
    gid = item.get("group_id") if item["type"] == "claim" else None
    return str(gid) == group if group != "none" else gid is None


def queue(conn, project_id: str, *, external: bool = False, guest: bool | None = None, flt: str = "all",
          path: str | None = None, ids: list[str] | None = None, group: str | None = None) -> dict:
    """``{items, counts}``; items are claims (``type: claim``, in the caller's claim view: ``external``,
    ``guest`` as for ``claims.list_claims``) and uncovered needs-evidence marks (``statement``). ``ids``
    limits the items (not the counts, which stay exact) to these claims and statements: the Verify mode
    updates the items an event names instead of reloading the queue. ``path`` and ``group`` (a validation
    group id or ``none``) limit items and counts alike."""
    rows = [{**c, "type": "claim"}
            for c in claims.list_claims(conn, project_id, external=external, guest=guest)]
    rows += [{**s, "type": "statement"} for s in statements.unsupported(conn, project_id)]
    key = doc_order.order_key(conn, project_id)

    def place(item: dict) -> tuple:
        a = item.get("anchor") or {}
        orphan = a.get("state") == "orphaned"
        return (int(orphan), key(a.get("file_id"), a.get("start")), 0 if item["type"] == "claim" else 1)

    rows.sort(key=place)
    if path:
        rows = [r for r in rows if (r.get("anchor") or {}).get("path") == path]
    if group:
        rows = [r for r in rows if in_group(r, group)]
    total = counts(rows)
    wanted = None if ids is None else set(map(str, ids))
    picked = [r for r in rows if matches(r, flt) and (wanted is None or str(r["id"]) in wanted)]
    _with_context(conn, project_id, picked)
    return {"items": picked, "counts": total, "filter": flt}
