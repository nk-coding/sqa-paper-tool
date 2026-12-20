"""Guard: ``list_claim_reviews`` with ``path`` and ``start_line``/``end_line`` lists only the claims and
marks whose passage touches those lines (an agent reviews the paragraph it just edited); the counts stay
those of the path, and a line range without a path is refused."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

TEXT = ("\\documentclass{article}\n\\begin{document}\n"
        "Attention sentence 2 is what prior work reported \\cite{k2}.\n"
        "\n"
        "Attention sentence 3 was reported as well \\cite{k2}.\n\\end{document}\n")


def test_only_passages_on_the_lines_are_listed(app, fakes):
    s = setup_project(app, fakes, text=TEXT)
    for n, quote in ((2, "Attention sentence 2 is what prior work reported"),
                     (3, "Attention sentence 3 was reported as well")):
        out = tool(s["token"], "link_evidence", path="main.tex", quote=quote,
                   evidence=[f"{s['paper']['ref']}#s:{n}"])
        assert out.status_code == 200, out.text

    def listed(**kw) -> dict:
        out = tool(s["token"], "list_claim_reviews", filter="all", path="main.tex", **kw)
        assert out.status_code == 200, out.text
        return out.json()

    assert len(listed()["items"]) == 2
    fifth = listed(start_line=5, end_line=5)
    assert [i["sentence"][:20] for i in fifth["items"]] == ["Attention sentence 3"]
    assert fifth["counts"]["claims"] == 2
    assert len(listed(start_line=1, end_line=3)["items"]) == 1
    assert len(listed(start_line=4)["items"]) == 1
    refused = tool(s["token"], "list_claim_reviews", start_line=3)
    assert refused.status_code == 422
