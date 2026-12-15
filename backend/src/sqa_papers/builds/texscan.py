"""Where an invisible position marker may go in LaTeX body text without changing the layout.

``scan(text, start, end, user)`` walks ``text[start:end]`` the way TeX reads it (comments, control
words and symbols, groups, macro arguments, environments, math) and returns ``Points``:

- ``starts``: offsets of a character that begins a word of running text (a letter, digit, `` ` ``
  or ``(``) where a space, a paragraph break or the start of a line-like command (``\\item``,
  ``\\\\``, ``\\begin{…}``) separates it from the last printed thing, and where no macro can take a
  token placed there as its argument (the token before is complete);
- ``ends``: offsets right after a word (a printed character, inline math, a completed group or a
  control symbol) that a space, a comment, the end of a text group or the end of the text follows;
  never right after a control word (TeX swallows the space after it, so a marker there would
  turn that space into a real one), never before the closing brace of a text font command (its
  italic correction looks at the last character);
- ``visible``: 1 at every offset that prints something (text characters, commands such as
  ``\\cite`` and their arguments, math), so a requested point may move over markup only.

Running text means: groups and the text arguments of known text commands (``\\textit``,
``\\emph``, ``\\textcolor``'s second argument, ``\\href``'s text, ``\\footnote`` …) outside math,
verbatim-like and picture environments, comments, and the arguments of every other command
(``\\cite``, ``\\ref``, ``\\label``, ``\\url``, sectioning, captions, scaled boxes, macros whose
use is unknown). Arities of the document's own macros come from ``\\newcommand``/``\\def``/
``\\newenvironment``/``\\newtheorem`` (``user_macros``); an unknown macro swallows every group that
follows it and leaves the next word without a start point.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

VIS, FONT, BREAK, FRESH = 1, 2, 4, 8   # FRESH: its text argument starts a new paragraph

_FONT_CMDS = "textit textbf textsl textsc textsf texttt textrm textup textmd textnormal emph"
_SWITCHES = ("em it bf sc sf tt rm sl itshape bfseries mdseries upshape scshape slshape rmfamily sffamily "
             "ttfamily normalfont tiny scriptsize footnotesize small normalsize large Large LARGE huge Huge "
             "selectfont")
_SYMBOLS = ("ldots dots textellipsis LaTeX TeX LaTeXe today textendash textemdash textquoteleft "
            "textquoteright textquotedblleft textquotedblright textbackslash textbar textless textgreater "
            "ss ae AE oe OE aa AA o O l L i j copyright textregistered texttrademark dag ddag S P pounds "
            "textdegree xspace")
_BREAKS = ("par newline noindent indent centering raggedright raggedleft maketitle tableofcontents "
           "listoffigures listoftables appendix clearpage cleardoublepage newpage smallskip medskip bigskip "
           "hfill vfill")
_REFS = "ref eqref autoref Autoref pageref nameref cref Cref vref cpageref Cpageref labelcref"
_SECTIONS = "part chapter section subsection subsubsection paragraph subparagraph"

MACROS: dict[str, tuple[str, int]] = {
    **{n: ("T", FONT) for n in _FONT_CMDS.split()},
    **{n: ("", 0) for n in _SWITCHES.split()},
    **{n: ("", VIS) for n in _SYMBOLS.split()},
    **{n: ("", BREAK) for n in _BREAKS.split()},
    **{n: ("*S", VIS) for n in _REFS.split()},
    **{n: ("*oS", VIS | BREAK) for n in _SECTIONS.split()},
    "underline": ("T", 0), "uline": ("T", 0), "mbox": ("T", 0), "fbox": ("T", 0), "text": ("T", 0),
    "textsuperscript": ("T", 0), "textsubscript": ("T", 0), "makebox": ("ooT", 0), "framebox": ("ooT", 0),
    "textcolor": ("oST", 0), "color": ("oS", 0), "colorbox": ("oST", 0), "fcolorbox": ("oSST", 0),
    "href": ("RT", 0), "hyperref": ("oT", 0), "url": ("R", VIS), "nolinkurl": ("R", VIS), "path": ("R", VIS),
    "footnote": ("oT", VIS | FRESH), "footnotetext": ("oT", FRESH), "footnotemark": ("o", VIS),
    "thanks": ("S", VIS),
    "label": ("S", 0), "index": ("S", 0), "hspace": ("*S", 0), "vspace": ("*S", 0), "phantom": ("S", VIS),
    "caption": ("oS", VIS), "captionof": ("*SoS", VIS), "title": ("oS", VIS), "author": ("oS", VIS),
    "date": ("S", VIS), "includegraphics": ("*ooS", VIS), "input": ("S", VIS | BREAK),
    "include": ("S", VIS | BREAK), "subfile": ("S", VIS | BREAK), "bibliography": ("S", VIS | BREAK),
    "bibliographystyle": ("S", 0), "addbibresource": ("oS", 0), "printbibliography": ("o", VIS | BREAK),
    "item": ("o", VIS | BREAK), "linebreak": ("o", BREAK), "pagebreak": ("o", BREAK),
    "ensuremath": ("S", VIS), "resizebox": ("*SSS", VIS), "scalebox": ("SoS", VIS),
    "rotatebox": ("oSS", VIS), "raisebox": ("SooS", VIS), "enquote": ("S", VIS),
}
CONTROL_SYMBOLS = {"\\": ("*o", BREAK)}

RAW_ENVS = set("verbatim verbatim* Verbatim Verbatim* BVerbatim LVerbatim lstlisting minted comment alltt "
               "filecontents filecontents* tcblisting".split())
SKIP_ENVS = set("equation equation* align align* alignat alignat* gather gather* multline multline* flalign "
                "flalign* eqnarray eqnarray* math displaymath dmath dmath* tikzpicture pgfpicture picture "
                "forest tikzcd thebibliography array".split())
ENVS = {
    "tabular": "oS", "tabular*": "SoS", "tabularx": "SoS", "tabulary": "SoS", "longtable": "oS",
    "minipage": "oooS", "figure": "o", "figure*": "o", "table": "o", "table*": "o", "wrapfigure": "oSoS",
    "itemize": "o", "enumerate": "o", "description": "o", "multicols": "So", "quote": "", "quotation": "",
    "center": "", "flushleft": "", "flushright": "", "abstract": "", "document": "", "verse": "",
    "subequations": "",
}
_CITE = re.compile(r"[A-Za-z]*[cC]ite[A-Za-z]*")
_START_CHARS = "`("
_ARITY = r"\*?\s*+\{?\s*+\\([A-Za-z]+)\s*\}?\s*(?:\[(\d)\])?\s*(\[)?"
_NEWCOMMAND = re.compile(r"\\(?:(?:re|provide)?newcommand|DeclareRobustCommand)" + _ARITY)
_DEF = re.compile(r"\\[gex]?def\s*\\([A-Za-z]+)((?:#\d)*)\s*\{")
_NEWENV = re.compile(r"\\(?:re)?newenvironment\*?\s*\{([A-Za-z*]+)\}\s*(?:\[(\d)\])?\s*(\[)?")
_NEWTHEOREM = re.compile(r"\\newtheorem\*?\s*\{([A-Za-z*]+)\}")


@dataclass
class UserMacros:
    """Arities of the document's own commands and environments (``user_macros``)."""

    macros: dict[str, str] = field(default_factory=dict)
    envs: dict[str, str] = field(default_factory=dict)


def _spec(count: str | None, optional: str | None) -> str:
    n = int(count or 0)
    return ("o" + "S" * (n - 1)) if optional and n else "S" * n


def user_macros(texts: list[str]) -> UserMacros:
    """Arities of ``\\newcommand``/``\\DeclareRobustCommand``/``\\def`` macros and
    ``\\newenvironment``/``\\newtheorem`` environments in ``texts`` (arguments become skipped)."""
    out = UserMacros()
    for text in texts:
        for m in _NEWCOMMAND.finditer(text):
            out.macros[m.group(1)] = _spec(m.group(2), m.group(3))
        for m in _DEF.finditer(text):
            out.macros.setdefault(m.group(1), "S" * m.group(2).count("#"))
        for m in _NEWENV.finditer(text):
            out.envs[m.group(1)] = _spec(m.group(2), m.group(3))
        for m in _NEWTHEOREM.finditer(text):
            out.envs.setdefault(m.group(1), "o")
    return out


@dataclass
class Points:
    starts: set[int]
    ends: set[int]
    visible: bytearray


@dataclass
class _Frame:
    text: bool        # running text (markers allowed) or a skipped argument
    owner: str = ""   # the command whose argument this group is ("" = a plain group)
    rest: str = ""    # argument specs still to read once the group closes
    flags: int = 0    # the owner's VIS/FONT/BREAK
    visible: bool = True


@dataclass
class _Pending:
    owner: str
    specs: str
    flags: int
    took_group: bool = False
    cw: bool = True   # a control word (the spaces after it are swallowed), not a control symbol


class _Scanner:
    def __init__(self, text: str, start: int, end: int, user: UserMacros):
        self.t, self.i, self.end, self.user = text, start, end, user
        self.frames = [_Frame(text=True)]
        self.pending: _Pending | None = None
        self.prev_ok, self.end_ok, self.spaced, self.after_cw = True, False, True, False
        self.points = Points(set(), set(), bytearray(len(text)))

    # ---- helpers ---------------------------------------------------------------------------
    @property
    def top(self) -> _Frame:
        return self.frames[-1]

    def _show(self, a: int, b: int, visible: bool = True) -> None:
        if visible:
            self.points.visible[a:b] = b"\x01" * (b - a)

    def _maybe_end(self, at: int) -> None:
        if self.top.text and self.end_ok:
            self.points.ends.add(at)

    def _token_done(self, *, ok: bool, end_ok: bool, printed: bool) -> None:
        self.prev_ok, self.end_ok, self.after_cw = ok, end_ok, False
        if printed and self.top.visible:
            self.spaced = False

    def _brace_end(self, j: int, escapes: bool = True) -> int:
        """Offset after the brace group starting at ``j``; ``escapes=False`` for raw (URL) groups."""
        depth, k = 0, j
        while k < self.end:
            c = self.t[k]
            if c == "\\" and escapes:
                k += 2
                continue
            depth += (c == "{") - (c == "}")
            k += 1
            if depth == 0:
                return k
        return self.end

    def _bracket_end(self, j: int) -> int:
        """Offset after the ``[…]`` group starting at ``j`` (brace groups inside are skipped whole)."""
        k = j + 1
        while k < self.end:
            c = self.t[k]
            if c == "\\":
                k += 2
            elif c == "{":
                k = self._brace_end(k)
            elif c == "]":
                return k + 1
            else:
                k += 1
        return self.end

    def _token_end(self, j: int) -> int:
        """Offset after the single token at ``j`` (a control sequence or one character)."""
        if self.t[j] != "\\" or j + 1 >= self.end:
            return j + 1
        k = j + 1
        if not self.t[k].isalpha():
            return k + 1
        while k < self.end and self.t[k].isalpha():
            k += 1
        return k

    def _skip_blank(self, j: int) -> int | None:
        """Offset of the next token after spaces and at most one line end (None at a paragraph break)."""
        newlines = 0
        while j < self.end and self.t[j] in " \t\n\r":
            newlines += self.t[j] == "\n"
            j += 1
        return None if newlines > 1 else j

    def _find(self, needle: str, j: int) -> int:
        """Offset after the next unescaped ``needle`` from ``j`` (end of text if there is none)."""
        while True:
            k = self.t.find(needle, j, self.end)
            if k < 0:
                return self.end
            backslashes = len(self.t[:k]) - len(self.t[:k].rstrip("\\"))
            if backslashes % 2 == 0:
                return k + len(needle)
            j = k + 1

    # ---- the walk --------------------------------------------------------------------------
    def run(self) -> Points:
        while self.i < self.end:
            if self.pending is not None:
                self._argument()
                continue
            c = self.t[self.i]
            if c == "%":
                self._comment()
            elif c in " \t\n\r":
                self._whitespace()
            elif c == "\\":
                self._control()
            elif c == "{":
                self._open(_Frame(text=self.top.text, visible=self.top.visible))
                self.i += 1
            elif c == "}":
                self._close()
            elif c == "$":
                self._math("$$" if self.t.startswith("$$", self.i) else "$")
            else:
                self._char(c)
        if self.pending is not None:
            self._finish_pending()
        self._maybe_end(self.end)
        return self.points

    def _comment(self) -> None:
        self._maybe_end(self.i)
        nl = self.t.find("\n", self.i, self.end)
        if nl < 0:
            self.i = self.end
            return
        j = nl + 1
        while j < self.end and self.t[j] in " \t":
            j += 1
        if j < self.end and self.t[j] == "\n":  # an empty line after the comment line: a paragraph break
            self.prev_ok, self.end_ok, self.spaced, self.after_cw = True, False, True, False
        self.i = j

    def _whitespace(self) -> None:
        self._maybe_end(self.i)
        j, newlines = self.i, 0
        while j < self.end and self.t[j] in " \t\n\r":
            newlines += self.t[j] == "\n"
            j += 1
        if newlines > 1:
            self.prev_ok, self.end_ok, self.spaced, self.after_cw = True, False, True, False
        elif not self.after_cw:
            self.spaced, self.end_ok = True, False
        self.i = j

    def _char(self, c: str) -> None:
        top = self.top
        if top.text and self.prev_ok and self.spaced and (c.isalnum() or c in _START_CHARS):
            self.points.starts.add(self.i)
        self._show(self.i, self.i + 1, top.visible)
        self.i += 1
        self._token_done(ok=True, end_ok=True, printed=True)

    def _math(self, closer: str) -> None:
        start = self.i
        self.i = self._find(closer, self.i + len(closer))
        self._show(start, self.i, self.top.visible)
        self._token_done(ok=True, end_ok=True, printed=True)

    def _open(self, frame: _Frame) -> None:
        self.frames.append(frame)
        self.prev_ok, self.end_ok, self.after_cw = True, False, False

    def _close(self) -> None:
        if len(self.frames) == 1:  # an unbalanced brace: treat like a printed character
            self.i += 1
            self._token_done(ok=False, end_ok=False, printed=True)
            return
        frame = self.top
        if frame.text and not frame.flags & FONT and self._space_follows(self.i):
            self._maybe_end(self.i)
        self.frames.pop()
        self.i += 1
        if frame.owner:
            self.pending = _Pending(frame.owner, frame.rest, frame.flags, took_group=True)
        else:
            self._token_done(ok=True, end_ok=True, printed=False)

    def _space_follows(self, j: int) -> bool:
        while j < self.end and self.t[j] == "}":
            j += 1
        return j >= self.end or self.t[j] in " \t\n\r%"

    # ---- control sequences -----------------------------------------------------------------
    def _control(self) -> None:
        at = self.i
        if at + 1 >= self.end:
            self.i = self.end
            return
        c = self.t[at + 1]
        if not c.isalpha():
            self.i = at + 2
            self._symbol(c, at)
            return
        j = at + 1
        while j < self.end and self.t[j].isalpha():
            j += 1
        self.i = j
        self._command(self.t[at + 1:j], at)

    def _symbol(self, c: str, at: int) -> None:
        if c in "([":
            self.i = self._find("\\)" if c == "(" else "\\]", self.i)
            self._show(at, self.i, self.top.visible)
            self._token_done(ok=True, end_ok=True, printed=True)
        elif c in CONTROL_SYMBOLS:
            spec, flags = CONTROL_SYMBOLS[c]
            self.pending = _Pending(c, spec, flags, cw=False)
        elif c in " \t\n\r":  # a control space prints a space
            self._token_done(ok=True, end_ok=False, printed=False)
            self.spaced = True
        else:
            if c in "'\"^~`=.uvHtcdbrk" and self.i < self.end:  # an accent takes the next token
                nxt = self.t[self.i]
                self.i = self._brace_end(self.i) if nxt == "{" else self._token_end(self.i)
            self._show(at, self.i, self.top.visible)
            self._token_done(ok=True, end_ok=True, printed=True)

    def _lookup(self, name: str) -> tuple[str, int]:
        if name in MACROS:
            return MACROS[name]
        if name in self.user.macros:
            return self.user.macros[name], VIS
        if _CITE.fullmatch(name):
            return ("U", VIS) if name.endswith("cites") else ("*ooS", VIS)
        return "U", VIS

    def _command(self, name: str, at: int) -> None:
        if name == "begin":
            self._begin(at)
            return
        if name == "end":
            self._end_env()
            return
        if name in ("verb", "lstinline", "mintinline", "mint"):
            self._inline_verbatim(name, at)
            return
        spec, flags = self._lookup(name)
        if flags & VIS:
            self._show(at, self.i, self.top.visible)
            self.spaced = False
        self.after_cw = True
        self.pending = _Pending(name, spec, flags)

    def _inline_verbatim(self, name: str, at: int) -> None:
        j = self.i
        if name == "verb" and j < self.end and self.t[j] == "*":
            j += 1
        if name == "lstinline" and j < self.end and self.t[j] == "[":
            j = self._bracket_end(j)
        if name == "mintinline" and j < self.end and self.t[j] == "{":
            j = self._brace_end(j)
        if j < self.end and self.t[j] == "{" and name != "verb":
            self.i = self._brace_end(j, escapes=False)
        elif j < self.end:
            close = self.t.find(self.t[j], j + 1, self.end)
            self.i = self.end if close < 0 else close + 1
        self._show(at, self.i, self.top.visible)
        self._token_done(ok=True, end_ok=True, printed=True)

    # ---- arguments -------------------------------------------------------------------------
    def _argument(self) -> None:
        p = self.pending
        assert p is not None
        if not p.specs:
            self._finish_pending()
            return
        j = self._skip_blank(self.i)
        if j is None or j >= self.end:  # a paragraph break or the end of the text ends the arguments
            self._finish_pending(unknown="U" in p.specs)
            return
        spec, c = p.specs[0], self.t[j]
        visible = self.top.visible and bool(p.flags & VIS)
        if spec in "*o":
            p.specs = p.specs[1:]
            if (spec, c) in (("*", "*"), ("o", "[")):
                self.i = j + 1 if c == "*" else self._bracket_end(j)
                self._show(j, self.i, visible)
                p.took_group = p.took_group or c == "["
        elif spec == "U":
            self._unknown_argument(p, j, c, visible)
        else:
            p.specs = p.specs[1:]
            self._mandatory(p, spec, j, c, visible)

    def _unknown_argument(self, p: _Pending, j: int, c: str, visible: bool) -> None:
        if c == "[":
            self.i = self._bracket_end(j)
            self._show(j, self.i, visible)
            p.took_group = True
        elif c == "{":
            self.i = j + 1
            self.pending = None
            self._open(_Frame(text=False, owner=p.owner, rest="U", flags=p.flags, visible=visible))
        else:
            self._finish_pending(unknown=True)

    def _mandatory(self, p: _Pending, spec: str, j: int, c: str, visible: bool) -> None:
        p.took_group = True
        if c != "{":  # a single token as the argument
            self.i = self._token_end(j)
            self._show(j, self.i, visible or spec == "T")
            return
        if spec == "R":
            self.i = self._brace_end(j, escapes=False)
            self._show(j, self.i, visible)
            return
        self.i = j + 1
        self.pending = None
        text = spec == "T" and self.top.text
        self._open(_Frame(text=text, owner=p.owner, rest=p.specs, flags=p.flags,
                          visible=self.top.visible and (spec == "T" or visible)))
        if text and p.flags & FRESH:
            self.spaced = True

    def _finish_pending(self, unknown: bool = False) -> None:
        p = self.pending
        assert p is not None
        self.pending = None
        if unknown:  # an unknown macro may take more arguments: nothing may follow it directly
            self.prev_ok, self.end_ok, self.after_cw = False, False, p.cw and not p.took_group
        elif p.flags & BREAK:
            self.prev_ok, self.end_ok, self.spaced, self.after_cw = True, False, True, False
        elif p.took_group:
            self.prev_ok, self.end_ok, self.after_cw = True, True, False
        else:
            self.prev_ok, self.end_ok, self.after_cw = True, False, p.cw

    # ---- environments ----------------------------------------------------------------------
    def _env_name(self) -> str | None:
        j = self._skip_blank(self.i)
        if j is None or j >= self.end or self.t[j] != "{":
            return None
        k = self._brace_end(j)
        self.i = k
        return self.t[j + 1:k - 1].strip()

    def _begin(self, at: int) -> None:
        name = self._env_name()
        if name is None:
            self.pending = _Pending("begin", "U", VIS)
            return
        if name in RAW_ENVS or name in SKIP_ENVS:
            stop = f"\\end{{{name}}}"
            k = self.t.find(stop, self.i, self.end)
            self.i = self.end if k < 0 else k + len(stop)
            self._show(at, self.i, self.top.visible)
            self.prev_ok, self.end_ok, self.spaced, self.after_cw = True, False, True, False
            return
        spec = ENVS.get(name)
        if spec is None:
            spec = self.user.envs.get(name, "U")
        self.pending = _Pending(f"begin:{name}", spec, BREAK, cw=False)

    def _end_env(self) -> None:
        self._env_name()
        self.prev_ok, self.end_ok, self.spaced, self.after_cw = True, False, True, False


_BEGIN_DOCUMENT = re.compile(r"^[^%\n]*?(\\begin\s*\{document\})", re.MULTILINE)
_END_DOCUMENT = re.compile(r"^[^%\n]*?(\\end\s*\{document\})", re.MULTILINE)


def body_range(text: str) -> tuple[int, int] | None:
    """``(start, end)`` of the document body of a root file (after ``\\begin{document}``), or None."""
    begin = _BEGIN_DOCUMENT.search(text)
    if begin is None:
        return None
    end = _END_DOCUMENT.search(text, begin.end(1))
    return begin.end(1), end.start(1) if end else len(text)


def scan(text: str, start: int = 0, end: int | None = None, user: UserMacros | None = None) -> Points:
    """The safe marker points of ``text[start:end]`` (see the module docstring)."""
    return _Scanner(text, start, len(text) if end is None else end, user or UserMacros()).run()
