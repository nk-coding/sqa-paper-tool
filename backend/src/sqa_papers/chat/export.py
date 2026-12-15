"""Report export: Markdown (with a source list), BibTeX of the cited papers, LaTeX (``\\cite``) + .bib zip.

Pure functions over ``(markdown, sources, papers)``; ``papers`` maps paper id → metadata row with
an optional ``bibtex_key`` (the project's managed key).
"""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile

from . import citations

# Linear on any report (500 kB, written by members): searches stop at the last possible closer.
_SOURCE_LABEL = re.compile(r"\[(?:Quellen?|Sources?)\s+([^\]]+)\]")
_EMPH = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])")
_EMPH_CLOSE = re.compile(r"(?<!\s)\*(?![\w*])")
_LATEX_ESC = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def _ascii(text: str) -> str:
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()


def _authors(p: dict) -> list[str]:
    out = []
    for a in p.get("authors") or []:
        name = a.get("name") if isinstance(a, dict) else str(a)
        if name:
            out.append(name)
    return out


def _last_name(name: str) -> str:
    name = name.strip()
    if "," in name:
        return name.split(",", 1)[0].strip()
    return name.split()[-1] if name.split() else name


def make_key(p: dict, taken: set[str]) -> str:
    """``<lastname><year><firstword>`` (ASCII, lower-case), unique within ``taken``."""
    authors = _authors(p)
    last = re.sub(r"[^a-z]", "", _ascii(_last_name(authors[0])).lower()) if authors else "anon"
    words = [w for w in re.findall(r"[a-z]+", _ascii(p.get("title") or "").lower()) if len(w) > 3]
    base = f"{last or 'anon'}{p.get('year') or ''}{words[0] if words else ''}"
    key, i = base, 1
    while key in taken:
        key = f"{base}{chr(ord('a') + i - 1) if i <= 26 else i}"
        i += 1
    taken.add(key)
    return key


def cite_keys(papers: dict[str, dict]) -> dict[str, str]:
    """paper id → BibTeX key (project key if present, else generated)."""
    taken = {p["bibtex_key"] for p in papers.values() if p.get("bibtex_key")}
    return {pid: p.get("bibtex_key") or make_key(p, taken) for pid, p in sorted(papers.items())}


def _bib_value(text: str) -> str:
    return "{" + str(text).replace("{", "").replace("}", "") + "}"


def bibtex_entry(key: str, p: dict) -> str:
    fields = {
        "title": "{" + (p.get("title") or "") + "}",
        "author": " and ".join(_authors(p)),
        "year": p.get("year"),
        "doi": p.get("doi"),
    }
    kind = "article" if p.get("venue") else "misc"
    if p.get("venue"):
        fields["journal"] = p["venue"]
    if p.get("arxiv_id"):
        fields.update({"eprint": p["arxiv_id"], "archiveprefix": "arXiv"})
    body = ",\n".join(f"  {k} = {_bib_value(v)}" for k, v in fields.items() if v)
    return f"@{kind}{{{key},\n{body}\n}}\n"


def bibtex(papers: dict[str, dict]) -> str:
    keys = cite_keys(papers)
    return "\n".join(bibtex_entry(keys[pid], papers[pid]) for pid in sorted(papers, key=lambda i: keys[i]))


def _by_no(sources: list[dict]) -> dict[int, dict]:
    return {int(s["no"]): s for s in sources if s.get("no") is not None}


def markdown(md: str, sources: list[dict], base_url: str = "") -> str:
    """The report with ``[n]`` markers and a numbered source list (address, page, deep link)."""
    by_no = _by_no(sources)
    body = citations.rewrite(md, lambda n: n if n in by_no else None)
    end = body.rfind("]") + 1  # nothing after the last "]" can match: no opener scans to the end in vain
    body = _SOURCE_LABEL.sub(r"[\1]", body[:end]) + body[end:]
    lines = []
    for n in sorted(by_no):
        s = by_no[n]
        page = f", p. {s['page']}" if s.get("page") else ""
        link = (
            f" — {base_url}/p/{s['paper_id']}?item={s.get('key')}" if base_url and s.get("paper_id") else ""
        )
        lines.append(f"{n}. {s.get('title') or s.get('ref')} — `{s.get('address')}`{page}{link}")
    return body.rstrip() + ("\n\n## Sources\n\n" + "\n".join(lines) + "\n" if lines else "\n")


def latex_escape(text: str) -> str:
    return "".join(_LATEX_ESC.get(c, c) for c in text)


def _inline(text: str, cite) -> str:
    parts, pos = [], 0
    for m in citations.CITE_RE.finditer(text):
        parts.append(latex_escape(text[pos : m.start()]))
        parts.append(cite(citations.expand_body(m.group(2))))
        pos = m.end()
    out = "".join(parts) + latex_escape(text[pos:])
    out = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", out)
    closers = [m.end() for m in _EMPH_CLOSE.finditer(out)]  # nothing after the last one can match
    out = _EMPH.sub(r"\\emph{\1}", out[:closers[-1]]) + out[closers[-1]:] if closers else out
    out = re.sub(r"~~(.+?)~~", r"\\sout{\1}", out)  # struck by verification (needs ulem)
    return re.sub(r"`([^`]+)`", r"\\texttt{\1}", out)


_HEAD = {1: "section", 2: "subsection", 3: "subsubsection", 4: "paragraph"}


def to_latex(md: str, sources: list[dict], keys: dict[str, str]) -> str:
    """Markdown report → LaTeX body; ``[Source n]`` → ``\\cite{key}`` (one key per cited paper)."""
    by_no = _by_no(sources)

    def cite(nos: list[int]) -> str:
        ks: list[str] = []
        for n in nos:
            k = keys.get(str((by_no.get(n) or {}).get("paper_id")))
            if k and k not in ks:
                ks.append(k)
        return f"~\\cite{{{','.join(ks)}}}" if ks else ""

    out, in_list = [], None
    for raw in md.splitlines():
        line = raw.rstrip()
        m_head = re.match(r"^(#{1,4})\s+(.*)$", line)
        m_item = re.match(r"^\s*([-*]|\d+\.)\s+(.*)$", line)
        kind = ("enumerate" if m_item.group(1)[0].isdigit() else "itemize") if m_item else None
        if in_list and kind != in_list:
            out.append(f"\\end{{{in_list}}}")
            in_list = None
        if m_head:
            out.append(f"\\{_HEAD[len(m_head.group(1))]}{{{_inline(m_head.group(2), cite)}}}")
        elif m_item:
            if not in_list:
                out.append(f"\\begin{{{kind}}}")
                in_list = kind
            out.append(f"  \\item {_inline(m_item.group(2), cite)}")
        else:
            out.append(_inline(line, cite))
    if in_list:
        out.append(f"\\end{{{in_list}}}")
    return re.sub(r"(?<! ) +~\\cite", r"~\\cite", "\n".join(out)).strip() + "\n"  # (?<! ): linear


MAIN_TEX = r"""\documentclass{article}
\usepackage[utf8]{inputenc}
\usepackage[normalem]{ulem}
\begin{document}
\input{report}
\bibliographystyle{plain}
\bibliography{references}
\end{document}
"""


def latex_zip(md: str, sources: list[dict], papers: dict[str, dict]) -> bytes:
    """``report.tex`` (body), ``references.bib`` and a minimal ``main.tex`` as a zip."""
    cited_ids = {str(s.get("paper_id")) for s in sources if s.get("paper_id")}
    papers = {pid: p for pid, p in papers.items() if pid in cited_ids}
    keys = cite_keys(papers)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("report.tex", to_latex(md, sources, keys))
        z.writestr(
            "references.bib", "\n".join(bibtex_entry(keys[pid], papers[pid]) for pid in sorted(papers))
        )
        z.writestr("main.tex", MAIN_TEX)
    return buf.getvalue()
