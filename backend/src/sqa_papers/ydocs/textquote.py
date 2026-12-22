"""TextQuote matching for anchors (W3C TextQuoteSelector, scored like Hypothesis' client).

A match is scored from the quote's similarity (weight 50), its prefix (20) and suffix (20)
context and its distance to the position hint (2). Candidates are exact occurrences of the
quote, else approximate ones found with diff-match-patch's bitap matcher on the quote's head
and tail (bitap patterns are limited to 32 characters). That matcher is a Python loop over the text
(seconds for a thesis), so it only reads the places that share fragments with the quote (``_places``).
"""

from __future__ import annotations

import hashlib
import threading
from collections import Counter, OrderedDict
from dataclasses import dataclass

from diff_match_patch import diff_match_patch

CONTEXT = 32
QUOTE_W, PREFIX_W, SUFFIX_W, POS_W = 50, 20, 20, 2
MIN_QUOTE_SCORE = 0.6
SHORT_QUOTE = 8
_MAX_EXACT = 50
_BITAP = 32
_FRAGMENT = 5
_MAX_PLACES = 3
_MIN_SHARED = 0.12  # of the quote's fragments: a passage below that is not the quote (MIN_QUOTE_SCORE)
_MAX_HITS = 400  # of one fragment: "the " and the like say nothing about the place

_KEEP = 4096
_found: OrderedDict[tuple, list[tuple[int, int]]] = OrderedDict()  # (text digest, quote, hint) → spans
_found_lock = threading.Lock()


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


def _places(text: str, quote: str) -> list[tuple[int, int]]:
    """Stretches of ``text`` that may hold an edited ``quote``: where most of its fragments (overlapping
    runs of ``_FRAGMENT`` characters) occur about as far apart as in the quote. ``str.find`` does the
    reading. Best first; each is wide enough for the quote with text inserted before or into it."""
    width = max(len(quote), _BITAP)
    votes: Counter[int] = Counter()
    fragments = {quote[i:i + _FRAGMENT] for i in range(len(quote) - _FRAGMENT + 1)}
    for fragment in fragments:
        offset, hits, at = quote.find(fragment), [], text.find(fragment)
        while at != -1 and len(hits) <= _MAX_HITS:
            hits.append(at)
            at = text.find(fragment, at + 1)
        if len(hits) <= _MAX_HITS:
            votes.update({(at - offset) // width for at in hits})
    # An edited quote drifts over the edge of a bucket: count each with its neighbour.
    pairs = Counter({b: n + votes[b + 1] for b, n in votes.items()})
    return [(max(0, (b - 1) * width), min(len(text), (b + 4) * width))
            for b, n in pairs.most_common(_MAX_PLACES) if n >= _MIN_SHARED * len(fragments)]


def _candidates(text: str, quote: str, hint: int) -> list[tuple[int, int]]:
    """Where an edited ``quote`` may be. Kept per text: a claim whose sentence was rewritten beyond
    recognition is looked for in every file each time the claims are read."""
    key = (hashlib.sha256(text.encode("utf-8", "surrogatepass")).digest(), quote, hint)
    with _found_lock:
        if key in _found:
            _found.move_to_end(key)
            return _found[key]
    spans = _search_places(text, quote, hint)
    with _found_lock:
        _found[key] = spans
        while len(_found) > _KEEP:
            _found.popitem(last=False)
    return spans


def _search_places(text: str, quote: str, hint: int) -> list[tuple[int, int]]:
    spans: set[tuple[int, int]] = set()
    for lo, hi in _places(text, quote):
        near = _approximate(text[lo:hi], quote, min(max(hint - lo, 0), hi - lo))
        spans.update((lo + s, lo + e) for s, e in near)
    return sorted(spans)


def search(text: str, quote: str, prefix: str, suffix: str, hint: int | None) -> Match | None:
    """Best acceptable match of the quote in ``text`` (None if there is none)."""
    if not quote or not text:
        return None
    spans = _exact(text, quote)
    if not spans and len(quote) >= SHORT_QUOTE:
        spans = _candidates(text, quote, hint or 0)
    matches = [score(text, s, e, quote, prefix, suffix, hint) for s, e in spans]
    matches = [m for m in matches if _acceptable(m, quote)]
    return max(matches, key=lambda m: m.score, default=None)


def _acceptable(match: Match, quote: str) -> bool:
    if match.quote_score < MIN_QUOTE_SCORE:
        return False
    # a short quote alone is no evidence; its context must match too
    return len(quote) >= SHORT_QUOTE or match.context_score >= 0.5
