"""Guard (ADR 2 §2, §3, stream S3): image evidence cites a rectangle in pixels (``rect:x0,y0,x1,y1``,
top-left origin) and its span hash covers the decoded pixels of that rectangle. A new version of the
image moves the evidence onto it: the same pixels in another encoding (PNG → lossless WebP) or a change
outside the rectangle leave the claim's fingerprint and its review alone; a change inside the rectangle
makes the claim ``changed`` and keeps the previous version for the diff; a resized image loses the
rectangle. Rectangles outside the image are refused, fractional ones widen to whole pixels. A PNG in
the project tree becomes an image source the same way (``add_source``, ``file:`` addresses)."""
# ruff: noqa: F811

import base64

from db_fixtures import app, temp_db  # noqa: F401
from images_support import BLUE, GREEN, LEFT, RED, image_claim, picture, setup, upload_image
from sources_support import claim, tool, verify
from writing_fakes import fakes  # noqa: F401


def _item(s, cid) -> dict:
    (item,) = claim(s["member"], s, cid)["evidence"]
    return item


def test_a_rectangle_follows_new_versions_and_changes_only_with_its_pixels(app, fakes):
    s = setup(app, fakes)
    first = upload_image(s["member"], s["pid"], picture())
    assert first.status_code == 201, first.text
    key = first.json()["key"]
    cid = image_claim(s, f"src:{key}#{LEFT}")
    item = _item(s, cid)
    assert item["address"] == f"src:{key}@{first.json()['head']['version']}#{LEFT}"
    assert item["locator"] == {"kind": "rect", "rects": [[0, 0, 50, 40]], "unit": "px",
                               "image": {"width": 100, "height": 40}}
    verify(s, cid)
    fingerprint = claim(s["member"], s, cid)["fingerprint"]

    webp = upload_image(s["member"], s["pid"], picture(fmt="WEBP", lossless=True), "plot.webp", key=key)
    assert webp.status_code == 201 and webp.json()["new_version"] is True, webp.text
    item = _item(s, cid)
    assert item["version"] == webp.json()["head"]["version"] and item["prev_version"] is None
    elsewhere = upload_image(s["member"], s["pid"], picture(right=GREEN), key=key).json()
    assert _item(s, cid)["version"] == elsewhere["head"]["version"]
    after = claim(s["member"], s, cid)
    assert after["fingerprint"] == fingerprint and after["review"]["status"] == "verified"

    inside = upload_image(s["member"], s["pid"], picture(left=BLUE, right=GREEN), key=key).json()
    item = _item(s, cid)
    assert item["state"] == "current" and item["selector"] == LEFT
    assert item["version"] == inside["head"]["version"]
    assert (item["prev_version"], item["prev_selector"]) == (elsewhere["head"]["version"], LEFT)
    assert claim(s["member"], s, cid)["review"]["status"] == "changed"

    upload_image(s["member"], s["pid"], picture(width=120, left=RED), key=key)
    assert _item(s, cid)["state"] == "lost"


def test_rectangles_outside_the_image_are_refused_and_fractions_widen(app, fakes):
    s = setup(app, fakes)
    key = upload_image(s["member"], s["pid"], picture()).json()["key"]
    base = f"/api/projects/{s['pid']}/sources/{key}/content"
    outside = s["member"].get(base, params={"selector": "rect:90,0,101,40"})
    assert outside.status_code == 422 and "outside the image (100×40 px)" in outside.text
    assert s["member"].get(base, params={"selector": "L1-L3"}).status_code == 422
    widened = s["member"].get(base, params={"selector": "rect:0.5,0.2,49.5,39.1"}).json()
    assert widened["selector"] == LEFT and widened["address"].endswith(f"#{LEFT}")


def test_a_png_in_the_project_tree_becomes_an_image_source(app, fakes):
    s = setup(app, fakes)
    up = tool(s["token"], "upload_project_file", path="figures/plot.png",
              content_base64=base64.b64encode(picture()).decode())
    assert up.status_code == 200, up.text
    cid = image_claim(s, f"file:figures/plot.png#{LEFT}")
    item = _item(s, cid)
    assert item["kind"] == "image" and item["path"] == "figures/plot.png" and item["selector"] == LEFT
    added = tool(s["token"], "add_source", project_file="figures/plot.png")
    assert added.status_code == 200 and added.json()["source"]["kind"] == "image", added.text
