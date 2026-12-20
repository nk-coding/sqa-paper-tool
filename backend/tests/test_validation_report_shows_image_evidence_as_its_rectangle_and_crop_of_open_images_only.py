"""Guard (ADR 2 §7, §8, stream S3): image evidence in the validation report reads as its address, the
cited rectangle and a note (an image has no text) in every format. The HTML page embeds the crop as a
``data:`` PNG and the zip adds it as ``evidence/<n>-<address>.png``, for open images only: a
confidential image is listed by address and rectangle with its excerpt withheld (ADR 10), and its
pixels never leave in a report."""
# ruff: noqa: F811

import base64
import io
import re
import zipfile

from db_fixtures import app, temp_db  # noqa: F401
from images_support import BLUE_SENTENCE, LEFT, RIGHT, image_claim, picture, setup, upload_image
from PIL import Image
from writing_fakes import fakes  # noqa: F401


def _report(s, fmt: str):
    out = s["member"].get(f"/api/projects/{s['pid']}/validation-groups/report", params={"format": fmt})
    assert out.status_code == 200, out.text
    return out


def test_open_image_crops_are_in_the_html_and_the_zip_and_confidential_ones_nowhere(app, fakes):
    s = setup(app, fakes)
    open_key = upload_image(s["member"], s["pid"], picture()).json()["key"]
    secret = upload_image(s["member"], s["pid"], picture(), name="secret.png").json()
    s["member"].patch(f"/api/projects/{s['pid']}/sources/{secret['key']}", json={"confidential": True})
    image_claim(s, f"src:{open_key}#{LEFT}")
    image_claim(s, f"src:{secret['key']}#{RIGHT}", sentence=BLUE_SENTENCE)

    md = _report(s, "md").text
    assert f"src:{open_key}@" in md and LEFT in md and "Image region 50×40 px at (0, 0) of a 100×40 px" in md
    assert f"src:{secret['key']}@" in md and f"{RIGHT}, excerpt withheld (confidential)" in md

    page = _report(s, "html").text
    crops = re.findall(r'<img class=crop alt="([^"]+)" src="data:image/png;base64,([^"]+)">', page)
    assert [alt.split("@")[0] for alt, _ in crops] == [f"src:{open_key}"]
    assert Image.open(io.BytesIO(base64.b64decode(crops[0][1]))).size == (50, 40)
    assert "<script" not in page.lower()

    names = zipfile.ZipFile(io.BytesIO(_report(s, "zip").content)).namelist()
    pngs = [n for n in names if n.endswith(".png")]
    assert len(pngs) == 1 and open_key in pngs[0] and pngs[0].replace(".png", ".txt") in names
    assert not any(secret["key"] in n for n in names)
