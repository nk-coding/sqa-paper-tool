"""Guard (ADR 2 §1, §9, stream S3): image sources are PNG, JPEG or WebP of at most 20 MB and 50 Mpx,
decoded by Pillow with its decompression-bomb guard on. SVG is refused (by name and by content), so are
files over 20 MB, headers that claim more than 50 Mpx (checked before any pixel is decoded, also past
Pillow's own bomb limits), truncated files and bytes that only pretend to be an image. A refused upload
leaves no source behind; agents get the same refusals through ``upload_source``."""
# ruff: noqa: F811

import base64

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from images_support import claimed_size_png, picture, setup, upload_image
from PIL import Image
from sources_support import tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers.access.common import AccessError
from sqa_papers.sources import pixels

SVG = b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"></svg>'


@pytest.mark.parametrize(("name", "data", "status", "says"), [
    ("plot.svg", SVG, 422, "SVG images are not supported"),
    ("plot.png", SVG, 422, "SVG images are not supported"),
    ("plot.png", b"\x89PNG\r\n\x1a\n" + bytes(21 * 1024 * 1024), 413, "larger than 20 MB"),
    ("plot.png", claimed_size_png(8000, 8000), 413, "at most 50 Mpx"),
    ("plot.png", claimed_size_png(10_000, 10_000), 413, "decompression bomb"),
    ("plot.png", claimed_size_png(20_000, 20_000), 413, "decompression bomb"),
    ("plot.png", picture()[:-40], 422, "cannot be decoded"),
    ("plot.png", b"\x89PNG\r\n\x1a\n not really a picture", 422, "not a PNG, JPEG or WebP image"),
])
def test_bad_images_are_refused_and_leave_no_source(app, fakes, name, data, status, says):
    s = setup(app, fakes)
    refused = upload_image(s["member"], s["pid"], data, name)
    assert refused.status_code == status and says in refused.text, refused.text
    assert s["member"].get(f"/api/projects/{s['pid']}/sources").json() == []


def test_agents_get_the_same_refusal(app, fakes):
    s = setup(app, fakes)
    refused = tool(s["token"], "upload_source", filename="bomb.png",
                   content_base64=base64.b64encode(claimed_size_png(10_000, 10_000)).decode())
    assert refused.status_code == 413 and "decompression bomb" in refused.text
    made = tool(s["token"], "upload_source", filename="plot.jpg",
                content_base64=base64.b64encode(picture(fmt="JPEG", quality=95)).decode())
    assert made.status_code == 200 and made.json()["source"]["format"] == "jpeg", made.text


def test_pillows_bomb_guard_stays_on():
    assert Image.MAX_IMAGE_PIXELS and Image.MAX_IMAGE_PIXELS > pixels.MAX_PIXELS
    with pytest.raises(AccessError):
        pixels.decode(claimed_size_png(20_000, 20_000))
