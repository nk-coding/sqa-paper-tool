"""Guard (docs/develop/anchors.md): opening a project asks for the same claims' anchors in several requests
at once. Where a position sits depends on the document state alone, so one state is decoded once and the
result shared; an edit makes a new state and new offsets. A deletion is found among thousands correctly.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from sqa_papers.ydocs import positions
from sqa_papers.ydocs.text import load_doc


def test_parallel_requests_share_one_decoding(monkeypatch):
    doc, text = load_doc(None)
    text.insert(0, "Some systems tolerate faults. Others do not.")
    state = doc.get_update()
    rels = positions.encode(state, [(5, positions.AFTER), (12, positions.BEFORE)])
    calls = []
    real = positions._decode
    monkeypatch.setattr(positions, "_decode", lambda s, r: calls.append(len(r)) or real(s, r))
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(lambda _: positions.decode(state, [*rels, None, rels[0]]), range(8)))
    assert found == [[5, 12, None, 5]] * 8
    assert calls == [2]

    text.insert(0, "Now: ")
    assert positions.decode(doc.get_update(), rels) == [10, 17]
    assert positions.decode(state, rels) == [5, 12]


def test_the_shared_results_stay_few(monkeypatch):
    monkeypatch.setattr(positions, "_KEEP_STATES", 3)
    doc, text = load_doc(None)
    text.insert(0, "abc")
    rel = positions.encode(doc.get_update(), [(1, positions.AFTER)])
    for n in range(6):
        text.insert(0, "x")
        assert positions.decode(doc.get_update(), rel) == [2 + n]
    assert len(positions._decoded) <= 3


def test_a_clock_is_deleted_exactly_inside_a_deleted_range():
    ds = {7: [(0, 2), (10, 3), (20, 1)]}
    deleted = [c for c in range(25) if positions._is_deleted(ds, 7, c)]
    assert deleted == [0, 1, 10, 11, 12, 20]
    assert not positions._is_deleted(ds, 8, 0)
