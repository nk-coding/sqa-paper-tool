"""Guard: text cut from one file and pasted (slightly edited) elsewhere is found again by quote."""
# ruff: noqa: F811

from db_fixtures import temp_db  # noqa: F401
from ydocs_helpers import EDITOR, new_project, new_text_file

from sqa_papers import anchors, db
from sqa_papers.ydocs import service

SENTENCE = "Retrieval augmentation reduces hallucinations in long-form answers \\cite{lewis2020}."
INTRO = f"\\section{{Introduction}}\nWe study language models.\n{SENTENCE}\nOutline follows.\n"
RELATED = "\\section{Related Work}\nPrior work on grounding.\n"


def test_moved_text_is_found_in_another_file(temp_db):
    project = new_project()
    pid = str(project["id"])
    intro = new_text_file(project, INTRO, path="intro.tex")
    related = new_text_file(project, RELATED, path="related.tex")
    start = INTRO.index("Retrieval")
    with db.connection() as conn:
        anchor_id = anchors.create(conn, pid, intro, start, start + len(SENTENCE))
        service.replace_text(conn, intro, INTRO.replace(SENTENCE + "\n", ""), EDITOR)
        pasted = RELATED + SENTENCE.replace("long-form", "long form") + "\n"
        service.replace_text(conn, related, pasted, EDITOR)
        res = anchors.resolve(conn, anchor_id)
        again = anchors.resolve(conn, anchor_id)
    assert res["state"] == "fuzzy" and res["path"] == "related.tex" and res["file_id"] == related
    assert res["quote"].startswith("Retrieval augmentation") and 0.5 < res["confidence"] < 1
    assert again["file_id"] == related and again["state"] == "fuzzy"
    assert (again["start"], again["end"]) == (res["start"], res["end"])


def test_a_rewritten_paragraph_is_found_in_the_same_file(temp_db):
    project = new_project()
    file_id = new_text_file(project, INTRO)
    start = INTRO.index("Retrieval")
    rewritten = "\\section{Introduction}\nOutline follows.\nWe study language models.\n" + \
        SENTENCE.replace("reduces", "reduce") + "\n"
    with db.connection() as conn:
        anchor_id = anchors.create(conn, str(project["id"]), file_id, start, start + len(SENTENCE))
        service.apply_edits(conn, file_id, [(0, len(INTRO), rewritten)], EDITOR)  # all new items
        res = anchors.resolve(conn, anchor_id)
    assert res["state"] == "fuzzy" and res["file_id"] == file_id
    assert rewritten[res["start"]:res["end"]].startswith("Retrieval augmentation reduce ")
