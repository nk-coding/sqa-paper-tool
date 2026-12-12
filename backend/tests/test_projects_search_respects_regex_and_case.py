"""Guards: project search matches like the in-editor find — literal by default, case-insensitive
unless asked, whole words, multi-line regexes, include/exclude globs, UTF-16 offsets, capped."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from project_search_support import project_with, search
from test_projects_support import live_text  # noqa: F401

MAIN = "\\section{Intro}\nAttention is all. attention again.\n% (a+) literal\n"
INTRO = "We attend.\nATTENTION please 😀 Attention.\n"


def _hits(resp) -> dict[str, list[str]]:
    assert resp.status_code == 200, resp.text
    return {f["path"]: [m["match"] for m in f["matches"]] for f in resp.json()["files"]}


def test_plain_text_is_literal_and_case_insensitive_by_default(app, live_text):
    client, pid, _ = project_with(app, {"main.tex": MAIN, "sections/intro.tex": INTRO})
    assert _hits(search(client, pid, "attention")) == {
        "main.tex": ["Attention", "attention"], "sections/intro.tex": ["ATTENTION", "Attention"]}
    assert _hits(search(client, pid, "(a+)")) == {"main.tex": ["(a+)"]}
    assert _hits(search(client, pid, "Attention", case="true")) == {
        "main.tex": ["Attention"], "sections/intro.tex": ["Attention"]}


def test_regex_whole_word_and_globs(app, live_text):
    client, pid, _ = project_with(app, {"main.tex": MAIN, "sections/intro.tex": INTRO})
    heading = search(client, pid, r"^\\section\{(\w+)\}$", regex="true")
    assert _hits(heading) == {"main.tex": ["\\section{Intro}"]}
    assert _hits(search(client, pid, "attend", word="true")) == {"sections/intro.tex": ["attend"]}
    in_folder = search(client, pid, "attention", include="sections")
    assert _hits(in_folder) == {"sections/intro.tex": ["ATTENTION", "Attention"]}
    assert _hits(search(client, pid, "attention", exclude="*.tex")) == {}
    assert search(client, pid, "(unclosed", regex="true").status_code == 422


def test_results_carry_lines_and_utf16_offsets_for_the_editor(app, live_text):
    client, pid, _ = project_with(app, {"sections/intro.tex": INTRO})
    body = search(client, pid, r"Attention\.", case="true", regex="true").json()
    [match] = body["files"][0]["matches"]
    start = INTRO.index("Attention.")
    assert match["line"] == 2 and match["from"] == start + 1  # the emoji counts twice in UTF-16
    assert match["before"].endswith("😀 ") and match["after"] == ""
    assert body["total"] == 1 and body["truncated"] is False


def test_results_are_capped(app, live_text, monkeypatch):
    from sqa_papers.projects import search as S

    monkeypatch.setattr(S, "MAX_RESULTS", 3)
    client, pid, _ = project_with(app, {"a.tex": "x x x x\n", "b.tex": "x\n"})
    body = search(client, pid, "x").json()
    assert body["truncated"] is True and body["listed"] == 3
    assert [f["path"] for f in body["files"]] == ["a.tex"] and body["files"][0]["count"] == 4
