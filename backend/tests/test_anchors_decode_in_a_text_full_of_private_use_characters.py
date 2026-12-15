"""Guard: decoding anchors never runs out of probe characters. The decoder marks each anchor with a
character the text does not contain (private use first); a file holding every BMP private-use
character used to end in ``StopIteration``, a 500 on every claims/threads/suggestions/verify call of
its project. Now other code points serve (astral ones count two in the Yjs clock), in smaller chunks
when only a few are free; a text without any free code point still answers (start/end anchors)."""

from pycrdt import Doc, Text

from sqa_papers.ydocs import positions

PUA = "".join(chr(c) for c in range(0xE000, 0xF900))


def _state(text: str) -> tuple[bytes, str]:
    """``text`` edited by a second client (an insert and a delete), as one update."""
    a = Doc()
    ta = a.get("content", type=Text)
    ta += text
    b = Doc()
    b.apply_update(a.get_update())
    tb = b.get("content", type=Text)
    tb.insert(0, "Zürich ")
    del tb[len("Zürich ".encode()):len("Zürich G".encode())]
    a.apply_update(b.get_update())
    return a.get_update(), str(ta)


def _round_trip(text: str, step: int = 1) -> tuple[list[int | None], list[int]]:
    state, current = _state(text)
    wanted = [(i, assoc) for i in range(0, len(current) + 1, step)
              for assoc in (positions.AFTER, positions.BEFORE)]
    return positions.decode(state, positions.encode(state, wanted)), [i for i, _ in wanted]


def test_a_text_holding_every_bmp_private_use_character_decodes():
    got, wanted = _round_trip("Grüße. " + PUA + " Ende 漢字.", step=97)
    assert got == wanted


def test_more_anchors_than_free_characters_decode_in_smaller_chunks(monkeypatch):
    text = "Grüße aus Köln, 漢字 und Straße. " * 8
    # Only three code points the text lacks, one of them astral: many chunks, mixed clock widths.
    monkeypatch.setattr(positions, "_PROBE_RANGES", ((0x61, 0x63), (0x1F600, 0x1F601), (0x67, 0x69)))
    got, wanted = _round_trip(text)
    assert got == wanted


def test_without_any_free_code_point_item_anchors_are_unknown_instead_of_an_error(monkeypatch):
    state, current = _state("Grüße")
    rels = positions.encode(state, [(2, positions.AFTER)])
    rels += [positions.type_rel(positions.AFTER), positions.type_rel(positions.BEFORE)]
    monkeypatch.setattr(positions, "_PROBE_RANGES", ((0x72, 0x73),))  # only "r", which the text holds
    assert positions.decode(state, rels) == [None, len(current), 0]
