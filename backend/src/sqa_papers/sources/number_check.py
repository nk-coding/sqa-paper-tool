"""The deterministic number check for data evidence (ADR 2 §6). Pure: text in, result out.

When a claim cites data (rows, a JSON subtree, log lines), every number its sentence states must match
a cited value. It runs beside the judge: a number that matches no cited value caps a ``supported``
verdict at ``partially`` (``check_result.numbers = {matched, missing}``); it never raises a verdict.

What counts as a number of the sentence: decimals with ``.`` (or ``,`` like ``0,81``), thousands
separators (``1,234``, ``10\\,000``), a trailing ``%`` / ``\\%`` / *percent*. Not counted: years
(1900–2099 without decimals), numbers glued to letters (``RQ1``, ``F1``, ``3rd``, ``GPT4``) and numbers
that name a part of the paper (*Table 3*, *Fig. 2*, *Section 4.1*, *Eq. 5*, *line 12*, ``\\ref{…}``).
The sign is ignored (*a drop of 3.2* matches ``-3.2``).

A sentence number ``s`` written with ``d`` decimals matches a cited value ``v`` when
``|v' - s| ≤ ½·10⁻ᵈ`` for one of

- ``v' = v`` (the sentence rounds: *70.2* ↔ ``70.21``, *72* ↔ ``71.6``);
- ``v' = 100·v`` when ``|v| ≤ 1`` and the sentence writes a percent or a decimal (fraction → percent:
  *70.2 %* ↔ ``0.702``, *87.3 %* ↔ ``0.8731``, *F1 of 87.3* ↔ ``0.873``);
- ``v' = v / 100`` when the cited value carries ``%`` (*0.87* ↔ ``87.3%``).

So *72.0* never matches ``70.2``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

_LATEX_REFS = re.compile(r"\\(?:[a-zA-Z]*ref|label|cite[a-zA-Z]*|url|href|input|include)\*?"
                         r"(?:\[[^\]]*\])*\{[^}]*\}")
_THIN = re.compile(r"(?<=\d)(?:\\,|\\thinspace\s*|\{,\}|\\!)(?=\d)")
_SENTENCE_NUMBER = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:,\d{3})+(?![\d,])|\d+(?:[.,]\d+)?)(?![\w])(\s*(?:\\?%|percent\b|per\s+cent\b))?",
    re.IGNORECASE)
_VALUE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+(?![\d.])|\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|\.\d+)"
                    r"(?![\w])(\s*%)?")
_PART = re.compile(r"(?:\b(?:table|tab|figure|fig|section|sec|chapter|ch|appendix|app|equation|eq|eqn|"
                   r"listing|algorithm|alg|line|lines|step|phase|rq|hypothesis)\.?|§)(?:[\s~(]|\\ )*$",
                   re.IGNORECASE)
_THOUSANDS = re.compile(r"\d{1,3}(?:,\d{3})+")
_YEAR = re.compile(r"(19|20)\d\d")


@dataclass(frozen=True)
class Number:
    text: str        # as written (``70.2%``)
    value: Decimal   # absolute value
    decimals: int
    percent: bool


def _decimal(digits: str) -> Decimal | None:
    try:
        return abs(Decimal(digits))
    except InvalidOperation:
        return None


def _sentence_digits(raw: str) -> tuple[str, int]:
    """``1,234`` → (``1234``, 0); ``0,81`` → (``0.81``, 2); ``70.2`` → (``70.2``, 1)."""
    if _THOUSANDS.fullmatch(raw):
        return raw.replace(",", ""), 0
    digits = raw.replace(",", ".")
    return digits, len(digits.split(".", 1)[1]) if "." in digits else 0


def sentence_numbers(sentence: str) -> list[Number]:
    """The numbers a sentence states (see the module doc), in order, without repeats."""
    text = _THIN.sub("", _LATEX_REFS.sub(" ", sentence or ""))
    out: dict[str, Number] = {}
    for m in _SENTENCE_NUMBER.finditer(text):
        raw, percent = m.group(1), bool(m.group(2))
        digits, decimals = _sentence_digits(raw)
        if _PART.search(text[:m.start()]) or (not percent and not decimals and _YEAR.fullmatch(digits)):
            continue
        value = _decimal(digits)
        if value is not None:
            written = raw + ("%" if percent else "")
            out.setdefault(written, Number(written, value, decimals, percent))
    return list(out.values())


@dataclass(frozen=True)
class Value:
    text: str
    value: Decimal
    percent: bool


def data_values(texts: list[str]) -> list[Value]:
    """The numbers of cited data (cells, JSON values, log lines), with a ``%`` mark where written."""
    out: dict[tuple[Decimal, bool], Value] = {}
    for text in texts:
        for m in _VALUE.finditer(text or ""):
            raw = m.group(1).replace(",", "") if _THOUSANDS.fullmatch(m.group(1)) else m.group(1)
            value = _decimal(raw)
            if value is not None and value.is_finite():
                percent = bool(m.group(2))
                out.setdefault((value, percent), Value(m.group(0).strip(), value, percent))
    return list(out.values())


def _candidates(s: Number, v: Value) -> list[Decimal]:
    out = [v.value]
    if v.value <= 1 and (s.percent or s.decimals > 0):
        out.append(v.value * 100)
    if v.percent:
        out.append(v.value / 100)
    return out


def matches(s: Number, v: Value) -> bool:
    """Whether the cited value ``v`` is the sentence's number ``s`` (see the module doc)."""
    tolerance = Decimal(5).scaleb(-(s.decimals + 1))
    return any(abs(c - s.value) <= tolerance for c in _candidates(s, v))


def closest(s: Number, values: list[Value]) -> Value | None:
    def distance(v: Value) -> Decimal:
        return min(abs(c - s.value) for c in _candidates(s, v))

    return min(values, key=distance) if values else None


def check(sentence: str, texts: list[str]) -> dict | None:
    """``{matched, missing, closest}`` for a sentence and the texts of its cited data spans; None when
    the sentence states no number or the data holds none (nothing to compare)."""
    numbers, values = sentence_numbers(sentence), data_values(texts)
    if not numbers or not values:
        return None
    matched = [n.text for n in numbers if any(matches(n, v) for v in values)]
    missing = [n for n in numbers if n.text not in matched]
    near = {n.text: c.text for n in missing if (c := closest(n, values)) is not None}
    return {"matched": matched, "missing": [n.text for n in missing], "closest": near}


def apply(verdict: dict, numbers: dict | None) -> dict:
    """Cap a judge verdict (``label`` supported | partially | refuted | not_found) at ``partially``
    when a number of the sentence is missing from the cited data; the rationale says which."""
    if not numbers or not numbers["missing"] or verdict.get("label") != "supported":
        return verdict
    shown = ", ".join(f"{m} (closest cited value: {numbers['closest'][m]})" if m in numbers["closest"]
                      else m for m in numbers["missing"])
    rationale = f"{verdict.get('rationale') or ''} Not in the cited data: {shown}.".strip()
    return {**verdict, "label": "partially", "rationale": rationale}
