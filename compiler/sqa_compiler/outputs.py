"""Post-processing of TeX outputs: project-relative SyncTeX paths and texcount parsing."""

from __future__ import annotations

import gzip
import io
import posixpath
import re

_INPUT_RE = re.compile(rb"^(Input:\d+:)(.*)$")
# Largest inflated SyncTeX file handled. A real one is a few MB per 100 pages; a document can make
# the engine write a small .synctex.gz that inflates to gigabytes. Over the cap the build simply
# has no SyncTeX (``SynctexTooLarge`` is a ValueError, which the caller treats as "no SyncTeX").
MAX_SYNCTEX_INFLATED = 128 * 1024 * 1024


class SynctexTooLarge(ValueError):
    """The SyncTeX output inflates past ``MAX_SYNCTEX_INFLATED``."""


def relative_source(path: str, roots: list[str]) -> str:
    """``/work/./sec/a.tex`` → ``sec/a.tex``; paths outside the project stay absolute."""
    for root in roots:
        root = root.rstrip("/") + "/"
        if path.startswith(root):
            rel = posixpath.normpath(path[len(root):])
            return rel[2:] if rel.startswith("./") else rel
    if path.startswith("./"):
        return posixpath.normpath(path)
    return path


_INPUT = re.compile(rb"^\\@input\{([^{}]+\.aux)\}", re.MULTILINE)
_BIBCITE = re.compile(rb"^\\bibcite.*$", re.MULTILINE)
MAX_CITES = 2 * 1024 * 1024  # bytes of citation lines returned at most


def included_aux(aux: bytes) -> list[str]:
    """The .aux files of ``\\include``d chapters the main one reads in, as paths below the output folder
    (the file is untrusted: a path that is absolute or climbs is left out)."""
    names = (m.decode("utf-8", "replace") for m in _INPUT.findall(aux))
    return [n for n in names if "\0" not in n and not {"", ".", ".."} & set(n.split("/"))]


def cite_lines(auxes: list[bytes]) -> bytes:
    """Only the ``\\bibcite`` lines (which label each cited key prints), not the rest of the .aux."""
    return b"\n".join(line for aux in auxes for line in _BIBCITE.findall(aux))[:MAX_CITES]


def rewrite_synctex(data: bytes, roots: list[str]) -> bytes:
    """gunzip (at most ``MAX_SYNCTEX_INFLATED`` bytes, else ``SynctexTooLarge``), rewrite
    ``Input:<tag>:<path>`` lines to project-relative paths, gzip."""
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as fh:
        raw = fh.read(MAX_SYNCTEX_INFLATED + 1)
    if len(raw) > MAX_SYNCTEX_INFLATED:
        raise SynctexTooLarge(f"SyncTeX inflates past {MAX_SYNCTEX_INFLATED // 2**20} MB")
    lines = raw.split(b"\n")
    for i, line in enumerate(lines):
        if not line.startswith(b"Input:"):
            continue
        m = _INPUT_RE.match(line)
        if m:
            path = m.group(2).decode("utf-8", "surrogateescape")
            new = relative_source(path, roots).encode("utf-8", "surrogateescape")
            lines[i] = m.group(1) + new
    return gzip.compress(b"\n".join(lines), compresslevel=6, mtime=0)


_TEXCOUNT_KEYS = {
    "Words in text": "words",
    "Words in headers": "headers",
    "Words outside text (captions, etc.)": "captions",
    "Number of math inlines": "math_inline",
    "Number of math displayed": "math_display",
}
_BLOCK_RE = re.compile(r"^(File|Included file|File\(s\) total|Total)(?::\s*(.*))?$")


def _empty_counts() -> dict[str, int]:
    return {v: 0 for v in _TEXCOUNT_KEYS.values()}


def parse_texcount(text: str, roots: list[str]) -> dict:
    """Parse ``texcount -inc -sum`` (or ``-total``) output into the API's wordcount shape."""
    per_file: list[dict] = []
    total: dict[str, int] | None = None
    current: dict | None = None
    for line in text.splitlines():
        block = _BLOCK_RE.match(line.strip())
        if block:
            kind, name = block.group(1), (block.group(2) or "").strip()
            current = _empty_counts()
            if kind in ("File(s) total", "Total"):
                total = current
            else:
                per_file.append({"path": relative_source(name, roots), **current})
                current = per_file[-1]
            continue
        key, sep, value = line.partition(":")
        if current is not None and sep and key.strip() in _TEXCOUNT_KEYS:
            try:
                current[_TEXCOUNT_KEYS[key.strip()]] = int(value.strip())
            except ValueError:
                pass
    if total is None:
        total = _empty_counts()
        for entry in per_file:
            for key in total:
                total[key] += entry[key]
    return {**total, "per_file": per_file}
