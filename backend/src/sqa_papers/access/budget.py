"""Exposure caps for external agents (CLAUDE.md invariants, ADR 10).

Agent tokens get a paper their project holds **non-confidentially** whole: no caps, no budget (the
calls are still audited with their characters). **Confidential** project papers (and everything a
share-link guest reads) stay capped and budgeted, so no tool or pagination reassembles them:
per response: at most ``EXTERNAL_MAX_SENTENCES`` text pieces and ``EXTERNAL_MAX_CHARS``
characters. Per *user* and paper (summed over all of the user's tokens, so minting more
tokens buys nothing): at most ``EXTERNAL_BUDGET_CHARS_PER_PAPER`` characters of paper text in
any 24 h window, summed from ``audit_log.chars_returned``, and at most ``LIFETIME_SHARE`` (25 %) of the
paper's text over all time (ADR 3 §8; counted since the newest owner reset, ``excerpt_budget_resets``).
Everything that returns paper text is charged (:class:`Meter`): excerpts, ``verify_claim`` quotes,
rationale and dropped-evidence text, captions, table cells, equations, figure descriptions and the
abstract; figure pixels, outlines, verdict labels and the answers of ``ask_paper`` (:mod:`.ask`: in the
model's own words, checked against the paper's) are not. A field that no longer fits is withheld,
the rest of the answer stays. Check and charge happen under a per-user advisory lock
(:func:`lock_user`) in the tool call's transaction, together with the audit row the charge is summed
from, so parallel calls cannot overrun the budget. The lock is taken when a call first reads a budget
(:func:`left`, :func:`source_remaining`), not when the call starts: a call on open papers (no budget)
never waits for another, and a search's model calls (embedding, reranking) run before the lock, so one
slow call does not hold up the user's others. Internal viewers are never capped.

Confidential project sources (ADR 2) get the same caps per call and their own per-user per-source
24 h budget of the same size (``audit_log.source_id``): :func:`source_caps_for`; their version ``meta``
is charged against it too.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from ..config import settings
from .common import AccessError, Viewer


@dataclass(frozen=True)
class Caps:
    max_sentences: int
    max_chars: int
    remaining: int | None  # None = unlimited (internal viewer)


def used_chars(conn, user_id: str, paper_id: str) -> int:
    """Paper text handed to *any* token of ``user_id`` in the last 24 h."""
    row = conn.execute(
        "SELECT coalesce(sum(chars_returned), 0) AS used FROM audit_log "
        "WHERE user_id = %s AND token_id IS NOT NULL AND paper_id = %s "
        "AND at > now() - interval '24 hours'",
        (user_id, paper_id),
    ).fetchone()
    return int(row["used"])


LIFETIME_SHARE = 0.25  # of a confidential paper's text one user's tokens get over all time (ADR 3 §8)
_TEXT_KINDS = ["sentence", "caption", "table", "equation"]  # what "the paper's text" is measured on


def paper_text_chars(conn, paper_id: str) -> int:
    """Characters of the paper's current text layer: sentences, captions, tables and equations."""
    row = conn.execute(
        "SELECT coalesce(sum(length(i.text)), 0) AS n FROM papers p "
        "JOIN items i ON i.file_id = p.current_file_id WHERE p.id = %s AND i.kind = ANY(%s)",
        (paper_id, _TEXT_KINDS)).fetchone()
    return int(row["n"])


def lifetime_cap(conn, paper_id: str) -> int:
    return int(paper_text_chars(conn, paper_id) * LIFETIME_SHARE)


def lifetime_used(conn, user_id: str, paper_id: str) -> int:
    """Paper text handed to ``user_id``'s tokens since the newest reset of that user and paper. Rows of
    revoked tokens count as well."""
    row = conn.execute(
        "SELECT coalesce(sum(chars_returned), 0) AS used FROM audit_log WHERE user_id = %s AND paper_id = %s "
        "AND at > coalesce((SELECT max(at) FROM excerpt_budget_resets WHERE user_id = %s AND paper_id = %s), "
        "'-infinity'::timestamptz)", (user_id, paper_id, user_id, paper_id)).fetchone()
    return int(row["used"])


def lock_user(conn, viewer: Viewer) -> None:
    """Serialise budget check + charge of one user's external calls (until the transaction ends; taking
    it again in the same transaction is a no-op wait)."""
    if viewer.external:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("sqa-budget:" + str(viewer.user_id),))


def unlimited(conn, viewer: Viewer, paper_id: str | None) -> bool:
    """No caps and no budget: internal viewers, and tokens on non-confidential project papers."""
    from .visibility import whole_paper_allowed

    return not viewer.external or whole_paper_allowed(conn, viewer, paper_id)


def left(conn, viewer: Viewer, paper_id: str) -> tuple[int | None, str]:
    """``(chars left, which limit binds: "daily" | "lifetime")``; ``(None, "")`` = unlimited."""
    if unlimited(conn, viewer, paper_id):
        return None, ""
    lock_user(conn, viewer)  # held until the call's transaction ends, with the charge's audit row
    daily = settings.external_budget_chars_per_paper - used_chars(conn, viewer.user_id, paper_id)
    lifetime = lifetime_cap(conn, paper_id) - lifetime_used(conn, viewer.user_id, paper_id)
    return (max(0, lifetime), "lifetime") if lifetime < daily else (max(0, daily), "daily")


def remaining_chars(conn, viewer: Viewer, paper_id: str) -> int | None:
    """Budget left for ``viewer`` on a paper (the smaller of the 24 h and the lifetime rest); None =
    unlimited (see :func:`unlimited`)."""
    return left(conn, viewer, paper_id)[0]


EXHAUSTED = {
    "daily": "Text budget for this paper is used up for 24 h. ask_paper still answers any question about it, "
             "and figures, tables and verify_claim verdicts still work.",
    "lifetime": "The lifetime text budget for this paper (25 % of its text) is used up. ask_paper "
                "still answers any question about it, and figures and verify_claim verdicts still work; the "
                "project owner can reset the budget.",
}


def exhausted(which: str) -> AccessError:
    return AccessError(EXHAUSTED.get(which, EXHAUSTED["daily"]), "budget_exhausted", 429)


UNCAPPED = Caps(max_sentences=10_000, max_chars=10_000_000, remaining=None)


def caps_for(conn, viewer: Viewer, paper_id: str) -> Caps:
    if unlimited(conn, viewer, paper_id):
        return UNCAPPED
    remaining, which = left(conn, viewer, paper_id)
    if not remaining:
        raise exhausted(which)
    return Caps(settings.external_max_sentences, settings.external_max_chars, remaining)


def used_source_chars(conn, user_id: str, source_id: str) -> int:
    """Source text handed to *any* token of ``user_id`` in the last 24 h."""
    row = conn.execute(
        "SELECT coalesce(sum(chars_returned), 0) AS used FROM audit_log "
        "WHERE user_id = %s AND token_id IS NOT NULL AND source_id = %s AND at > now() - interval '24 hours'",
        (user_id, str(source_id))).fetchone()
    return int(row["used"])


def source_remaining(conn, viewer: Viewer, source: dict) -> int | None:
    """What is left of the source's 24 h budget for ``viewer``; None = an open source (or internal)."""
    from .visibility import whole_source_allowed

    if whole_source_allowed(viewer, source):
        return None
    lock_user(conn, viewer)
    return settings.external_budget_chars_per_paper - used_source_chars(conn, viewer.user_id, source["id"])


def source_caps_for(conn, viewer: Viewer, source: dict) -> Caps:
    """Caps for reading ``source``: none for internal viewers and open sources, else the excerpt caps
    with what is left of the source's 24 h budget (429 when it is used up)."""
    left = source_remaining(conn, viewer, source)
    if left is None:
        return UNCAPPED
    if left <= 0:
        raise AccessError("Text budget for this source is used up for 24 h; ask the user to check the rest "
                          "in the source viewer.", "budget_exhausted", 429)
    return Caps(settings.external_max_sentences, settings.external_max_chars, left)


def apply_caps(pieces: list[dict], caps: Caps, text_key: str = "text") -> tuple[list[dict], bool, int]:
    """Keep pieces in order until a cap is hit. Returns (kept, truncated, chars).

    A piece that does not fit whole is cut at the char limit only if it is the first one
    (so an agent always gets *something* for a long sentence)."""
    limit = caps.max_chars if caps.remaining is None else min(caps.max_chars, caps.remaining)
    kept: list[dict] = []
    chars = 0
    for piece in pieces:
        text = piece.get(text_key) or ""
        if len(kept) >= caps.max_sentences:
            return kept, True, chars
        if chars + len(text) > limit:
            if not kept and limit > 0:
                kept.append({**piece, text_key: text[: max(0, limit - 1)] + "…", "cut": True})
                chars = limit
            return kept, True, chars
        kept.append(piece)
        chars += len(text)
    return kept, False, chars


def trim_quotes(evidence: list[dict], remaining: int | None, max_chars: int) -> tuple[list[dict], int]:
    """Keep evidence quotes while they fit the budget; later ones lose ``quote`` but keep their
    address, page and link (the verdict itself is never withheld). Returns (evidence, chars)."""
    if remaining is None:
        return evidence, 0
    limit = min(remaining, max_chars)
    out, chars = [], 0
    for e in evidence:
        quote = e.get("quote") or ""
        if quote and chars + len(quote) <= limit:
            out.append(e)
            chars += len(quote)
        else:
            out.append({**e, "quote": None, "quote_withheld": bool(quote)})
    return out, chars


def text_size(value) -> int:
    """Characters a returned value carries: a string's length, anything else as compact JSON."""
    if value is None:
        return 0
    if isinstance(value, str):
        return len(value)
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str))


class Meter:
    """Charges the text fields of one answer against what is left (``remaining`` None = unlimited, still
    counted for the audit). A field that does not fit is withheld: set to None and marked
    ``<field>_withheld``; the rest of the answer stays."""

    def __init__(self, remaining: int | None, max_chars: int | None = None) -> None:
        cap = settings.external_max_chars if max_chars is None else max_chars
        self.limit = None if remaining is None else max(0, min(remaining, cap))
        self.chars = 0

    def take(self, obj: dict, key: str) -> bool:
        """Charge ``obj[key]``; False (and the field withheld) when it does not fit."""
        size = text_size(obj.get(key))
        if not size:
            return True
        if self.limit is None or self.chars + size <= self.limit:
            self.chars += size
            return True
        obj[key] = None
        obj[key + "_withheld"] = True
        return False


def meter_for(conn, viewer: Viewer, paper_id: str) -> Meter:
    return Meter(remaining_chars(conn, viewer, paper_id))


def charge_verdict(out: dict, meter: Meter) -> dict:
    """A verify_claim answer charged field by field: evidence quotes (beyond the budget they lose
    ``quote`` but keep address, page and link), then the rationale and the dropped-evidence text (the
    judge writes both after reading the paper). The verdict label is never withheld."""
    out = dict(out)
    evidence = []
    for e in out.get("evidence") or []:
        e = dict(e)
        if not meter.take(e, "quote"):
            e["quote_withheld"] = True
        evidence.append(e)
    if "evidence" in out:
        out["evidence"] = evidence
    meter.take(out, "rationale")
    meter.take(out, "dropped_evidence")
    return out


class EvidenceCharger:
    """The ``reveal`` of ``writing.evidence.for_claims`` for an agent token's claim view (ADR 10 answer 1):
    the text of each confidential evidence item is charged against the user's budget for its paper (or
    source), within the per-call cap; an item that does not fit keeps address and locator and is marked
    ``text_withheld``. Confidential image sources never give text (their pixels stay inside, answer 3).
    :meth:`charges` / :meth:`source_charges` go on the tool's ``Result`` for the audit rows."""

    def __init__(self, conn, viewer: Viewer) -> None:
        self.conn, self.viewer = conn, viewer
        self._papers: dict[str, Meter] = {}
        self._sources: dict[str, Meter] = {}

    def __call__(self, item: dict) -> bool:
        if item.get("type") == "source":
            if item.get("kind") == "image":
                item.update(text=None, text_withheld=True)
                return False
            sid = str(item["source_id"])
            if sid not in self._sources:
                row = {"id": sid, "confidential": True, "removed_at": None}
                self._sources[sid] = Meter(source_remaining(self.conn, self.viewer, row))
            return self._sources[sid].take(item, "text")
        pid = str(item["paper_id"])
        if pid not in self._papers:
            self._papers[pid] = Meter(remaining_chars(self.conn, self.viewer, pid))
        return self._papers[pid].take(item, "text")

    def charges(self) -> list[tuple[str | None, int]]:
        return [(pid, m.chars) for pid, m in self._papers.items()]

    def source_charges(self) -> list[tuple[str, int]]:
        return [(sid, m.chars) for sid, m in self._sources.items()]
