"""TextQuote matching for anchors (W3C TextQuoteSelector, scored like Hypothesis' client).

A match is scored from the quote's similarity (weight 50), its prefix (20) and suffix (20)
context and its distance to the position hint (2). Candidates are exact occurrences of the
quote, else approximate ones found with diff-match-patch's bitap matcher on the quote's head
and tail (bitap patterns are limited to 32 characters).
"""

from __future__ import annotations

from dataclasses import dataclass

from diff_match_patch import diff_match_patch

CONTEXT = 32
QUOTE_W, PREFIX_W, SUFFIX_W, POS_W = 50, 20, 20, 2
MIN_QUOTE_SCORE = 0.6
SHORT_QUOTE = 8
_MAX_EXACT = 50
_BITAP = 32


@dataclass(frozen=True)
class Match:
    start: int
    end: int
    score: float
    quote_score: float
    context_score: float


def similarity(a: str, b: str) -> float:
    """1 - normalised Levenshtein distance (1.0 = equal)."""
    if a == b:
        return 1.0
    longest = max(len(a), len(b))
    dmp = diff_match_patch()
    dmp.Diff_Timeout = 0.5
    return 1.0 - dmp.diff_levenshtein(dmp.diff_main(a, b, False)) / longest


def retained(old: str, new: str) -> float:
    """Share of ``old`` that is still in ``new``, in order (1.0 = only insertions happened).

    Asymmetric on purpose: text inserted into a passage leaves the passage intact, so a sticky range
    that grew by a long insertion (a quotation, a new clause) is still the same passage, although
    its plain ``similarity`` to the old quote drops with every inserted character."""
    if not old:
        return 1.0
    if old == new:
        return 1.0
    dmp = diff_match_patch()
    dmp.Diff_Timeout = 0.5
    kept = sum(len(chunk) for op, chunk in dmp.diff_main(old, new, False) if op == dmp.DIFF_EQUAL)
    return kept / len(old)


def context(text: str, start: int, end: int) -> tuple[str, str]:
    return text[max(0, start - CONTEXT):start], text[end:end + CONTEXT]


def score(text: str, start: int, end: int, quote: str, prefix: str, suffix: str,
          hint: int | None) -> Match:
    quote_score = similarity(text[start:end], quote)
    before, after = context(text, start, end)
    prefix_score = similarity(before[-len(prefix):], prefix) if prefix else 1.0
    suffix_score = similarity(after[:len(suffix)], suffix) if suffix else 1.0
    context_total = PREFIX_W * prefix_score + SUFFIX_W * suffix_score
    total, weights = QUOTE_W * quote_score + context_total, QUOTE_W + PREFIX_W + SUFFIX_W
    if hint is not None and text:
        total += POS_W * (1.0 - min(1.0, abs(start - hint) / len(text)))
        weights += POS_W
    return Match(start, end, total / weights, quote_score, context_total / (PREFIX_W + SUFFIX_W))


def _exact(text: str, quote: str) -> list[tuple[int, int]]:
    spans, at = [], text.find(quote)
    while at != -1 and len(spans) < _MAX_EXACT:
        spans.append((at, at + len(quote)))
        at = text.find(quote, at + 1)
    return spans


def _bitap(text: str, pattern: str, loc: int) -> int:
    dmp = diff_match_patch()
    dmp.Match_Threshold = 0.45
    dmp.Match_Distance = 10 * len(text) + 100
    return dmp.match_main(text, pattern, max(0, min(loc, len(text))))


def _approximate(text: str, quote: str, hint: int) -> set[tuple[int, int]]:
    head, tail = quote[:_BITAP], quote[-_BITAP:]
    spans: set[tuple[int, int]] = set()
    h = _bitap(text, head, hint)
    if h != -1:
        t = _bitap(text, tail, h + len(quote) - len(tail))
        spans.add((h, t + len(tail) if h <= t <= h + 2 * len(quote) else min(len(text), h + len(quote))))
    t = _bitap(text, tail, hint + len(quote) - len(tail))
    if t != -1:
        end = t + len(tail)
        spans.add((max(0, end - len(quote)), end))
    return spans


def search(text: str, quote: str, prefix: str, suffix: str, hint: int | None) -> Match | None:
    """Best acceptable match of the quote in ``text`` (None if there is none)."""
    if not quote or not text:
        return None
    spans = _exact(text, quote)
    if not spans and len(quote) >= SHORT_QUOTE:
        spans = sorted(_approximate(text, quote, hint or 0))
    matches = [score(text, s, e, quote, prefix, suffix, hint) for s, e in spans]
    matches = [m for m in matches if _acceptable(m, quote)]
    return max(matches, key=lambda m: m.score, default=None)


def _acceptable(match: Match, quote: str) -> bool:
    if match.quote_score < MIN_QUOTE_SCORE:
        return False
    # a short quote alone is no evidence; its context must match too
    return len(quote) >= SHORT_QUOTE or match.context_score >= 0.5
