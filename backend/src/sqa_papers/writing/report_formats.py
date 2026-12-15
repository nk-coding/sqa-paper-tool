"""The validation report (:mod:`.validation_report`) as Markdown, LaTeX, HTML or a zip.

- ``md``: plain Markdown, every interpolated value escaped (:func:`md_text`, :func:`md_code`): a group
  description or note cannot open a heading, a list, an HTML comment or a fake sign-off block.
- ``tex``: a fragment to ``\\input`` (no preamble), everything escaped; it needs only ``longtable`` and
  ``url``.
- ``html``: one self-contained page, inline CSS, no scripts, every value escaped.
- ``zip``: the three files plus ``evidence/<n>-<address>.txt`` with each cited excerpt (and
  ``evidence/<n>-<address>.png`` with the crop of each cited image region).

Image evidence (open sources only: the report never holds confidential items) reads as the cited
rectangle and a note in every format; the HTML page embeds the crop as a ``data:`` PNG (at most
``CROP_SIDE`` px a side), the zip adds it as a file.
"""

from __future__ import annotations

import base64
import html
import io
import logging
import re
import zipfile

from ..access.common import AccessError
from .citing import latex_escape

log = logging.getLogger(__name__)

FORMATS = ("md", "tex", "html", "zip")
MEDIA = {"md": "text/markdown; charset=utf-8", "tex": "application/x-tex; charset=utf-8",
         "html": "text/html; charset=utf-8", "zip": "application/zip"}
REVIEW = {"verified": "verified", "rejected": "rejected", "unverified": "not verified yet",
          "changed": "changed since its review"}
VERDICT = {"supports": "supports", "partly": "partly supports", "does_not_support": "does not support",
           "cannot_judge": "cannot judge", "pending": "no current check"}
COUNTS = (("total", "Claims"), ("verified", "Verified"), ("rejected", "Rejected"), ("changed", "Changed"),
          ("unverified", "Unverified"), ("unsupported", "Unsupported"))
CHECKS = ("supports", "partly", "does_not_support", "cannot_judge", "pending")
CROP_SIDE = 1200
COVERAGE = ("A review covers the LaTeX source of the claim's sentence, comments included, and its evidence; "
            "macros defined elsewhere and included files are not covered.")


def crop_of(e: dict) -> bytes | None:
    """The PNG crop of an image entry (None for other kinds, or when the image cannot be read)."""
    image = e.get("image") or {}
    if not image.get("sha256"):
        return None
    from ..sources import pixels

    try:
        return pixels.crop_png(image["sha256"], tuple(image["box"]), CROP_SIDE)[0]
    except (OSError, ValueError, AccessError):
        log.warning("report: the crop of %s cannot be made", e.get("address"), exc_info=True)
        return None


# ── shared wording ─────────────────────────────────────────────────────────────────────────


def _day(at) -> str:
    return str(at or "")[:10]


RULE = {"relaxed": "relaxed (anyone with the role verifies and signs off)",
        "non_author_signoff": "non-author sign-off (a group is signed off by someone who neither "
                              "verified nor last edited any of its claims)",
        "strict": "strict (nobody verifies a claim they wrote or last edited; nobody signs off a group "
                  "in which they verified or last edited a claim)"}


def rule_text(report: dict) -> str:
    """The review rule line every format states (ADR 3 §5)."""
    rule = report.get("review_rule") or "relaxed"
    return (f"Review rule: {RULE.get(rule, rule)}. Self-verification and self-sign-off are marked "
            "whatever the rule.")


def signoff_text(s: dict) -> str:
    if s["status"] == "none":
        return "Not signed off."
    when = f"Signed off by {s['by'] or 'a former member'} on {_day(s['at'])}"
    if s.get("self"):
        when += " (self-sign-off: the signer wrote, last edited or verified a claim of the group)"
    return when + (" (current)." if s["status"] == "signed" else
                   "; changed since: a member claim changed after the sign-off.")


def review_text(r: dict) -> str:
    text = REVIEW.get(r["status"], r["status"])
    if r["by"]:
        text += f" by {r['by']}" + (f" on {_day(r['at'])}" if r["at"] else "")
    if r.get("self") and r["status"] in ("verified", "changed"):
        text += " (self-verified)"
    return text


def place(c: dict) -> str:
    return f"{c['path'] or '?'}:{c['line'] or '-'}" if c.get("anchor_state") != "orphaned" else \
        f"{c['path'] or '?'} (passage lost)"


def evidence_facts(e: dict) -> list[str]:
    """Kind, title, key, version, page, URL with fetch date: what identifies one evidence item."""
    facts = [e["kind"] or e["type"]]
    if e["name"]:
        facts.append(f"“{e['name']}”")
    if e["bibtex_key"]:
        facts.append(f"key {e['bibtex_key']}")
    if e["version"] is not None:
        facts.append(f"version {e['version']}")
    if e["page"]:
        facts.append(f"p. {e['page']}")
    if e.get("lines"):
        facts.append(e["lines"])
    if e["url"]:
        facts.append(f"{e['url']}" + (f" (fetched {_day(e['fetched_at'])})" if e["fetched_at"] else ""))
    if e["state"] != "current":
        facts.append(e["state"])
    return facts


def withheld_text(n: int) -> str:
    return f"{n} evidence item{'s' if n != 1 else ''} withheld (confidential)"


def check_counts(p: dict) -> str:
    return ", ".join(f"{VERDICT[k]} {p.get(k, 0)}" for k in CHECKS)


# ── Markdown ───────────────────────────────────────────────────────────────────────────────

_MD_INLINE = re.compile(r"([\\`*_{}\[\]<>|&~$])")  # emphasis, code, links, HTML, tables, entities
_MD_LINE_START = re.compile(r"^(\d+(?=[.)])|(?=[-+=#]))")  # a list, a setext underline, a heading


def md_text(text, block: bool = False) -> str:
    """``text`` as literal Markdown: every character with a meaning escaped (``#``, list and setext
    marks where they mean something: at the start of a line). Inline (default) it is one
    line (whitespace collapsed); ``block`` keeps its lines (each trimmed, so none becomes code) and
    its blank lines (paragraphs)."""
    lines = str(text or "").splitlines() if block else [" ".join(str(text or "").split())]
    out = []
    for line in lines:
        line = _MD_INLINE.sub(r"\\\1", " ".join(line.split()))
        out.append(_MD_LINE_START.sub(r"\1\\", line))
    return "\n".join(out).strip("\n")


def md_code(text) -> str:
    """``text`` as an inline code span (fenced by more backticks than it holds)."""
    text = " ".join(str(text or "").split())
    fence = "`" * (max((len(m) for m in re.findall(r"`+", text)), default=0) + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def _md_claim(n: int, c: dict) -> list[str]:
    note = f". Note: {md_text(c['review']['note'])}" if c["review"]["note"] else ""
    out = [f"### {n}. {md_text(place(c))}", "", "> " + md_text(c["sentence"]), "",
           f"- Review: {md_text(review_text(c['review']))}{note}"]
    rationale = f". {md_text(c['check']['rationale'])}" if c["check"]["rationale"] else ""
    out.append(f"- Checker: {VERDICT[c['check']['verdict']]}{rationale}")
    out.append("- Evidence:" if c["evidence"] or c["withheld"] else "- Evidence: none")
    for e in c["evidence"]:
        out.append(f"  - {md_code(e['address'])} ({md_text(', '.join(evidence_facts(e)))})")
        out += [f"    > {md_text(line)}" for line in e["excerpt"].splitlines()]
    if c["withheld"]:
        out.append(f"  - {withheld_text(c['withheld'])}")
    return [*out, ""]


def _md_group(g: dict) -> list[str]:
    """Heading, then the sign-off line (before the description, so no description can pose as it),
    then the description and the counts."""
    p = g["progress"]
    out = [f"## {md_text(g['name'])}", ""]
    if g["signoff"]:
        note = f" Note: {md_text(g['signoff']['note'])}" if g["signoff"]["note"] else ""
        out += [f"**Sign-off:** {md_text(signoff_text(g['signoff']))}{note}", ""]
    if g["description"]:
        out += [md_text(g["description"], block=True), ""]
    out += ["| " + " | ".join(label for _, label in COUNTS) + " |", "|" + "---|" * len(COUNTS),
            "| " + " | ".join(str(p[k]) for k, _ in COUNTS) + " |", "", f"Checker: {check_counts(p)}.", ""]
    for n, c in enumerate(g["claims"], 1):
        out += _md_claim(n, c)
    return out


def markdown(report: dict) -> str:
    out = [f"# Validation report: {md_text(report['project'])}", "",
           f"Generated {md_text(report['generated_at'])}. Confidential evidence is left out of this report. "
           f"{md_text(COVERAGE)}", "", md_text(rule_text(report)), ""]
    for g in report["groups"]:
        out += _md_group(g)
    if not report["groups"]:
        out.append("No validation groups yet.")
    return "\n".join(out).rstrip() + "\n"


# ── LaTeX ──────────────────────────────────────────────────────────────────────────────────


_TEX_GLYPHS = {"|": r"\textbar{}", "<": r"\textless{}", ">": r"\textgreater{}"}  # wrong glyphs in OT1


def _tex(text) -> str:
    out = latex_escape(str(text or "").replace("…", "...").replace("“", "``").replace("”", "''"))
    return "".join(_TEX_GLYPHS.get(c, c) for c in out)


def _tex_evidence(e: dict) -> str:
    line = f"\\item \\texttt{{{_tex(e['address'])}}} ({_tex(', '.join(evidence_facts(e)))})"
    if e["url"]:
        line = line.replace(_tex(e["url"]), f"\\url{{{_tex_url(e['url'])}}}")
    excerpt = " \\newline ".join(_tex(row) or "~" for row in e["excerpt"].splitlines())
    return line + (f"\\\\\n  \\emph{{{excerpt}}}" if e["excerpt"] else "")


def _tex_url(url: str) -> str:
    """A URL for ``\\url`` (read verbatim in an item): braces, backslashes and spaces percent-encoded."""
    return url.replace("\\", "%5C").replace("{", "%7B").replace("}", "%7D").replace(" ", "%20")


def _tex_claim(n: int, c: dict) -> list[str]:
    note = f" Note: {_tex(c['review']['note'])}" if c["review"]["note"] else ""
    rationale = f" {_tex(c['check']['rationale'])}" if c["check"]["rationale"] else ""
    out = [f"\\paragraph{{{n}. \\texttt{{{_tex(place(c))}}}}}",
           f"\\begin{{quote}}{_tex(c['sentence'])}\\end{{quote}}",
           "\\begin{itemize}", f"\\item Review: {_tex(review_text(c['review']))}.{note}",
           f"\\item Checker: {_tex(VERDICT[c['check']['verdict']])}.{rationale}"]
    if c["evidence"] or c["withheld"]:
        out += ["\\item Evidence:", "\\begin{itemize}", *(_tex_evidence(e) for e in c["evidence"])]
        out += [f"\\item {_tex(withheld_text(c['withheld']))}"] if c["withheld"] else []
        out.append("\\end{itemize}")
    else:
        out.append("\\item Evidence: none.")
    return [*out, "\\end{itemize}", ""]


def _tex_group(g: dict) -> list[str]:
    p = g["progress"]
    out = [f"\\subsection*{{{_tex(g['name'])}}}"]
    if g["signoff"]:
        note = f" Note: {_tex(g['signoff']['note'])}" if g["signoff"]["note"] else ""
        out += [f"\\textbf{{Sign-off:}} {_tex(signoff_text(g['signoff']))}{note}", ""]
    if g["description"]:
        out += [_tex(g["description"]), ""]
    out += ["\\begin{longtable}{" + "r" * len(COUNTS) + "}",
            " & ".join(label for _, label in COUNTS) + " \\\\ \\hline\\endhead",
            " & ".join(str(p[k]) for k, _ in COUNTS) + " \\\\", "\\end{longtable}",
            f"Checker: {_tex(check_counts(p))}.", ""]
    for n, c in enumerate(g["claims"], 1):
        out += _tex_claim(n, c)
    return out


def latex(report: dict) -> str:
    out = ["% Validation report, generated " + report["generated_at"] + ".",
           "% \\input this file; it needs \\usepackage{longtable,url} and nothing else.",
           f"\\section*{{Validation report: {_tex(report['project'])}}}",
           f"Confidential evidence is left out of this report. {_tex(COVERAGE)}", "",
           _tex(rule_text(report)), ""]
    for g in report["groups"]:
        out += _tex_group(g)
    return "\n".join(out).rstrip() + "\n"


# ── HTML ───────────────────────────────────────────────────────────────────────────────────

_CSS = ("body{font:14px/1.5 system-ui,sans-serif;max-width:52rem;margin:2rem auto;padding:0 1rem;"
        "color:#1f2328}"
        "h1{font-size:1.5rem}h2{font-size:1.2rem;margin-top:2.5rem;border-bottom:1px solid #d0d7de}"
        "h3{font-size:1rem;margin-bottom:.25rem}blockquote{margin:.25rem 0;padding-left:.75rem;"
        "border-left:3px solid #d0d7de;color:#424a53}.code{white-space:pre-wrap;font:12px monospace}"
        "code{font-size:12px}table{border-collapse:collapse}"
        "td,th{padding:.2rem .6rem;border:1px solid #d0d7de;text-align:right}.muted{color:#59636e}"
        ".pill{display:inline-block;padding:0 .5rem;border-radius:999px;background:#eef1f4;font-size:12px}"
        ".crop{display:block;max-width:100%;margin-top:.25rem;border:1px solid #d0d7de}")


def _h(text) -> str:
    return html.escape(str(text or ""))


def _html_crop(e: dict) -> str:
    png = crop_of(e)
    if png is None:
        return ""
    src = "data:image/png;base64," + base64.b64encode(png).decode()
    return f"<img class=crop alt=\"{_h(e['address'])}\" src=\"{src}\">"


def _html_evidence(e: dict) -> str:
    pre = " class=code" if "\n" in e["excerpt"] else ""
    excerpt = f"<blockquote{pre}>{_h(e['excerpt'])}{_html_crop(e)}</blockquote>" if e["excerpt"] else ""
    facts = _h(", ".join(evidence_facts(e)))
    return f"<li><code>{_h(e['address'])}</code> <span class=muted>({facts})</span>{excerpt}</li>"


def _html_claim(n: int, c: dict) -> str:
    note = f" Note: {_h(c['review']['note'])}" if c["review"]["note"] else ""
    rationale = f" {_h(c['check']['rationale'])}" if c["check"]["rationale"] else ""
    items = "".join(_html_evidence(e) for e in c["evidence"])
    items += f"<li class=muted>{_h(withheld_text(c['withheld']))}</li>" if c["withheld"] else ""
    return (f"<h3>{n}. <code>{_h(place(c))}</code></h3><blockquote>{_h(c['sentence'])}</blockquote><ul>"
            f"<li>Review: <span class=pill>{_h(review_text(c['review']))}</span>{note}</li>"
            f"<li>Checker: <span class=pill>{_h(VERDICT[c['check']['verdict']])}</span>{rationale}</li>"
            f"<li>Evidence:{'<ul>' + items + '</ul>' if items else ' none'}</li></ul>")


def _html_signoff(s: dict | None) -> str:
    if not s:
        return ""
    note = f" Note: {_h(s['note'])}" if s["note"] else ""
    return f"<p><strong>Sign-off:</strong> {_h(signoff_text(s))}{note}</p>"


def _html_group(g: dict) -> str:
    p = g["progress"]
    head = "".join(f"<th>{label}</th>" for _, label in COUNTS)
    row = "".join(f"<td>{p[k]}</td>" for k, _ in COUNTS)
    desc = f"<p>{_h(g['description'])}</p>" if g["description"] else ""
    claims = "".join(_html_claim(n, c) for n, c in enumerate(g["claims"], 1))
    return (f"<section><h2>{_h(g['name'])}</h2>{_html_signoff(g['signoff'])}{desc}"
            f"<table><tr>{head}</tr><tr>{row}</tr></table>"
            f"<p class=muted>Checker: {_h(check_counts(p))}.</p>{claims}</section>")


def html_page(report: dict) -> str:
    body = "".join(_html_group(g) for g in report["groups"]) or "<p>No validation groups yet.</p>"
    title = _h(f"Validation report: {report['project']}")
    return (f"<!DOCTYPE html><html lang=en><head><meta charset=utf-8><title>{title}</title>"
            f"<style>{_CSS}</style></head><body><h1>{title}</h1><p class=muted>Generated "
            f"{_h(report['generated_at'])}. Confidential evidence is left out of this report. "
            f"{_h(COVERAGE)}</p>"
            f"<p>{_h(rule_text(report))}</p>"
            f"{body}</body></html>\n")


# ── zip ────────────────────────────────────────────────────────────────────────────────────


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")[:80] or "item"


def evidence_files(report: dict) -> dict[str, str]:
    """``evidence/<n>-<address>.txt`` per cited item (the same item cited twice is written once)."""
    return {name: f"{e['address']}\n{', '.join(evidence_facts(e))}\n\n{e['excerpt']}\n"
            for name, e in _evidence_named(report)}


def evidence_images(report: dict) -> dict[str, bytes]:
    """``evidence/<n>-<address>.png`` per cited image region, numbered like :func:`evidence_files`."""
    return {name.removesuffix(".txt") + ".png": png for name, e in _evidence_named(report)
            if (png := crop_of(e)) is not None}


def _evidence_named(report: dict) -> list[tuple[str, dict]]:
    seen: list[tuple[str, dict]] = []
    addresses: set[str] = set()
    for g in report["groups"]:
        for c in g["claims"]:
            for e in c["evidence"]:
                if e["address"] in addresses or not e["excerpt"]:
                    continue
                addresses.add(e["address"])
                seen.append((f"evidence/{len(addresses):03d}-{_slug(e['address'])}.txt", e))
    return seen


def zip_bytes(report: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("validation-report.md", markdown(report))
        z.writestr("validation-report.tex", latex(report))
        z.writestr("validation-report.html", html_page(report))
        for name, text in evidence_files(report).items():
            z.writestr(name, text)
        for name, png in evidence_images(report).items():
            z.writestr(name, png)
    return buf.getvalue()


def render(report: dict, fmt: str) -> bytes:
    if fmt not in FORMATS:
        raise ValueError(f"format must be one of {', '.join(FORMATS)}")
    if fmt == "zip":
        return zip_bytes(report)
    return {"md": markdown, "tex": latex, "html": html_page}[fmt](report).encode("utf-8")


def filename(report: dict, fmt: str) -> str:
    one = report["scope"] == "group" and report["groups"]
    scope = report["groups"][0]["name"] if one else report["project"]
    return f"validation-report-{_slug(scope).lower()}.{fmt}"
