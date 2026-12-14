"""``image``: PNG, JPEG or WebP up to 20 MB and 50 Mpx (an upload or a project file), cited by
rectangles in pixels: ``rect:x0,y0,x1,y1`` (top-left origin, like PDF rects; x0 < x1, y0 < y1).

An image has **no text layer**: what a vision model says about it goes to ``source_vision`` (beside
the version, never into ``text_layer``; ``sources.vision``). The checker judges image evidence only
with a vision model (``LLM_VISION_MODEL``); without one it answers ``cannot_judge`` "images are
verified by people" (``judged = False``, ``vision = True``).

The span hash covers the decoded RGBA pixels of the region (``pixels.region_sha``), so a new version
makes a citing claim ``changed`` only when the cited rectangle's pixels changed. Following a new
version keeps the rectangle when the dimensions are equal; a resized image loses it (a person
re-draws it). Fractional coordinates are widened to whole pixels; a rectangle outside the image is
refused.
"""

from __future__ import annotations

import math

from ...access.common import AccessError
from .. import pixels
from . import Prepared, Resolver, Span, register


def box_of(parsed: dict, size: tuple[int, int]) -> pixels.Box:
    """The whole-pixel box of a parsed ``rect`` selector inside an image of ``size``, else 422."""
    x0, y0, x1, y1 = parsed["rects"][0]
    box = (math.floor(x0), math.floor(y0), math.ceil(x1), math.ceil(y1))
    width, height = size
    if box[0] < 0 or box[1] < 0 or box[2] > width or box[3] > height:
        raise AccessError(f"rect:{','.join(map(str, box))} is outside the image ({width}×{height} px)",
                          "invalid", 422)
    return box


def selector_of(box: pixels.Box) -> str:
    return "rect:" + ",".join(str(v) for v in box)


class ImageResolver(Resolver):
    kind = "image"
    selectors = ("rect",)
    judged = False   # never read as text by the checker
    vision = True    # the vision judge reads it when LLM_VISION_MODEL is set
    max_bytes = pixels.MAX_BYTES
    # SVG too, so it is refused with a reason instead of becoming code
    extensions = (".png", ".jpg", ".jpeg", ".webp", ".svg", ".svgz")

    def prepare(self, data: bytes, name: str) -> Prepared:
        facts = pixels.facts(data, name or "image")
        meta = {k: facts[k] for k in ("width", "height", "frames")}
        return Prepared(mime=facts["mime"], format=facts["format"], meta=meta)

    def box(self, version, selector: str) -> pixels.Box | None:
        """The box a selector names (None: the whole image)."""
        parsed = self.check_selector(selector)
        if parsed["kind"] == "whole":
            return None
        return box_of(parsed, pixels.size_of(version.sha256))

    def resolve(self, version, selector: str) -> Span:
        width, height = pixels.size_of(version.sha256)
        box = self.box(version, selector)
        whole = (0, 0, width, height)
        cited = box or whole
        locator = {"kind": "rect", "rects": [list(cited)], "unit": "px",
                   "image": {"width": width, "height": height}}
        size = f"{cited[2] - cited[0]}×{cited[3] - cited[1]} px"
        label = f"rect {','.join(map(str, cited))} ({size})" if box else f"whole image ({size})"
        return Span(selector_of(box) if box else "", "", locator, pixels.region_sha(version.sha256, cited),
                    label)

    def follow(self, old, new, selector: str) -> str | None:
        parsed = self.check_selector(selector)
        if parsed["kind"] == "whole":
            return ""
        if pixels.size_of(old.sha256) != pixels.size_of(new.sha256):
            return None
        return selector_of(box_of(parsed, pixels.size_of(new.sha256)))


register(ImageResolver())
