# Ported from LaTeX Workshop (https://github.com/James-Yu/LaTeX-Workshop),
# src/parse/parser/latexlog.ts, bibtexlog.ts and biberlog.ts.
#
# The MIT License (MIT)
#
# Copyright (c) 2016 James Yu
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""LaTeX / BibTeX / Biber log → diagnostics ``{severity, file, line, message, raw?, source}``.

Changes against the original: no VS Code configuration (bad boxes always on, no exclude lists),
file paths mapped to project-relative paths (``None`` outside the project; a message raised
inside a TeX Live file is attributed to the innermost project file on the stack without a line),
undefined references accept both quote styles of current LaTeX, biber's ``.blg`` line prefix
(``[12] Biber.pm:123> ``) is stripped, and BibTeX/Biber key warnings carry no line (there is no
citation index to look keys up in).
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field

SANDBOX_ROOT = "/work/"
OUTDIR = "sqa-out/"

_LATEX_ERROR = re.compile(r"^(?!.*ignored error)(?:(.*):(\d+):|!)(?:\s?(.+) [Ee]rror:)? (.+?)$")
_OVERFULL = re.compile(r"^(Overfull \\[vh]box \([^)]*\)) in paragraph at lines (\d+)--(\d+)$")
_OVERFULL_ALT = re.compile(r"^(Overfull \\[vh]box \([^)]*\)) detected at line (\d+)$")
_OUTPUT_ACTIVE = r" has occurred while \\output is active(?: \[(\d+)\])?"
_OVERFULL_OUTPUT = re.compile(r"^(Overfull \\[vh]box \([^)]*\))" + _OUTPUT_ACTIVE)
_UNDERFULL = re.compile(r"^(Underfull \\[vh]box \([^)]*\)) in paragraph at lines (\d+)--(\d+)$")
_UNDERFULL_ALT = re.compile(r"^(Underfull \\[vh]box \([^)]*\)) detected at line (\d+)$")
_UNDERFULL_OUTPUT = re.compile(r"^(Underfull \\[vh]box \([^)]*\))" + _OUTPUT_ACTIVE)
_BOX_LINE = (_OVERFULL, _OVERFULL_ALT, _UNDERFULL, _UNDERFULL_ALT)
_BOX_OUTPUT = (_OVERFULL_OUTPUT, _UNDERFULL_OUTPUT)
_MSG_PREFIX = r"^((?:(?:Class|Package|Module) \S*)|LaTeX(?: \S*)?|LaTeX3)"
_LATEX_INFO = re.compile(_MSG_PREFIX + r" (Info):\s+(.*?)(?: on(?: input)? line (\d+))?(\.|\?|)$")
_LATEX_WARN = re.compile(_MSG_PREFIX + r" (Warning):\s+(.*?)(?: on(?: input)? line (\d+))?(\.|\?|)$")
_PACKAGE_EXTRA = re.compile(r"^\((.*)\)\s+(.*?)(?: +on input line (\d+))?(\.)?$")
_MISSING_CHAR = re.compile(r"^\s*(Missing character:.*?!)")
_NO_PAGES = re.compile(r"^No pages of output\.$")
_BIB_EMPTY = re.compile(r"^Empty `thebibliography' environment")
_BIBER_WARN = re.compile(r"^Biber warning:.*WARN - I didn't find a database entry for '([^']+)'")
_UNDEFINED = re.compile(r"^LaTeX Warning: (Reference|Citation) [`'](.*?)' on page (?:\d+) undefined "
                        r"on input line (\d+).$")
_MESSAGE_LINE = re.compile(r"^l\.\d+\s(\.\.\.)?(.*)$")
_PATH = re.compile(r'^"?((?:(?:[a-zA-Z]:|\.|/)?(?:/|\\\\?))[^"()[\]]*)')
_MIKTEX_PATH = re.compile(r'^"?([^"()[\]]*\.[a-z]{3,})')
# latexlog.ts reads exclude patterns from the user's settings; these are the defaults here.
EXCLUDE = (
    # graphicx on pdflatex without shell escape (we never enable it); harmless for PDF/PNG figures.
    re.compile(r"^Package epstopdf: Shell escape feature is not enabled"),
)
_SEVERITY = {"error": "error", "warning": "warning", "information": "info", "typesetting": "badbox"}


def project_path(raw: str | None, main_path: str = "main.tex") -> str | None:
    """Log path → project-relative path; ``None`` for TeX Live files and build output."""
    if not raw:
        return None
    path = raw.strip().strip('"')
    if path.startswith(SANDBOX_ROOT):
        path = path[len(SANDBOX_ROOT):]
    elif path.startswith("/") or re.match(r"^[a-zA-Z]:[/\\]", path):
        return None
    path = posixpath.normpath(path)
    if path.startswith("../") or path == "..":
        return None
    if path.startswith(OUTDIR):
        stem = posixpath.splitext(posixpath.basename(path))[0]
        return main_path if stem == "output" else None
    return path


def _in_outdir(raw: str) -> bool:
    path = raw.strip().strip('"')
    path = path[len(SANDBOX_ROOT):] if path.startswith(SANDBOX_ROOT) else path
    return posixpath.normpath(path).startswith(OUTDIR)


@dataclass
class _Entry:
    type: str
    file: str | None
    line: int | None
    text: str
    raw: str | None = None


@dataclass
class _State:
    main_path: str
    entries: list[_Entry] = field(default_factory=list)
    search_empty_line: bool = False
    inside_box_warn: bool = False
    inside_error: bool = False
    current: _Entry | None = None
    nested: int = 0
    file_stack: list[str] = field(default_factory=list)

    def start(self, entry: _Entry) -> None:
        """Push the pending result and make ``entry`` the current one."""
        if self.current is not None:
            self.entries.append(self.current)
        self.current = entry

    def location(self) -> tuple[str | None, bool]:
        """(innermost project file on the stack, whether it is the top of the stack)."""
        for depth, raw in enumerate(reversed(self.file_stack)):
            if _in_outdir(raw):  # .aux/.bbl/.toc lines say nothing about the sources
                continue
            path = project_path(raw, self.main_path)
            if path is not None:
                return path, depth == 0
        return self.main_path, not self.file_stack

    def entry(self, type_: str, line: int | None, text: str) -> _Entry:
        path, on_top = self.location()
        return _Entry(type_, path, line if on_top else None, text)


def _starts_new(line: str) -> bool:
    """A line that opens a new message or a file (the original swallows these until an empty
    line; with unwrapped logs that loses the file stack)."""
    if line[:1] in "()" or line.startswith((" (/", " (./", "\\")):
        return True
    return any(r.match(line) for r in (_LATEX_WARN, _LATEX_INFO, _UNDEFINED, _NO_PAGES, *_BOX_LINE,
                                       *_BOX_OUTPUT)) or bool(re.match(r"^(?:\S+:\d+:|!) ", line))


def _continuation(line: str, st: _State) -> bool:
    """Lines after a message until an empty line (latexlog.ts: searchEmptyLine). Returns False
    when ``line`` was not consumed and has to be parsed on its own."""
    cur = st.current
    assert cur is not None
    if line.strip() == "" or (st.inside_error and line[:1].isspace()):
        cur.text += "\n"
        st.search_empty_line = st.inside_error = False
        return True
    extra = _PACKAGE_EXTRA.match(line)
    if extra:
        cur.text += f"\n({extra.group(1)})\t{extra.group(2)}" + ("." if extra.group(4) else "")
        if extra.group(3):
            cur.line = int(extra.group(3))
    elif st.inside_error:
        if _MESSAGE_LINE.match(line):
            cur.raw = line
            st.search_empty_line = st.inside_error = False
        else:
            cur.text += "\n" + line
    elif _starts_new(line):
        st.search_empty_line = False
        return False
    else:
        cur.text += "\n" + line
    return True


def _undefined_reference(line: str, st: _State) -> bool:
    if line == "LaTeX Warning: There were undefined references.":
        return True
    m = _UNDEFINED.match(line)
    if not m:
        return False
    st.start(st.entry("warning", int(m.group(3)), f"Cannot find {m.group(1).lower()} `{m.group(2)}`."))
    st.current.raw = line
    st.search_empty_line = False
    return True


def _bad_box(line: str, st: _State) -> bool:
    for regex in _BOX_LINE:
        m = regex.match(line)
        if m:
            st.start(st.entry("typesetting", int(m.group(2)), m.group(1)))
            st.inside_box_warn = True
            st.search_empty_line = False
            return True
    for regex in _BOX_OUTPUT:
        m = regex.match(line)
        if m:
            text = f"{m.group(1)} in page {m.group(2)}" if m.group(2) else m.group(1)
            path, _ = st.location()
            st.start(_Entry("typesetting", path, None, text))
            _parse_line(line[m.end():], st)
            return True
    return False


def _simple_messages(line: str, st: _State) -> bool:
    """No pages / missing character / Info / Warning / biber warning (in that order)."""
    if m := _NO_PAGES.match(line):
        st.start(st.entry("error", None, m.group(0)))
        st.search_empty_line = st.inside_error = True
        return True
    if m := _MISSING_CHAR.match(line):
        st.start(st.entry("warning", None, m.group(1)))
        st.search_empty_line = False
        return True
    for regex, kind in ((_LATEX_INFO, "information"), (_LATEX_WARN, "warning")):
        if m := regex.match(line):
            text = f"{m.group(1)}: {m.group(3)}{m.group(5)}"
            st.start(st.entry(kind, int(m.group(4)) if m.group(4) else None, text))
            st.search_empty_line = True
            return True
    if m := _BIBER_WARN.match(line):
        st.start(_Entry("warning", None, None, f"No bib entry found for '{m.group(1)}'"))
        st.search_empty_line = False
        _parse_line(line[m.end():], st)
        return True
    return False


def _latex_error(line: str, st: _State) -> bool:
    m = _LATEX_ERROR.match(line)
    if not m:
        return False
    kind, message = m.group(3), m.group(4)
    text = f"{kind}: {message}" if kind and kind != "LaTeX" else message
    path = project_path(m.group(1), st.main_path) if m.group(1) else None
    if path is not None:
        st.start(_Entry("error", path, int(m.group(2)), text))
    else:  # "! …" or raised inside a TeX Live file: point at the innermost project file
        st.start(st.entry("error", None, text))
    st.search_empty_line = st.inside_error = True
    return True


def _file_stack(line: str, st: _State) -> None:
    """Track ``(file`` … ``)`` nesting (latexlog.ts: parseLaTeXFileStack, iterative)."""
    while True:
        m = re.search(r"[()]", line)
        if not m:
            return
        line = line[m.start() + 1:]
        if m.group(0) == "(":
            path, miktex = _PATH.match(line), _MIKTEX_PATH.match(line)
            if path:
                st.file_stack.append(path.group(1).strip())
            elif miktex:
                st.file_stack.append("./" + miktex.group(1).strip())
            else:
                st.nested += 1
        elif st.nested > 0:
            st.nested -= 1
        elif st.file_stack:
            st.file_stack.pop()


def _parse_line(line: str, st: _State) -> None:
    if st.inside_box_warn:  # the line after a box warning is the offending material
        st.inside_box_warn = False
        return
    if st.search_empty_line and st.current is not None and _continuation(line, st):
        return
    if (_undefined_reference(line, st) or _bad_box(line, st) or _simple_messages(line, st)
            or _latex_error(line, st)):
        return
    _file_stack(line, st)


def parse_latex(log: str, main_path: str = "main.tex", include_info: bool = False) -> list[dict]:
    """LaTeX log → diagnostics. ``Info`` messages are log chatter and skipped unless asked for."""
    st = _State(main_path=main_path)
    for line in log.replace("\r\n", "\n").split("\n"):
        _parse_line(line, st)
    if st.current is not None:
        st.entries.append(st.current)
    out = []
    for e in st.entries:
        if e.type == "information" and not include_info:
            continue
        if any(rx.match(e.text) for rx in EXCLUDE):
            continue
        if e.type and not _BIB_EMPTY.match(e.text):
            out.append(_diagnostic(_SEVERITY.get(e.type, "info"), e.file, e.line, e.text.strip(), "latex",
                                   e.raw))
    return out


# --- BibTeX (bibtexlog.ts) ---------------------------------------------------------------------

_BT_MULTI_WARNING = re.compile(r"^Warning--(.+)\n--line (\d+) of file (.+)$", re.M)
_BT_SINGLE_WARNING = re.compile(r"^Warning--(.+) in ([^\s]+)\s*$", re.M)
_BT_MISSING_ENTRY = re.compile(r'^Warning--(I didn\'t find a database entry for "[^"]*")\s*$', re.M)
_BT_MULTI_ERROR = re.compile(r"^(.*)---line (\d+) of file (.*)\n([\s\S]+?)\n"
                             r"I'm skipping whatever remains of this entry$", re.M)
_BT_BAD_CROSSREF = re.compile(r'^(A bad cross reference---entry ".+?"\nrefers to entry.+?, '
                              r"which doesn't exist)$", re.M)
_BT_MACRO_ERROR = re.compile(r"^(.*)\n?---line (\d+) of file (.*)\n([\s\S]+?)\n"
                             r"I'm skipping whatever remains of this command$", re.M)
_BT_AUX_ERROR = re.compile(r"^(.*)---while reading file (.*)$", re.M)


def _aux_to_tex(aux: str, main_path: str) -> str:
    """``sqa-out/output.aux``/``output.aux`` → the main file; ``chap.aux`` → ``chap.tex``."""
    name = posixpath.basename(aux.strip())
    if posixpath.splitext(name)[0] == "output":
        return main_path
    return project_path(re.sub(r"^sqa-out/", "", aux.strip())[:-4] + ".tex", main_path) or main_path


def parse_bibtex(blg: str, main_path: str = "main.tex") -> list[dict]:
    out: list[dict] = []

    def push(severity: str, file: str | None, message: str, line: int | None) -> None:
        out.append(_diagnostic(severity, file, line, message.strip(), "bibtex"))

    for m in _BT_SINGLE_WARNING.finditer(blg):
        push("warning", None, f"{m.group(1)} in {m.group(2)}", None)
    for m in _BT_MISSING_ENTRY.finditer(blg):
        push("warning", None, m.group(1), None)
    for m in _BT_MULTI_WARNING.finditer(blg):
        push("warning", project_path(m.group(3), main_path), m.group(1), int(m.group(2)))
    for regex in (_BT_MULTI_ERROR, _BT_MACRO_ERROR):
        for m in regex.finditer(blg):
            push("error", project_path(m.group(3), main_path), m.group(1), int(m.group(2)))
    for m in _BT_BAD_CROSSREF.finditer(blg):
        push("error", main_path, m.group(1), None)
    for m in _BT_AUX_ERROR.finditer(blg):
        # a fresh document without \cite yet is not an error worth a red badge
        severity = "warning" if m.group(1).startswith("I found no \\citation commands") else "error"
        push(severity, _aux_to_tex(m.group(2), main_path), m.group(1), None)
    return out


# --- Biber (biberlog.ts) -----------------------------------------------------------------------

_BLG_PREFIX = re.compile(r"^\[\d+\] [^>]*> ")
_BIB_SOURCE = re.compile(r"^INFO - Found BibTeX data source '(.*)'$")
_BIBER_LINE_ERROR = re.compile(r"^ERROR - BibTeX subsystem(?:: (.*?))?.*, line (\d+), (.*)$")
_BIBER_MISSING = re.compile(r"^WARN - (I didn't find a database entry for '.*'.*)$")
_BIBER_ENTRY_WARN = re.compile(r"^WARN - (.* entry '(.*)' .*)$")
_BIBER_OTHER = re.compile(r"^(ERROR|WARN) - (.*)$")


def _biber_line(line: str, stack: list[str | None], main_path: str) -> dict | None:
    if m := _BIB_SOURCE.match(line):
        stack.append(project_path(m.group(1), main_path))
        return None
    current = stack[-1] if stack else None
    if m := _BIBER_LINE_ERROR.match(line):
        named = project_path(m.group(1), main_path) if m.group(1) else None
        file = named if named and named.endswith(".bib") else current
        return _diagnostic("error", file, int(m.group(2)), m.group(3), "biber")
    if m := _BIBER_MISSING.match(line):
        return _diagnostic("warning", None, None, m.group(1), "biber")
    if m := _BIBER_ENTRY_WARN.match(line):
        return _diagnostic("warning", current, None, m.group(1), "biber")
    if m := _BIBER_OTHER.match(line):
        if m.group(2).startswith("ERRORS:") or m.group(2).startswith("WARNINGS:"):
            return None
        return _diagnostic("error" if m.group(1) == "ERROR" else "warning", None, None, m.group(2), "biber")
    return None


def parse_biber(blg: str, main_path: str = "main.tex") -> list[dict]:
    stack: list[str | None] = []
    out = []
    for raw in blg.replace("\r\n", "\n").split("\n"):
        diag = _biber_line(_BLG_PREFIX.sub("", raw), stack, main_path)
        if diag is not None:
            out.append(diag)
    return out


# --- entry point -------------------------------------------------------------------------------


def _diagnostic(severity: str, file: str | None, line: int | None, message: str, source: str,
                raw: str | None = None) -> dict:
    out = {"severity": severity, "file": file, "line": line, "message": message, "source": source}
    if raw:
        out["raw"] = raw
    return out


def is_biber_log(blg: str) -> bool:
    return "This is Biber" in blg or bool(re.search(r"^\[\d+\] \S+> (INFO|WARN|ERROR) - ", blg, re.M))


def parse(log_text: str, blg_text: str | None, main_path: str = "main.tex") -> list[dict]:
    """All diagnostics of one build (LaTeX log first, then the bibliography log), de-duplicated."""
    diags = parse_latex(log_text or "", main_path)
    if blg_text:
        parser = parse_biber if is_biber_log(blg_text) else parse_bibtex
        diags += parser(blg_text, main_path)
    seen: set[tuple] = set()
    out = []
    for d in diags:
        key = (d["severity"], d["file"], d["line"], d["message"])
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def counts(diagnostics: list[dict]) -> dict[str, int]:
    return {
        "errors": sum(d["severity"] == "error" for d in diagnostics),
        "warnings": sum(d["severity"] == "warning" for d in diagnostics),
        "badboxes": sum(d["severity"] == "badbox" for d in diagnostics),
    }
