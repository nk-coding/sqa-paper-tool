"""Does a text repeat a paper's wording? The check behind ``ask_paper`` (ADR 10, amendment): a model may
tell an agent what a confidential paper says, never hand over its text.

Both sides are compared as bare letters and digits (NFKC, case folded), so line breaks, hyphenation,
punctuation or spaces between letters hide nothing. A shared run of ``LONG_RUN`` such characters (about
ten words) is copied wording; shorter ones are terms and phrases everyone uses, unless they make up more
than ``COPIED_SHARE`` of the text. It finds repeated wording, not a translation or an encoded copy: those
are refused by what was asked (``ask.classify``)."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable

GRAM = 30  # characters of the shortest shared run that is looked at
LONG_RUN = 60  # a shared run this long is copied wording
COPIED_SHARE = 0.5  # of a text made of shorter shared runs: then all of them are
MIN_COPIED = 200  # characters in shared runs before the share matters (a short answer may name things)


def _bare(text: str, skip: Iterable[tuple[int, int]] = ()) -> tuple[str, list[int]]:
    """``text``'s letters and digits, and where each stood; the ``skip`` spans are left out."""
    skipped = {i for start, end in skip for i in range(start, end)}
    chars: list[str] = []
    at: list[int] = []
    for i, ch in enumerate(text):
        if i in skipped:
            continue
        for c in unicodedata.normalize("NFKC", ch).casefold():
            if c.isalnum():
                chars.append(c)
                at.append(i)
    return "".join(chars), at


def _shared_runs(text: str, grams: set[str]) -> list[tuple[int, int]]:
    """Maximal stretches of ``text`` (as offsets) whose every ``GRAM`` characters are in ``grams``."""
    runs: list[tuple[int, int]] = []
    start = None
    for i in range(max(0, len(text) - GRAM + 1) + 1):
        hit = text[i:i + GRAM] in grams if i + GRAM <= len(text) else False
        if hit and start is None:
            start = i
        elif not hit and start is not None:
            runs.append((start, i - 1 + GRAM))
            start = None
    return runs


def copied_spans(text: str, secrets: Iterable[str], public: Iterable[str] = (),
                 skip: Iterable[tuple[int, int]] = ()) -> list[tuple[int, int]]:
    """Spans of ``text`` that repeat the wording of ``secrets`` (a paper's texts in reading order: a run
    may go over their borders). ``public`` texts may be repeated whole (the title, bibliography entries);
    ``skip`` spans of ``text`` do not count (citation marks)."""
    secret = _bare(" ".join(secrets))[0]
    bare, at = _bare(text, skip)
    grams = {secret[i:i + GRAM] for i in range(len(secret) - GRAM + 1)}
    open_texts = [_bare(p)[0] for p in public]
    runs = [(a, b) for a, b in _shared_runs(bare, grams) if not any(bare[a:b] in p for p in open_texts)]
    shared = sum(b - a for a, b in runs)
    if not (shared >= MIN_COPIED and shared > COPIED_SHARE * len(bare)):
        runs = [(a, b) for a, b in runs if b - a >= LONG_RUN]
    return [(at[a], at[b - 1] + 1) for a, b in runs]
