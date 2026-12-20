"""Guard (ADR 2 §8, open question 9 decided for S3: "confidential images reach tokens as no pixels"):
``read_source`` gives a token the cited region of an open image as PNG (``image_base64``, the raw bytes
on request) with what vision models said about it. Once a member marks the image confidential, a token
gets its size, the rectangle and the address only: no pixels, no raw bytes, no vision descriptions (they
are made from the pixels), also not in the checker's result of a claim citing it. Members and share-link
guests see open images through the image route (served inert: ``nosniff``, sandbox CSP), guests never a
confidential one, tokens never the route."""
# ruff: noqa: F811

import base64
import io

from db_fixtures import app, override, temp_db  # noqa: F401
from images_support import LEFT, image_claim, picture, setup, upload_image
from PIL import Image
from sources_support import guest, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers.writing import link_check


def _png_size(b64: str) -> tuple[int, int]:
    img = Image.open(io.BytesIO(base64.b64decode(b64)))
    assert img.format == "PNG"
    return img.size


def test_open_images_reach_tokens_as_pixels_and_confidential_ones_as_their_size_only(app, fakes):
    s = setup(app, fakes)
    key = upload_image(s["member"], s["pid"], picture()).json()["key"]
    cid = image_claim(s, f"src:{key}#{LEFT}")
    with override(llm_vision_model="vlm-test"):
        link_check.check_claim(s["pid"], cid)

    read = tool(s["token"], "read_source", source=key, selector=LEFT, include_raw=True)
    assert read.status_code == 200, read.text
    body = read.json()
    assert _png_size(body["image_base64"]) == (50, 40) and body["raw_base64"]
    assert body["locator"]["image"] == {"width": 100, "height": 40} and body["lines"] == []
    assert body["vision"][0]["model"] == "vlm-test"

    flip = s["member"].patch(f"/api/projects/{s['pid']}/sources/{key}", json={"confidential": True})
    assert flip.status_code == 200 and flip.json()["confidential"] is True
    secret = tool(s["token"], "read_source", source=key, selector=LEFT)
    assert secret.status_code == 200, secret.text
    body = secret.json()
    assert "image_base64" not in body and "vision" not in body and "Confidential image" in body["note"]
    assert body["locator"]["rects"] == [[0, 0, 50, 40]] and body["address"].endswith(f"#{LEFT}")
    assert tool(s["token"], "read_source", source=key, include_raw=True).status_code == 403
    listed = tool(s["token"], "list_project_claims").json()["claims"]
    (vision,) = next(c for c in listed if c["id"] == cid)["check"]["vision"]
    assert vision["label"] == "supports" and "description" not in vision and "mostly red" not in str(listed)


def test_the_image_route_serves_open_images_inert_and_never_to_tokens(app, fakes):
    s = setup(app, fakes)
    made = upload_image(s["member"], s["pid"], picture()).json()
    route = f"/api/projects/{s['pid']}/sources/{made['key']}/image"
    whole = s["member"].get(route)
    assert whole.status_code == 200 and whole.headers["content-type"] == "image/png"
    assert whole.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in whole.headers["content-security-policy"]
    assert whole.headers["cache-control"] == "private, no-cache"
    crop = s["member"].get(route, params={"selector": LEFT, "version": made["head"]["version"]})
    assert Image.open(io.BytesIO(crop.content)).size == (50, 40)
    assert "immutable" in crop.headers["cache-control"]
    scaled = s["member"].get(route, params={"max_side": 20})
    assert Image.open(io.BytesIO(scaled.content)).size == (20, 8)

    visitor = guest(app, s, "viewer")
    assert visitor.get(route).status_code == 200
    assert s["token"].get(route).status_code == 403
    s["member"].patch(f"/api/projects/{s['pid']}/sources/{made['key']}", json={"confidential": True})
    refused = visitor.get(route)  # ADR 10: the guest still lists it, its pixels stay inside
    assert refused.status_code == 403 and "confidential" in refused.text
    assert s["member"].get(route).status_code == 200
