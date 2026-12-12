"""Guard: ``anchors.reattach`` / ``reattach_from_client`` move an existing anchor (same id) to a range a
person picked — in any text file of the project — with state ``ok`` and confidence 1, so a fuzzy
anchor confirmed once stays ``ok`` and keeps following edits through its new sticky positions."""
# ruff: noqa: F811

import base64

import pytest
from db_fixtures import temp_db  # noqa: F401
from ydocs_helpers import EDITOR, new_project, new_text_file

from sqa_papers import anchors, db
from sqa_papers.ydocs import service

SENTENCE = "Retrieval augmentation reduces hallucinations in long-form answers."
INTRO = f"\\section{{Introduction}}\nWe study language models.\n{SENTENCE}\nOutline follows.\n"
RELATED = "\\section{Related Work}\nPrior work on grounding.\n"


def _fuzzy(conn, pid, intro, related):
    start = INTRO.index(SENTENCE)
    anchor_id = anchors.create(conn, pid, intro, start, start + len(SENTENCE))
    service.replace_text(conn, intro, INTRO.replace(SENTENCE + "\n", ""), EDITOR)
    service.replace_text(conn, related, RELATED + SENTENCE.replace("long-form", "long form") + "\n", EDITOR)
    res = anchors.resolve(conn, anchor_id)
    assert res["state"] == "fuzzy" and res["file_id"] == related
    return anchor_id, res


def test_confirming_a_fuzzy_anchor_makes_it_ok_for_good(temp_db):
    project = new_project()
    pid = str(project["id"])
    intro = new_text_file(project, INTRO, path="intro.tex")
    related = new_text_file(project, RELATED, path="related.tex")
    with db.connection() as conn:
        anchor_id, res = _fuzzy(conn, pid, intro, related)
        rel = anchors.to_json(res)
        done = anchors.reattach_from_client(conn, anchor_id, related, base64.b64decode(rel["rel_start"]),
                                            base64.b64decode(rel["rel_end"]))
        assert done["id"] == anchor_id and done["state"] == "ok" and done["confidence"] == 1.0
        assert (done["start"], done["end"]) == (res["start"], res["end"])
        text = service.read_text(conn, related)
        service.replace_text(conn, related, "% moved down\n" + text, EDITOR)
        later = anchors.resolve(conn, anchor_id)
    assert later["state"] == "ok" and later["quote"] == res["quote"]
    assert later["start"] == res["start"] + len("% moved down\n")


def test_reattaching_an_orphan_to_another_file_by_offsets(temp_db):
    project = new_project()
    pid = str(project["id"])
    intro = new_text_file(project, INTRO, path="intro.tex")
    related = new_text_file(project, RELATED, path="related.tex")
    with db.connection() as conn:
        start = INTRO.index(SENTENCE)
        anchor_id = anchors.create(conn, pid, intro, start, start + len(SENTENCE))
        service.replace_text(conn, intro, "Gone.\n", EDITOR)
        assert anchors.resolve(conn, anchor_id)["state"] == "orphaned"
        at = RELATED.index("Prior work")
        done = anchors.reattach(conn, anchor_id, related, at, at + len("Prior work"))
        many = anchors.resolve_many(conn, pid)
        with pytest.raises(ValueError):
            anchors.reattach(conn, anchor_id, related, 0, 10_000)
        stranger = new_text_file(new_project(), "Other project.\n")
        with pytest.raises(ValueError):
            anchors.reattach(conn, anchor_id, stranger, 0, 5)
    assert done["file_id"] == related and done["path"] == "related.tex" and done["quote"] == "Prior work"
    assert many[anchor_id]["state"] == "ok" and many[anchor_id]["confidence"] == 1.0
