"""Guard (ADR 2 §6): the checker judges code evidence over exactly the cited lines (numbered, labelled
with kind, file and selector) and never sends a note to the judge: a claim whose evidence is notes
only is ``cannot_judge`` "notes are verified by people" without a model call, and a note beside code is
listed with that reason while the code is judged. Images (stream S3) are people-only the same way
without ``LLM_VISION_MODEL``: ``cannot_judge`` "images are verified by people", and no model, text or
vision, sees them. With a vision model, the cited region (not the whole picture) goes with the sentence
to it alone, and its verdict joins the text verdict (the best wins, a refutation marks the result
``contradicted``)."""
# ruff: noqa: F811

import io

from db_fixtures import app, override, temp_db  # noqa: F401
from images_support import BLUE_SENTENCE, LEFT, RED_SENTENCE, RIGHT, image_claim, picture, upload_image
from images_support import setup as image_setup
from PIL import Image
from sources_support import claim, claim_on_sentence, setup, upload
from writing_fakes import fakes  # noqa: F401

from sqa_papers import llm
from sqa_papers.writing import link_check

CODE = ("import os\n"
        "# Attention sentence 2 is what prior work reported (a comment, not behaviour)\n"
        "def report():\n"
        "    return 'Attention sentence 2 is what prior work reported'\n"
        "print(report())\n")


def _record(monkeypatch) -> list[str]:
    seen: list[str] = []
    real = llm.chat_completion

    def spy(messages, *a, **k):
        seen.append("\n".join(str(m.get("content")) for m in messages))
        return real(messages, *a, **k)

    monkeypatch.setattr(llm, "chat_completion", spy)
    return seen


def _note(s, text: str) -> str:
    made = s["member"].post(f"/api/projects/{s['pid']}/sources/notes",
                            json={"name": "Decision", "text": text})
    assert made.status_code == 201, made.text
    return made.json()["key"]


def test_notes_alone_are_never_judged(app, fakes, monkeypatch):
    s = setup(app, fakes)
    key = _note(s, "We build a new tool, decided on 12 May.\n")
    cid = claim_on_sentence(s, [f"src:{key}#p:1"], sentence="We build a new tool.")
    seen = _record(monkeypatch)
    result = link_check.check_claim(s["pid"], cid)
    assert result["verdict"] == "cannot_judge" and "verified by people" in result["rationale"]
    assert result["items"][0]["reason"] == link_check.NOTES_BY_PEOPLE
    assert not seen


def test_code_is_judged_over_the_cited_lines_and_notes_beside_it_are_not(app, fakes, monkeypatch):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CODE, name="report.py")
    key = _note(s, "A NOTE THE JUDGE MUST NOT READ.\n")
    cid = claim_on_sentence(s, ["src:report-py#L3-L4", f"src:{key}#L1"])
    seen = _record(monkeypatch)
    result = link_check.check_claim(s["pid"], cid)
    (prompt,) = seen
    assert "(code, report.py L3-L4)" in prompt and "    4|     return" in prompt
    assert "import os" not in prompt and "NOTE THE JUDGE" not in prompt
    assert "comments and names are not evidence" in prompt
    assert result["verdict"] == "supports"
    decisive = result["decisive"]
    assert decisive["address"].startswith("src:report-py@") and decisive["selector"] == "L3-L4"
    reasons = {i["address"].split("@")[0]: i.get("reason") for i in result["items"]}
    assert reasons == {"src:report-py": None, f"src:{key}": link_check.NOTES_BY_PEOPLE}
    assert claim(s["member"], s, cid)["check"]["verdict"] == "supports"


def _record_vision(monkeypatch) -> list[tuple[str, tuple[int, int]]]:
    seen: list[tuple[str, tuple[int, int]]] = []
    real = llm.vision_completion

    def spy(prompt, png, *a, **k):
        seen.append((prompt, Image.open(io.BytesIO(png)).size))
        return real(prompt, png, *a, **k)

    monkeypatch.setattr(llm, "vision_completion", spy)
    return seen


def _image(s) -> str:
    made = upload_image(s["member"], s["pid"], picture())
    assert made.status_code == 201, made.text
    assert made.json()["kind"] == "image"
    return made.json()["key"]


def test_images_without_a_vision_model_are_verified_by_people(app, fakes, monkeypatch):
    s = image_setup(app, fakes)
    key = _image(s)
    cid = image_claim(s, f"src:{key}#{LEFT}")
    text, pictures = _record(monkeypatch), _record_vision(monkeypatch)
    with override(llm_vision_model=""):
        result = link_check.check_claim(s["pid"], cid)
    assert result["verdict"] == "cannot_judge" and "images are verified by people" in result["rationale"]
    assert result["items"][0]["reason"] == link_check.IMAGES_BY_PEOPLE
    assert "vision" not in result
    assert not text and not pictures


def test_a_vision_model_judges_the_cited_region_with_the_sentence(app, fakes, monkeypatch):
    s = image_setup(app, fakes)
    key = _image(s)
    red = image_claim(s, f"src:{key}#{LEFT}")
    blue_says_red = image_claim(s, f"src:{key}#{RIGHT}")
    text, pictures = _record(monkeypatch), _record_vision(monkeypatch)
    with override(llm_vision_model="vlm-test"):
        supported = link_check.check_claim(s["pid"], red)
        refused = link_check.check_claim(s["pid"], blue_says_red)
    assert not text  # images only: the text judge has nothing to read
    first = pictures[0][0]
    assert [size for _p, size in pictures] == [(50, 40), (50, 40)]
    assert RED_SENTENCE in first and "VISION_JUDGE" in first
    assert supported["verdict"] == "supports" and supported["decisive"]["selector"] == LEFT
    assert supported["rationale"].startswith("Vision model vlm-test:")
    (seen,) = supported["vision"]
    assert seen["model"] == "vlm-test" and seen["region"] == LEFT and seen["label"] == "supports"
    assert refused["verdict"] == "does_not_support" and refused["items"][0]["relevant"] is False
    assert claim(s["member"], s, red)["check"]["verdict"] == "supports"


def test_code_and_an_image_are_judged_each_by_its_own_model(app, fakes, monkeypatch):
    s = image_setup(app, fakes)
    key = _image(s)
    upload(s["member"], s["pid"], "print('nothing about colours')\n", name="other.py")
    cid = claim_on_sentence(s, ["src:other-py#L1", f"src:{key}#{RIGHT}"], sentence=BLUE_SENTENCE)
    text, pictures = _record(monkeypatch), _record_vision(monkeypatch)
    with override(llm_vision_model="vlm-test"):
        result = link_check.check_claim(s["pid"], cid)
    (prompt,) = text
    assert "nothing about colours" in prompt and "rect:" not in prompt
    assert len(pictures) == 1 and BLUE_SENTENCE in pictures[0][0]
    assert result["verdict"] == "supports" and result["decisive"]["address"].startswith(f"src:{key}@")
    relevant = {i["address"].split("@")[0]: i["relevant"] for i in result["items"]}
    assert relevant == {"src:other-py": False, f"src:{key}": True}
