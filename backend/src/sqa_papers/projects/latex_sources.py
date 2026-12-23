"""Reading an unknown LaTeX project (:mod:`.latex_import`): file encodings, its main document, its engine.

Overleaf's *Download source* carries neither the main document nor the compiler, so both are read from
the sources; the importer can change them afterwards. Pure functions over ``{path: text}``.
"""

from __future__ import annotations

import codecs
import posixpath
import re

from .paths import is_safe_main

# inputenc option → Python codec; what a file of that encoding is read with.
_CODECS = {"latin1": "cp1252", "ansinew": "cp1252", "cp1252": "cp1252", "latin9": "iso8859-15",
           "latin2": "iso8859-2", "latin5": "iso8859-9", "latin10": "iso8859-16", "cp1250": "cp1250",
           "cp1251": "cp1251", "koi8-r": "koi8-r", "cp437": "cp437", "cp850": "cp850", "cp852": "cp852",
           "applemac": "mac_roman", "macce": "mac_latin2"}
# Text a LaTeX project is written in; other non-UTF-8 files stay the bytes they are.
_CONVERTED = (".tex", ".ltx", ".bib", ".bbl", ".sty", ".cls", ".bst", ".bbx", ".cbx", ".def", ".cfg",
              ".clo", ".tikz", ".pgf", ".txt", ".md")
_COMMENT = re.compile(r"(?<!\\)%[^\n]*")
_INPUTENC = re.compile(r"(\\(?:usepackage|RequirePackage)\s*\[)([^\]]*)(\]\s*\{inputenc\})")


def without_comments(text: str) -> str:
    """``text`` with comments blanked out (offsets unchanged)."""
    return _COMMENT.sub(lambda m: " " * len(m.group(0)), text)


# ── encodings ────────────────────────────────────────────────────────────────────────


def declared_codec(files: list[bytes]) -> str:
    """The codec of the encoding the documents declare with inputenc; Windows Latin 1 without one."""
    for data in files:
        for m in _INPUTENC.finditer(without_comments(data.decode("latin-1"))):
            for option in m.group(2).split(","):
                if codec := _CODECS.get(option.strip().lower()):
                    return codec
    return "cp1252"


def to_utf8(path: str, data: bytes, codec: str) -> str | None:
    """The text of a LaTeX source that is not UTF-8; None for UTF-8 ones and for everything else."""
    if not path.lower().endswith(_CONVERTED):
        return None
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", "replace")
    if b"\x00" in data:
        return None
    try:
        data.decode("utf-8")
        return None
    except UnicodeDecodeError:
        pass
    try:
        return data.decode(codec)
    except UnicodeDecodeError:
        return data.decode("latin-1")


def declare_utf8(text: str) -> str:
    """Every inputenc declaration of an older encoding says utf8: the editor keeps files in UTF-8."""
    def option(value: str) -> str:
        return "utf8" if value.strip().lower() in _CODECS else value

    out, end = [], 0
    for m in _INPUTENC.finditer(without_comments(text)):
        out += [text[end:m.start(2)], ",".join(option(o) for o in text[m.start(2):m.end(2)].split(","))]
        end = m.end(2)
    return "".join([*out, text[end:]])


# ── the main document ────────────────────────────────────────────────────────────────

_CLASS = re.compile(r"\\documentclass\s*(?:\[[^\]]*\])?\s*\{\s*([^{}]*?)\s*\}")
_ROOT_HINT = re.compile(r"^\s*%\s*!\s*T[eE]X\s+root\s*=\s*(\S.*?)\s*$", re.MULTILINE)
_REFERENCE = re.compile(r"\\(input|include|subfile|usepackage|RequirePackage|documentclass|LoadClass"
                        r"|includegraphics|bibliography|addbibresource)\*?\s*(?:\[[^\]]*\]\s*)?\{([^{}]*)\}")
_EXTENSIONS = ("", ".tex", ".sty", ".cls", ".bib", ".pdf", ".png", ".jpg", ".jpeg", ".eps")
_PARTS = {"subfiles", "standalone"}  # classes of documents that are part of another one
_MAIN_NAMES = ("main", "paper", "manuscript", "article", "thesis", "dissertation", "ms", "root", "report")
_SIDE_NAMES = re.compile(r"cover|letter|response|rebuttal|review|supp|appendix|poster|slides|template|sample"
                         r"|example|diff|old|backup", re.IGNORECASE)


def _resolve(name: str, base: str, paths: set[str]) -> tuple[str, bool] | None:
    """``(path, found from the project root)`` of a referenced file; LaTeX here runs in the root."""
    for from_root, folder in ((True, ""), (False, base)):
        for ext in _EXTENSIONS:
            path = posixpath.normpath(posixpath.join(folder, name.strip() + ext))
            if path in paths:
                return path, from_root
    return None


def _references(path: str, texts: dict[str, str], paths: set[str]) -> list[tuple[str, bool]]:
    names = (n for m in _REFERENCE.finditer(without_comments(texts[path])) for n in m.group(2).split(","))
    found = (_resolve(n, posixpath.dirname(path), paths) for n in names if n.strip())
    return [f for f in found if f]


def closure(main: str, texts: dict[str, str], paths: set[str]) -> tuple[list[str], bool]:
    """The text files ``main`` loads (itself first), and whether some file it loads is only found from
    the folder of the file naming it, not from the project root."""
    seen, queue, astray = [main], [main], False
    while queue:
        for path, from_root in _references(queue.pop(), texts, paths):
            astray = astray or not from_root
            if path in texts and path not in seen:
                seen.append(path)
                queue.append(path)
    return seen, astray


def documents(texts: dict[str, str], paths: set[str]) -> list[str]:
    """The ``.tex`` files that can be the main file, the likeliest first."""
    roots = [p for p in texts if p.lower().endswith(".tex") and is_safe_main(p)
             and _CLASS.search(without_comments(texts[p]))]
    loaded = {q for p in roots for q in closure(p, texts, paths)[0][1:]}
    hinted = [posixpath.normpath(posixpath.join(posixpath.dirname(p), m.group(1)))
              for p, text in texts.items() for m in _ROOT_HINT.finditer(text)]

    def rank(path: str) -> tuple:
        stem = posixpath.splitext(posixpath.basename(path))[0].lower()
        text = without_comments(texts[path])
        name = _MAIN_NAMES.index(stem) if stem in _MAIN_NAMES else len(_MAIN_NAMES)
        return (_CLASS.search(text).group(1) in _PARTS or path in loaded, "\\begin{document}" not in text,
                -hinted.count(path), path.count("/"), bool(_SIDE_NAMES.search(stem)), name,
                -sum(len(texts[p]) for p in closure(path, texts, paths)[0]), path)
    return sorted(roots, key=rank)


# ── the engine ───────────────────────────────────────────────────────────────────────

_MAGIC = re.compile(r"^\s*%\s*!\s*T[eE]X\s+(?:TS-)?program\s*=\s*(pdf|xe|lua)(?:la)?tex", re.MULTILINE | re.I)
_PDF_MODE = re.compile(r"^\s*\$pdf_mode\s*=\s*(\d)", re.MULTILINE)
_COMMAND = re.compile(r"^\s*\$pdflatex\s*=\s*['\"].*?\b(xe|lua)latex", re.MULTILINE)
_PACKAGES = re.compile(r"\\(?:usepackage|RequirePackage)\s*(?:\[[^\]]*\]\s*)?\{([^{}]*)\}")
_ANY_ENGINE = re.compile(r"\\if(?:xetex|luatex|pdftex|tutex)\b", re.IGNORECASE)
_LUA = {"luacode", "luatexja", "luatexja-fontspec", "luatexja-preset", "luatextra", "luamplib", "lua-ul"}
_XE = {"xecjk", "mathspec", "xltxtra", "xunicode", "zxjatype", "xetexko"}
_UNICODE = {"fontspec", "unicode-math", "polyglossia"}  # XeLaTeX or LuaLaTeX
RC_NAMES = ("latexmkrc", ".latexmkrc")


def _rc_engine(text: str) -> str | None:
    text = re.sub(r"#[^\n]*", "", text)
    if m := _PDF_MODE.search(text):
        if found := {"4": "lualatex", "5": "xelatex"}.get(m.group(1)):
            return found
    m = _COMMAND.search(text)
    return f"{m.group(1)}latex" if m else None


def engine(main: str, texts: dict[str, str], paths: set[str]) -> tuple[str, str]:
    """``(engine, why)`` with why ``magic`` (a ``% !TeX program`` line) | ``latexmkrc`` | ``package`` |
    ``default`` (pdfLaTeX)."""
    if m := _MAGIC.search(texts[main]):
        return f"{m.group(1).lower()}latex", "magic"
    for folder in ("", posixpath.dirname(main)):
        for name in RC_NAMES:
            if found := _rc_engine(texts.get(posixpath.join(folder, name), "")):
                return found, "latexmkrc"
    packages: set[str] = set()
    for path in closure(main, texts, paths)[0]:
        text = without_comments(texts[path])
        if not _ANY_ENGINE.search(text):  # else it loads what the engine at hand can
            packages |= {n.strip().lower() for m in _PACKAGES.finditer(text) for n in m.group(1).split(",")}
    if packages & _LUA:
        return "lualatex", "package"
    if packages & (_XE | _UNICODE):
        return "xelatex", "package"
    return "pdflatex", "default"
