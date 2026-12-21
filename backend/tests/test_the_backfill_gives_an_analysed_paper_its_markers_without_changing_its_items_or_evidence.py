"""ADR 12 §2 (Postgres): papers analysed before markers were kept get them from a GROBID re-run. The
markers land on the stored sentences and references (by key when the text is the stored one, else by
identical text in the section), nothing else of the analysis changes, items answer with their markers,
and a byte-identical copy in another project carries them too."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

from db_fixtures import ready_paper, temp_db  # noqa: F401

from sqa_papers import db
from sqa_papers.access import items as item_access
from sqa_papers.ingest.citations import backfill_file
from sqa_papers.ingest.grobid import TeiResult
from sqa_papers.ingest.model import Citation, Header, Item


def _stored(file_id) -> list[tuple]:
    with db.connection() as conn:
        return [tuple(r.values()) for r in conn.execute(
            "SELECT id, key, kind, text, locator FROM items WHERE file_id = %s ORDER BY id", (file_id,))]


def _tei(texts: dict[str, str]) -> TeiResult:
    sentences = [Item(key=k, kind="sentence", text=t, section_key="sec:1") for k, t in texts.items()]
    refs = [Item(key="ref:1", kind="reference", text="First work"),
            Item(key="ref:2", kind="reference", text="X")]
    cite = lambda s, r: Citation(s, r, "[1]", 0, 3, 1, [[1, 2, 3, 4]])  # noqa: E731
    return TeiResult(header=Header(), items=sentences + refs, links=[],
                     citations=[cite("s:0", "ref:1"), cite("s:9", "ref:1"), cite("s:5", "ref:1"),
                                cite("s:0", "ref:2")])


def test_the_backfill_gives_markers_without_changing_items_and_copies_carry_them(temp_db):
    paper = ready_paper(sentences=3)
    file_id = paper["current_file_id"]
    with db.connection() as conn:
        conn.execute("INSERT INTO items (file_id, paper_id, kind, key, ordinal, text, section_key) "
                     "VALUES (%s, %s, 'reference', 'ref:1', 9, 'First work', 'sec:references')",
                     (file_id, paper["id"]))
        texts = {r["key"]: r["text"] for r in conn.execute(
            "SELECT key, text FROM items WHERE file_id = %s AND kind = 'sentence'", (file_id,))}
    before = _stored(file_id)
    # s:0 as stored; the TEI's s:9 is the stored s:1 under another key (found by its text); s:5 is
    # nowhere; ref:2's text is not among the stored references.
    counts = backfill_file(str(file_id), _tei({"s:0": texts["s:0"], "s:9": texts["s:1"], "s:5": "gone"}))
    assert counts == {"markers": 2, "unresolved": 0, "skipped": 2, "backfilled": True}
    assert _stored(file_id) == before

    with db.connection() as conn:
        s1 = item_access.get_item(conn, file_id, "s:1")
        assert s1["citations"] == [{"start": 0, "end": 3, "marker": "[1]", "ref_key": "ref:1"}]
        blocks = item_access.reading_text(conn, file_id)
        sentences = {s["key"]: s for b in blocks if b["kind"] == "paragraph" for s in b["sentences"]}
        assert [c["ref_key"] for c in sentences["s:0"]["citations"]] == ["ref:1"]
        assert sentences["s:2"]["citations"] == []
        meta = conn.execute("SELECT metadata->'ingest'->'citations' AS c FROM papers WHERE id = %s",
                            (paper["id"],)).fetchone()["c"]
        assert meta["markers"] == 2

        copy = conn.execute("INSERT INTO paper_files (paper_id, sha256, size, page_count, version, status) "
                            "SELECT paper_id, sha256, 1, 1, 2, 'ready' FROM paper_files WHERE id = %s "
                            "RETURNING id", (file_id,)).fetchone()["id"]
        conn.execute("SELECT sqa_copy_file_analysis(%s, %s, %s)", (file_id, copy, paper["id"]))
        copied = conn.execute(
            "SELECT s.key AS s, r.key AS r, c.marker, c.locator FROM item_citations c "
            "JOIN items s ON s.id = c.sentence_id JOIN items r ON r.id = c.ref_id "
            "WHERE c.file_id = %s ORDER BY s.key", (copy,)).fetchall()
        assert [(c["s"], c["r"], c["marker"]) for c in copied] == [("s:0", "ref:1", "[1]"),
                                                                   ("s:1", "ref:1", "[1]")]
        assert copied[0]["locator"] == {"page": 1, "rects": [[1, 2, 3, 4]]}
