"""Guard: relative positions decode to the offset they were encoded from after astral characters.

Yjs clocks count UTF-16 units, pycrdt splits a string item at a code point offset; without the
correction in ``positions.decode`` every offset after an emoji in the same item came back one too far
right per astral character before it.
"""

from sqa_papers.ydocs import positions
from sqa_papers.ydocs.text import apply_edits, load_doc


def _round_trip_misses(state: bytes) -> list[tuple[tuple[int, int], int | None]]:
    text = str(load_doc(state)[1])
    wanted = [(i, assoc) for i in range(len(text) + 1) for assoc in (positions.AFTER, positions.BEFORE)]
    got = positions.decode(state, positions.encode(state, wanted))
    return [(w, g) for w, g in zip(wanted, got, strict=True) if w[0] != g]


def test_offsets_after_emoji_in_one_item_decode_exactly():
    for sample in ("a😀b c", "😀😀xyz", "x𝔸y𝔹z end", "😀😀", "ab😀"):
        doc, text = load_doc(None, client_id=5)
        text.insert(0, sample)
        assert _round_trip_misses(doc.get_update()) == [], sample


def test_offsets_decode_exactly_in_a_text_edited_by_several_clients():
    doc, text = load_doc(None, client_id=7)
    text.insert(0, "😀 Einleitung 😀")
    second, text2 = load_doc(doc.get_update(), client_id=9)
    apply_edits(text2, [(1, 1, "𝔸b𝔹"), (5, 5, "q😀")])
    third, text3 = load_doc(second.get_update(), client_id=3)
    apply_edits(text3, [(0, 0, "😀z"), (6, 8, "")])
    assert _round_trip_misses(third.get_update()) == []
