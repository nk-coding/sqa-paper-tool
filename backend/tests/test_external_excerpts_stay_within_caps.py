"""Guard: external agents never get more than the per-response caps or their remaining budget."""

from sqa_papers.access.budget import Caps, apply_caps


def _pieces(n: int, size: int = 100) -> list[dict]:
    return [{"key": f"s:{i}", "text": "x" * size} for i in range(n)]


def test_sentence_cap_truncates():
    kept, truncated, chars = apply_caps(_pieces(20), Caps(max_sentences=10, max_chars=10_000, remaining=None))
    assert len(kept) == 10 and truncated and chars == 1000


def test_char_cap_and_remaining_budget_truncate():
    kept, truncated, _ = apply_caps(_pieces(5), Caps(max_sentences=10, max_chars=250, remaining=None))
    assert len(kept) == 2 and truncated
    kept, truncated, chars = apply_caps(_pieces(5), Caps(max_sentences=10, max_chars=4000, remaining=150))
    assert len(kept) == 1 and truncated and chars == 100


def test_a_single_overlong_sentence_is_cut_not_dropped():
    caps = Caps(max_sentences=10, max_chars=200, remaining=None)
    kept, truncated, chars = apply_caps(_pieces(1, 500), caps)
    assert truncated and kept[0]["cut"] and len(kept[0]["text"]) == 200 and chars == 200
