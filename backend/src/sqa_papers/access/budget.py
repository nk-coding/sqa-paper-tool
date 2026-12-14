"""Exposure caps for external agents (CLAUDE.md invariants, decision 2026-12-11 in docs/PLAN.md §10).

Agent tokens get a paper their project holds **non-confidentially** whole: no caps, no budget (the
calls are still audited with their characters). **Confidential** project papers (and everything a
share-link guest reads) stay capped and budgeted, so no tool or pagination reassembles them:
per response: at most ``EXTERNAL_MAX_SENTENCES`` text pieces and ``EXTERNAL_MAX_CHARS``
characters. Per *user* and paper (summed over all of the user's tokens, so minting more
tokens buys nothing): at most ``EXTERNAL_BUDGET_CHARS_PER_PAPER`` characters of paper text in
any 24 h window, summed from ``audit_log.chars_returned``. Evidence quotes of
``verify_claim`` are charged too; figures, table cells and verdicts are not (decision §10).
Check and charge happen under a per-user advisory lock (:func:`lock_user`), so parallel
calls cannot overrun the budget. Internal viewers are never capped.

Confidential project sources (ADR 2) get the same caps per call and their own per-user per-source
24 h budget of the same size (``audit_log.source_id``): :func:`source_caps_for`.
"""

from __future__ import annotations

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


def lock_user(conn, viewer: Viewer) -> None:
    """Serialise budget check + charge of one user's external calls (until the transaction ends)."""
    if viewer.external:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("sqa-budget:" + str(viewer.user_id),))


def unlimited(conn, viewer: Viewer, paper_id: str | None) -> bool:
    """No caps and no budget: internal viewers, and tokens on non-confidential project papers."""
    from .visibility import whole_paper_allowed

    return not viewer.external or whole_paper_allowed(conn, viewer, paper_id)


def remaining_chars(conn, viewer: Viewer, paper_id: str) -> int | None:
    """Budget left for ``viewer`` on a paper; None = unlimited (see :func:`unlimited`)."""
    if unlimited(conn, viewer, paper_id):
        return None
    return max(0, settings.external_budget_chars_per_paper - used_chars(conn, viewer.user_id, paper_id))


UNCAPPED = Caps(max_sentences=10_000, max_chars=10_000_000, remaining=None)


def caps_for(conn, viewer: Viewer, paper_id: str) -> Caps:
    if unlimited(conn, viewer, paper_id):
        return UNCAPPED
    remaining = remaining_chars(conn, viewer, paper_id) or 0
    if remaining <= 0:
        raise AccessError(
            "Text budget for this paper is used up for 24 h. Figures, tables and verify_claim "
            "still work; ask the user to check the rest in the reader.",
            "budget_exhausted",
            429,
        )
    return Caps(settings.external_max_sentences, settings.external_max_chars, remaining)


def used_source_chars(conn, user_id: str, source_id: str) -> int:
    """Source text handed to *any* token of ``user_id`` in the last 24 h."""
    row = conn.execute(
        "SELECT coalesce(sum(chars_returned), 0) AS used FROM audit_log "
        "WHERE user_id = %s AND token_id IS NOT NULL AND source_id = %s AND at > now() - interval '24 hours'",
        (user_id, str(source_id))).fetchone()
    return int(row["used"])


def source_caps_for(conn, viewer: Viewer, source: dict) -> Caps:
    """Caps for reading ``source``: none for internal viewers and open sources, else the excerpt caps
    with what is left of the source's 24 h budget (429 when it is used up)."""
    from .visibility import whole_source_allowed

    if whole_source_allowed(viewer, source):
        return UNCAPPED
    left = settings.external_budget_chars_per_paper - used_source_chars(conn, viewer.user_id, source["id"])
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
