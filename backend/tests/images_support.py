"""Helpers for the image source guards (ADR 2 stream S3): pictures made in memory, a verify project
whose manuscript has sentences about colours (the offline vision model sees the mean colour of what it
gets), uploads and claims on those sentences."""

from __future__ import annotations

import io
import struct
import zlib

from PIL import Image
from sources_support import claim_on_sentence
from verify_support import setup_project

RED, BLUE, GREEN = (220, 40, 40), (40, 80, 220), (40, 160, 60)
RED_SENTENCE = "The red region marks the hot path."
BLUE_SENTENCE = "The blue region marks the hot path."
TEXT = ("\\documentclass{article}\n\\begin{document}\n"
        f"{RED_SENTENCE}\n{BLUE_SENTENCE}\nWe build a new tool.\n\\end{{document}}\n")
LEFT, RIGHT = "rect:0,0,50,40", "rect:50,0,100,40"


def picture(width: int = 100, height: int = 40, left=RED, right=BLUE, fmt: str = "PNG", **save) -> bytes:
    """A ``width``×``height`` picture, its left half ``left`` and its right half ``right``."""
    img = Image.new("RGB", (width, height), right)
    img.paste(left, (0, 0, width // 2, height))
    buf = io.BytesIO()
    img.save(buf, format=fmt, **save)
    return buf.getvalue()


def claimed_size_png(width: int, height: int) -> bytes:
    """A tiny PNG whose header claims ``width``×``height`` (a decompression bomb's header)."""
    raw = bytearray(picture(4, 4))
    ihdr = 8 + 8  # signature, then length + type of the IHDR chunk
    raw[ihdr:ihdr + 8] = struct.pack(">II", width, height)
    crc = zlib.crc32(bytes(raw[12:ihdr + 13]))
    raw[ihdr + 13:ihdr + 17] = struct.pack(">I", crc)
    return bytes(raw)


def setup(app, fakes) -> dict:
    return setup_project(app, fakes, text=TEXT)


def upload_image(client, pid: str, data: bytes, name: str = "plot.png", key: str | None = None):
    return client.post(f"/api/projects/{pid}/sources/upload", files={"file": (name, data)},
                       data={"key": key} if key else {})


def image_claim(s: dict, address: str, sentence: str = RED_SENTENCE) -> str:
    return claim_on_sentence(s, [address], sentence=sentence)
