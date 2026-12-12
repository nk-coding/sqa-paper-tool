"""Guards for the chat's pure parts: citation registry, verification helpers, report exports."""

import zipfile
from io import BytesIO

from sqa_papers.chat import export, sources, verify

PAPER = {
    "id": "11111111-1111-1111-1111-111111111111",
    "ref": "arxiv:2401.01234",
    "title": "Contrastive Pretraining for Code",
    "authors": [{"name": "Ada Lovelace"}],
    "year": 2024,
    "venue": None,
    "doi": None,
    "arxiv_id": "2401.01234",
    "bibtex_key": None,
}


def _reg():
    reg = sources.new()
    item = {
        "paper_id": PAPER["id"],
        "ref": PAPER["ref"],
        "title": PAPER["title"],
        "key": "s:12",
        "kind": "sentence",
        "label": "3 Results",
        "page": 5,
        "quote": "Accuracy rises to 87.5% on CodeSearchNet.",
    }
    sources.register(reg, item)
    return reg


def test_the_same_item_keeps_its_source_number():
    reg = _reg()
    again = sources.register(reg, {"ref": PAPER["ref"], "key": "s:12", "quote": "x"})
    other = sources.register(reg, {"ref": PAPER["ref"], "key": "fig:3", "quote": "Figure 3"})
    assert (again, other) == (1, 2)
    assert sources.get(reg, 1)["address"] == "arxiv:2401.01234#s:12"


def test_a_subagent_registry_merges_with_renumbering():
    parent, child = _reg(), sources.new()
    sources.register(child, {"ref": "doi:10.1/x", "key": "tab:1", "quote": "t"})
    sources.register(child, {"ref": PAPER["ref"], "key": "s:12", "quote": "q"})
    assert sources.merge_into(parent, child) == {1: 2, 2: 1}


def test_a_claim_with_a_number_missing_from_its_source_is_flagged():
    reg = _reg()
    claims = verify.claims_of(
        "The model reaches 87.5% accuracy [Source 1]. It also reaches 91.2% [Source 1].", reg
    )
    assert [c["nos"] for c in claims] == [[1], [1]]
    quote = [sources.get(reg, 1)["quote"]]
    assert verify.missing_numbers(claims[0]["sentence"], quote) == []
    assert verify.missing_numbers(claims[1]["sentence"], quote) == ["91.2%"]


def test_judge_output_is_parsed_and_unsupported_sentences_are_struck():
    verdicts = verify.parse_judgement(
        '```json\n{"claims": [{"id": 1, "verdict": "refuted", "reason": "no"}]}\n```'
    )
    assert verdicts == {1: {"verdict": "unsupported", "reason": "no"}}
    claims = [{"sentence": "Bad claim [Source 1].", "verdict": "unsupported"}]
    assert verify.mend("Intro. Bad claim [Source 1].", claims) == "Intro. ~~Bad claim [Source 1].~~"


def test_latex_export_turns_source_markers_into_cite_keys():
    reg = _reg()
    md = "# Related work\n\nCode models improve **a lot** [Source 1].\n\n- 50% & more [Source 1]"
    with zipfile.ZipFile(BytesIO(export.latex_zip(md, sources.items(reg), {PAPER["id"]: PAPER}))) as z:
        tex, bib = z.read("report.tex").decode(), z.read("references.bib").decode()
    assert "\\section{Related work}" in tex
    assert "\\textbf{a lot}~\\cite{lovelace2024contrastive}." in tex
    assert "50\\% \\& more~\\cite{lovelace2024contrastive}" in tex
    assert "@misc{lovelace2024contrastive," in bib and "eprint = {2401.01234}" in bib


def test_markdown_export_lists_cited_sources_with_addresses():
    out = export.markdown("Claim [Source 1].", sources.items(_reg()), "http://x")
    assert "Claim [1]." in out
    assert "`arxiv:2401.01234#s:12`, p. 5 — http://x/p/" in out
