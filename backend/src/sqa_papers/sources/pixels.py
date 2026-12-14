"""Decoded pixels of image sources (ADR 2 §1, §3, §9): the one place that opens image bytes.

Images are decoded with Pillow (MIT-CMU, permissive; docs/develop/licensing.md) and only as PNG,
JPEG or WebP (``formats`` is passed to ``Image.open``, so no other decoder ever sees the bytes; SVG
is never parsed). Pillow's decompression-bomb guard stays on (``Image.MAX_IMAGE_PIXELS`` is never
lifted), and the stricter source limits come first: at most ``MAX_BYTES`` and ``MAX_PIXELS``, checked
on the header before any pixel is decoded.

Pixel coordinates are those of the picture as people see it: the EXIF orientation of a photo is
applied (``ImageOps.exif_transpose``), as browsers do when they show it, so a rectangle drawn in the
viewer names the same pixels here. Span hashes cover the decoded RGBA pixels of the region and its
size, so re-encoding the same picture (PNG ↔ lossless WebP, other compression) changes no cited span.
Decoded images and region hashes are cached by the version's sha256 (versions never change).
"""

from __future__ import annotations

import hashlib
import io
import warnings
from functools import lru_cache

from PIL import Image, ImageOps, UnidentifiedImageError

from .. import blobs
from ..access.common import AccessError

FORMATS = {"PNG": ("png", "image/png"), "JPEG": ("jpeg", "image/jpeg"), "WEBP": ("webp", "image/webp")}
MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 50_000_000
_SWAPPED = (5, 6, 7, 8)  # EXIF orientations that turn the picture by 90°
Box = tuple[int, int, int, int]


def _refuse(detail: str, code: str = "invalid", status: int = 422) -> AccessError:
    return AccessError(detail, code, status)


def looks_like_svg(data: bytes, name: str = "") -> bool:
    head = data[:512].lstrip().lower()
    named = name.lower().endswith((".svg", ".svgz"))
    return named or (head.startswith((b"<?xml", b"<svg")) and b"<svg" in head)


def open_image(data: bytes, what: str = "image") -> Image.Image:
    """The image (header read, pixels not yet decoded) after the size, pixel and format checks."""
    if len(data) > MAX_BYTES:
        raise _refuse(f"{what} is larger than {MAX_BYTES // 2**20} MB", "too_large", 413)
    if looks_like_svg(data, what):
        raise _refuse(f"{what}: SVG images are not supported; export the figure as PNG")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data), formats=list(FORMATS))
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise _refuse(f"{what} has too many pixels (decompression bomb guard)", "too_large", 413) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise _refuse(f"{what} is not a PNG, JPEG or WebP image") from exc
    width, height = img.size
    if width * height > MAX_PIXELS:
        raise _refuse(f"{what} has {width}×{height} pixels; at most {MAX_PIXELS // 1_000_000} Mpx",
                      "too_large", 413)
    return img


def decode(data: bytes, what: str = "image") -> Image.Image:
    """All pixels as RGBA, EXIF orientation applied (the first frame of an animation)."""
    img = open_image(data, what)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img.load()
            upright = ImageOps.exif_transpose(img) or img
            return upright.convert("RGBA")
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise _refuse(f"{what} has too many pixels (decompression bomb guard)", "too_large", 413) from exc
    except (OSError, ValueError, SyntaxError) as exc:
        raise _refuse(f"{what} cannot be decoded ({type(exc).__name__}: {exc})") from exc


def facts(data: bytes, what: str = "image") -> dict:
    """``{format, mime, width, height, frames}`` of valid image bytes; decodes every pixel once, so a
    truncated or broken file is refused at upload and never later."""
    img = open_image(data, what)
    fmt, mime = FORMATS[img.format]
    frames = int(getattr(img, "n_frames", 1) or 1)
    width, height = decode(data, what).size
    return {"format": fmt, "mime": mime, "width": width, "height": height, "frames": frames}


@lru_cache(maxsize=64)
def size_of(sha256: str) -> tuple[int, int]:
    """(width, height) of a stored version as people see it (header only)."""
    img = open_image(blobs.read(sha256))
    width, height = img.size
    orientation = img.getexif().get(0x0112)
    return (height, width) if orientation in _SWAPPED else (width, height)


@lru_cache(maxsize=1)
def _decoded(sha256: str) -> Image.Image:
    return decode(blobs.read(sha256))


@lru_cache(maxsize=512)
def region_sha(sha256: str, box: Box) -> str:
    """sha256 over ``rgba <w> <h>`` and the region's RGBA bytes (the span hash of a rect)."""
    region = _decoded(sha256).crop(box)
    head = f"rgba {region.width} {region.height}\n".encode()
    return hashlib.sha256(head + region.tobytes()).hexdigest()


def crop_png(sha256: str, box: Box | None = None, max_side: int | None = None) -> tuple[bytes, int, int]:
    """The region (default: the whole image) as PNG, scaled down to ``max_side`` on its longer side;
    returns ``(png, width, height)`` of what was encoded."""
    img = _decoded(sha256)
    region = img.crop(box) if box else img.copy()
    if max_side and max(region.size) > max_side:
        region.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    region.save(buf, format="PNG")
    return buf.getvalue(), region.width, region.height
