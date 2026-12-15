"""Guard (ADR 3 §8): every field that carries confidential text — captions, tables, equations, figure
descriptions, verify_claim quotes, rationale and dropped-evidence text, sources' meta — is charged
against what is left of the budget; a field that does not fit is withheld (``<field>_withheld``) while
the rest of the answer, and always the verdict label, stays."""

from sqa_papers.access import budget


def test_a_meter_keeps_fields_while_they_fit_and_withholds_the_rest():
    meter = budget.Meter(remaining=10, max_chars=1000)
    a, b, c = {"caption": "12345"}, {"caption": "1234567"}, {"caption": "1234"}
    assert meter.take(a, "caption") and not meter.take(b, "caption") and meter.take(c, "caption")
    assert b == {"caption": None, "caption_withheld": True} and meter.chars == 9
    assert meter.take({"caption": ""}, "caption") and meter.take({}, "caption")


def test_a_meter_charges_structured_values_as_their_json():
    meter = budget.Meter(remaining=None)
    meta = {"title": "Secret"}
    assert meter.take({"meta": meta}, "meta") and meter.chars == len('{"title":"Secret"}')


def test_a_meter_never_exceeds_the_per_response_cap():
    meter = budget.Meter(remaining=10_000, max_chars=3)
    obj = {"latex": "abcd"}
    assert not meter.take(obj, "latex") and obj["latex_withheld"]


def test_a_verdict_keeps_its_label_and_charges_quotes_rationale_and_dropped_evidence():
    out = {"label": "supported", "rationale": "r" * 30, "dropped_evidence": ["leaked confidential text"],
           "evidence": [{"key": "s:1", "quote": "q" * 20}, {"key": "s:2", "quote": "q" * 20}]}
    meter = budget.Meter(remaining=30)
    charged = budget.charge_verdict(out, meter)
    assert charged["label"] == "supported"
    assert charged["evidence"][0]["quote"] and charged["evidence"][1]["quote"] is None
    assert charged["evidence"][1]["quote_withheld"] and charged["evidence"][1]["key"] == "s:2"
    assert charged["rationale"] is None and charged["rationale_withheld"]
    assert charged["dropped_evidence"] is None and charged["dropped_evidence_withheld"]
    assert meter.chars == 20 and out["rationale"] == "r" * 30  # the input is not changed


def test_an_unlimited_reader_gets_everything_and_is_still_counted():
    meter = budget.Meter(remaining=None)
    charged = budget.charge_verdict({"label": "refuted", "rationale": "why", "evidence": []}, meter)
    assert charged["rationale"] == "why" and meter.chars == 3
