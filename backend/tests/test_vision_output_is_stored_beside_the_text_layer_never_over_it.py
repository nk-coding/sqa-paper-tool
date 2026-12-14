"""Guard (ADR 2 §3, §6; invariant "the extracted text layer is the truth"): what the vision model says
about an image region is stored in ``source_vision`` (one row per version, region and model) and never
in the version's ``text_layer`` or ``meta``, and never as the evidence's text. Readers get it as a
separate ``vision`` list beside the (empty) text; a second model adds its own row instead of replacing
the first one's."""
# ruff: noqa: F811

from db_fixtures import app, override, temp_db  # noqa: F401
from images_support import LEFT, image_claim, picture, setup, upload_image
from sources_support import claim
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import link_check


def _rows(version_id: str) -> list[dict]:
    with db.connection() as conn:
        return conn.execute("SELECT region, model, description FROM source_vision WHERE version_id = %s "
                            "ORDER BY model", (version_id,)).fetchall()


def _version(source_key: str, pid: str) -> dict:
    with db.connection() as conn:
        return conn.execute("SELECT v.* FROM source_versions v JOIN sources s ON s.head_version_id = v.id "
                            "WHERE s.project_id = %s AND s.key = %s", (pid, source_key)).fetchone()


def test_vision_descriptions_go_to_source_vision_and_nowhere_else(app, fakes):
    s = setup(app, fakes)
    key = upload_image(s["member"], s["pid"], picture()).json()["key"]
    before = _version(key, s["pid"])
    assert before["text_layer"] is None and before["meta"] == {"width": 100, "height": 40, "frames": 1}
    cid = image_claim(s, f"src:{key}#{LEFT}")
    with override(llm_vision_model="vlm-a"):
        result = link_check.check_claim(s["pid"], cid)
    with override(llm_vision_model="vlm-b"):
        link_check.check_claim(s["pid"], cid)

    rows = _rows(str(before["id"]))
    assert [(r["region"], r["model"]) for r in rows] == [(LEFT, "vlm-a"), (LEFT, "vlm-b")]
    assert rows[0]["description"] == result["vision"][0]["description"]
    assert "mostly red" in rows[0]["description"]

    after = _version(key, s["pid"])
    assert after["text_layer"] is None and after["meta"] == before["meta"] and after["id"] == before["id"]
    (item,) = claim(s["member"], s, cid)["evidence"]
    assert item["text"] == "" and "mostly red" not in str(item)

    content = s["member"].get(f"/api/projects/{s['pid']}/sources/{key}/content", params={"selector": LEFT})
    assert content.status_code == 200, content.text
    body = content.json()
    assert body["text"] == "" and {v["model"] for v in body["vision"]} == {"vlm-a", "vlm-b"}
    whole = s["member"].get(f"/api/projects/{s['pid']}/sources/{key}/content").json()
    assert whole["vision"] == []  # stored per region: the whole image has no description yet
