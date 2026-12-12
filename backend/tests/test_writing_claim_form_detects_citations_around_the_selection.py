"""Guard: the claim form starts from ``GET …/claims/context``: cites inside the selection make it a
citation claim with their keys; a selection or cursor inside a cited sentence gets that sentence's
keys and range (so the claim covers the cite); anything else is a free claim. ``\\nocite`` and
commented-out cites do not count. Given ``cite_keys`` on creation win over the scanned ones."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from writing_fakes import add_file, fakes, make_project, override_project_gates  # noqa: F401

from sqa_papers.writing.latex import claim_context

TEXT = (
    "We study scaling. Larger models need more data \\citep[p.~3]{kaplan, hoffmann}. "
    "Nothing cited here. % old \\cite{gone}\n\\nocite{all} Plain words.\n"
)


def _span(part: str) -> tuple[int, int]:
    start = TEXT.index(part)
    return start, start + len(part)


def test_cites_inside_the_selection_make_a_citation_claim():
    ctx = claim_context(TEXT, *_span("more data \\citep[p.~3]{kaplan, hoffmann}"))
    assert ctx["kind"] == "citation" and ctx["cite_keys"] == ["kaplan", "hoffmann"]
    assert ctx["source"] == "selection"
    assert ctx["sentence"] == "Larger models need more data \\citep[p.~3]{kaplan, hoffmann}."


def test_a_selection_or_cursor_in_a_cited_sentence_gets_its_keys_and_range():
    for start, end in (_span("Larger models"), (TEXT.index("need"), TEXT.index("need"))):
        ctx = claim_context(TEXT, start, end)
        assert ctx["kind"] == "citation" and ctx["source"] == "sentence"
        assert ctx["cite_keys"] == ["kaplan", "hoffmann"]
        assert TEXT[ctx["sentence_start"]:ctx["sentence_end"]] == ctx["sentence"]
        assert ctx["sentence"].startswith("Larger models") and ctx["line"] == 1


def test_uncited_text_nocite_and_comments_stay_free():
    for part in ("Nothing cited here.", "Plain words."):
        ctx = claim_context(TEXT, *_span(part))
        assert ctx == ctx | {"kind": "free", "cite_keys": [], "source": None}


@pytest.fixture
def gated(app, fakes):
    override_project_gates(app)
    yield app
    app.dependency_overrides.clear()


def test_the_context_route_and_given_cite_keys(gated, fakes):
    client, owner = signed_in(gated)
    pid = make_project(owner)
    fid = add_file(fakes, pid, "main.tex", TEXT)
    start, end = _span("Larger models")
    url = f"/api/projects/{pid}/claims/context"
    resp = client.get(url, params={"file_id": fid, "start": start, "end": end})
    assert resp.status_code == 200, resp.text
    ctx = resp.json()
    assert ctx["kind"] == "citation" and ctx["cite_keys"] == ["kaplan", "hoffmann"]
    assert ctx["path"] == "main.tex"
    bad = client.get(url, params={"file_id": fid, "start": 0, "end": 10_000})
    assert bad.status_code == 422
    made = client.post(f"/api/projects/{pid}/claims", json={
        "file_id": fid, "start": ctx["sentence_start"], "end": ctx["sentence_end"], "kind": "citation",
        "cite_keys": ["kaplan"]})
    assert made.status_code == 201, made.text
    assert made.json()["kind"] == "citation" and made.json()["cite_keys"] == ["kaplan"]
