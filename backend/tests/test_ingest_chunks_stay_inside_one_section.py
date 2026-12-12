from sqa_papers.ingest.chunking import build_chunks
from sqa_papers.ingest.model import Item


def _sentences(section, n, start=0, size=400):
    return [Item(key=f"s:{start + i}", kind="sentence", text="x" * size, page=1 + i // 3, section_key=section)
            for i in range(n)]


def test_a_chunk_never_crosses_a_section_and_names_it():
    items = [Item(key="sec:1", kind="section", text="Intro", label="1 Intro")]
    items += _sentences("sec:1", 2)
    items += [Item(key="sec:2", kind="section", text="Method", label="2 Method")]
    items += _sentences("sec:2", 2, start=10)
    chunks = build_chunks(items)
    assert [c.section_key for c in chunks] == ["sec:1", "sec:2"]
    assert chunks[0].text.startswith("1 Intro\n")
    assert chunks[1].item_keys == ["s:10", "s:11"]


def test_long_sections_split_with_one_sentence_overlap():
    chunks = build_chunks(_sentences("sec:1", 8), target=1500)
    assert len(chunks) >= 2
    assert chunks[0].item_keys[-1] == chunks[1].item_keys[0]
    assert chunks[0].page_from == 1
