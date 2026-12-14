"""Project-relative paths: validation (nothing may escape the project) and file kinds."""

from __future__ import annotations

import mimetypes
import posixpath
import re
import unicodedata

from .errors import Invalid

MAX_PATH = 512
MAX_SEGMENT = 255
FORBIDDEN_SEGMENTS = {".", "..", ".git"}
_DRIVE = re.compile(r"^[A-Za-z]:")
# The main file reaches latexmk/texcount command lines (compiler/sqa_compiler/workspace.safe_main
# enforces the same): word characters, ".", "+", "-", inner spaces; first character a word character.
_MAIN_SEGMENT = re.compile(r"\w(?:[\w.+ -]*[\w.+-])?")

# Uploaded files with these extensions become live (Yjs) text documents if they are UTF-8.
TEXT_EXTENSIONS = {
    ".tex", ".bib", ".sty", ".cls", ".bst", ".bbx", ".cbx", ".dtx", ".ins", ".ltx", ".def", ".cfg",
    ".clo", ".fd", ".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".dat", ".json", ".yaml",
    ".yml", ".xml", ".svg", ".tikz", ".pgf", ".asy", ".gnuplot", ".py", ".r", ".m", ".lua", ".sh",
    ".latexmkrc", ".gitignore", ".bbl", ".toml", ".ini", ".log", ".hyl", ".drawio",
}
TEXT_NAMES = {"latexmkrc", ".latexmkrc", "makefile", "readme", "license", ".gitignore"}
TEXT_MIMES = {
    ".tex": "text/x-tex", ".sty": "text/x-tex", ".cls": "text/x-tex", ".bib": "text/x-bibtex",
    ".md": "text/markdown", ".csv": "text/csv", ".json": "application/json", ".svg": "image/svg+xml",
    ".hyl": "text/x-hylimo", ".drawio": "application/vnd.jgraph.mxfile",
}


def normalise(raw: str) -> str:
    """A clean project-relative path or ``Invalid``: no absolute paths, backslashes, ``..``,
    ``.``, ``.git``, empty segments, segments starting with ``-`` (they would read as command-line
    options to the TeX tools) or control characters. A trailing slash is dropped."""
    if not isinstance(raw, str):
        raise Invalid("path must be a string")
    path = unicodedata.normalize("NFC", raw.strip())
    if path.endswith("/"):
        path = path.rstrip("/")
    if not path:
        raise Invalid("path is empty")
    if path.startswith("/") or "\\" in path or _DRIVE.match(path):
        raise Invalid("path must be relative and use forward slashes")
    if any(ord(c) < 32 or ord(c) == 127 for c in path):
        raise Invalid("path contains control characters")
    if len(path) > MAX_PATH:
        raise Invalid("path is too long")
    for segment in path.split("/"):
        if not segment or segment in FORBIDDEN_SEGMENTS or len(segment) > MAX_SEGMENT:
            raise Invalid(f"invalid path segment {segment!r}")
        if segment.startswith("-"):
            raise Invalid(f"path segments must not start with '-': {segment!r}")
    if posixpath.normpath(path) != path:
        raise Invalid("path is not normalised")
    return path


def is_safe_main(path: str) -> bool:
    """Whether ``path`` (already normalised) may be the main file of a build."""
    return bool(path) and all(_MAIN_SEGMENT.fullmatch(seg) for seg in path.split("/"))


def parents(path: str) -> list[str]:
    """Ancestor folders, outermost first: ``a/b/c.tex`` → ``["a", "a/b"]``."""
    parts = path.split("/")[:-1]
    return ["/".join(parts[: i + 1]) for i in range(len(parts))]


def is_text_name(path: str) -> bool:
    name = path.rsplit("/", 1)[-1].lower()
    ext = posixpath.splitext(name)[1]
    return ext in TEXT_EXTENSIONS or name in TEXT_NAMES


def mime_for(path: str, kind: str) -> str:
    ext = posixpath.splitext(path.lower())[1]
    if kind == "text":
        return TEXT_MIMES.get(ext, "text/plain")
    return mimetypes.guess_type(path)[0] or "application/octet-stream"
