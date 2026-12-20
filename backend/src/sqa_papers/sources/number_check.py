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

The precision ``½·10⁻ᵈ`` widens in two cases (the sentence's own precision, not a fudge factor):

- a scale word or suffix multiplies number and precision: *1.1 million* (or *1.1M*) is 1,100,000 ± 50,000,
  so ``1,085,074`` matches; *354 thousand*, *354k* likewise;
- a hedged integer (*about*, *around*, *approximately*, *roughly*, *nearly*, *almost*, *circa*, ``\\sim``,
  ``\\approx``, ≈) is precise to its last non-zero digit: *about 354,000* is 354,000 ± 500, so
  ``353,727`` matches; an unhedged *354,000* still needs 353,500–354,500.

Cited values are read with thousands separators (``353,727``, ``353 727`` with a thin or no-break space,
``353\\,727``, ``353{,}727``), with a decimal comma as a second reading (``93,4`` is 93 and 4 and 93.4),
and small number words (*zero* … *twenty*) count as values. Fractions in words (*a fifth*, *half*) and
unit conversions (GB ↔ GiB) are not matched: a sentence that uses them is ``partly`` until a person
verifies it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

_LATEX_REFS = re.compile(r"\\(?:[a-zA-Z]*ref|label|cite[a-zA-Z]*|url|href|input|include)\*?"
                         r"(?:\[[^\]]*\])*\{[^}]*\}")
_THIN = re.compile(r"(?<=\d)(?:\\,|\\thinspace\s*|\{,\}|\\!|[\u2009\u202f\u00a0])(?=\d)")
_SCALES = {"thousand": 3, "k": 3, "million": 6, "m": 6, "billion": 9, "bn": 9, "b": 9, "trillion": 12}
_SENTENCE_NUMBER = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:,\d{3})+(?![\d,])|\d+(?:[.,]\d+)?)"
    r"(?:([kKMB]|bn)(?![\w])|(?:(?:\s|~|\\,)*(thousand|million|billion|trillion)\b)|(?![\w]))"
    r"(\s*(?:\\?%|percent\b|per\s+cent\b))?", re.IGNORECASE)
_HEDGE = re.compile(r"(?:\b(?:about|around|approximately|approx\.|roughly|nearly|almost|circa|ca\.)|"
                    r"\\sim|\\approx|\\textasciitilde|≈)[\s~$]*$", re.IGNORECASE)
_WORDS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve "
                                     "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty"
                                     .split())}
_WORD = re.compile(r"\b(" + "|".join(_WORDS) + r")\b", re.IGNORECASE)
_DECIMAL_COMMA = re.compile(r"(?<![\w.,])(\d+),(\d{1,2})(?![\d,])")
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
    value: Decimal   # absolute value, scaled (*1.1 million* → 1100000)
    decimals: int
    percent: bool
    step: Decimal = Decimal(1)  # the precision it is written with: matches within ``step / 2``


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


def _step(digits: str, decimals: int, exponent: int, hedged: bool) -> Decimal:
    """The precision a sentence number is written with (see the module doc)."""
    if hedged and not decimals and digits.strip("0"):
        exponent += len(digits) - len(digits.rstrip("0"))
    return Decimal(1).scaleb(exponent - decimals)


def sentence_numbers(sentence: str) -> list[Number]:
    """The numbers a sentence states (see the module doc), in order, without repeats."""
    text = _THIN.sub("", _LATEX_REFS.sub(" ", sentence or ""))
    out: dict[str, Number] = {}
    for m in _SENTENCE_NUMBER.finditer(text):
        raw, scale, percent = m.group(1), (m.group(2) or m.group(3) or "").lower(), bool(m.group(4))
        digits, decimals = _sentence_digits(raw)
        before = text[:m.start()]
        if _PART.search(before) or (not percent and not decimals and not scale and _YEAR.fullmatch(digits)):
            continue
        value = _decimal(digits)
        if value is not None:
            exponent = _SCALES.get(scale, 0)
            written = m.group(0).strip() if scale else raw + ("%" if percent else "")
            step = _step(digits, decimals, exponent, bool(_HEDGE.search(before)))
            out.setdefault(written, Number(written, value.scaleb(exponent), decimals, percent, step))
    return list(out.values())


@dataclass(frozen=True)
class Value:
    text: str
    value: Decimal
    percent: bool


def _readings(text: str):
    """(as written, digits, percent) of every number in a cited text (see the module doc)."""
    for m in _VALUE.finditer(text):
        raw = m.group(1).replace(",", "") if _THOUSANDS.fullmatch(m.group(1)) else m.group(1)
        yield m.group(0).strip(), raw, bool(m.group(2))
    for m in _DECIMAL_COMMA.finditer(text):
        yield m.group(0), f"{m.group(1)}.{m.group(2)}", False
    for m in _WORD.finditer(text):
        yield m.group(0), str(_WORDS[m.group(1).lower()]), False


def data_values(texts: list[str]) -> list[Value]:
    """The numbers of cited data or evidence text (cells, JSON values, log lines, sentences), with a
    ``%`` mark where written."""
    out: dict[tuple[Decimal, bool], Value] = {}
    for text in texts:
        for written, raw, percent in _readings(_THIN.sub("", text or "")):
            value = _decimal(raw)
            if value is not None and value.is_finite():
                out.setdefault((value, percent), Value(written, value, percent))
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
    tolerance = s.step / 2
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
