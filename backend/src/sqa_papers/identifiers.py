"""Paper identifiers: parse, normalise and turn into canonical refs and aliases.

Canonical refs (``papers.ref``): ``doi:<lower-case doi>``, ``arxiv:<id without version>``,
``sqa:<ulid>``. Aliases (``paper_aliases.alias``) use the same prefixes plus ``s2:``,
``openalex:`` and ``title:<normalised title>``.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import unquote

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>]+)", re.IGNORECASE)
_DOI_URL_RE = re.compile(r"^(?:https?://)?(?:dx\.)?doi\.org/", re.IGNORECASE)
_DOI_TRAIL = ".,;:)]}>"

# New style 2401.01234(v2); old style hep-th/9901001(v1), math.GT/0309136.
ARXIV_NEW_RE = re.compile(r"(?<![\d.])(\d{4}\.\d{4,5})(v\d+)?(?![\d])")
ARXIV_OLD_RE = re.compile(r"\b([a-z\-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?\b")
_ARXIV_URL_RE = re.compile(r"^(?:https?://)?(?:www\.|export\.)?arxiv\.org/(?:abs|pdf|html)/", re.IGNORECASE)
_ARXIV_TEXT_RE = re.compile(r"arXiv\s*:\s*([\w.\-/]+)", re.IGNORECASE)

SQA_RE = re.compile(r"^sqa:[0-9A-HJKMNP-TV-Z]{26}$")

# Template DOIs that drafts carry before publication (ACM: ``10.1145/nnnnnnn.nnnnnnn``, the acmart
# sample ``10.1145/1122445.1122456``, ``10.1145/3XXXXXX.XXXXXXX``); never a paper's identifier.
_PLACEHOLDER_DOI_RE = re.compile(r"10\.\d{4,9}/(?=[\d.]*[nx])[nx\d]*[nx]{3}[nx\d.]*", re.IGNORECASE)
_SAMPLE_DOIS = {"10.1145/1122445.1122456", "10.1145/0000000.0000000"}


def is_placeholder_doi(doi: str) -> bool:
    """A template DOI (``10.1145/nnnnnnn.nnnnnnn`` and friends), ignored wherever it is found."""
    doi = (doi or "").strip().lower()
    return doi in _SAMPLE_DOIS or bool(_PLACEHOLDER_DOI_RE.fullmatch(doi))


@dataclass(frozen=True)
class Identifier:
    """A recognised identifier. ``kind`` is ``doi``, ``arxiv``, ``sqa``, ``s2`` or ``openalex``."""

    kind: str
    value: str

    @property
    def ref(self) -> str:
        return f"{self.kind}:{self.value}"


def normalize_doi(raw: str) -> str | None:
    """Return a lower-case bare DOI (``10.x/y``) or None."""
    s = unquote(raw.strip())
    s = _DOI_URL_RE.sub("", s)
    s = re.sub(r"^doi:\s*", "", s, flags=re.IGNORECASE)
    m = DOI_RE.search(s)
    if not m:
        return None
    doi = m.group(1).rstrip(_DOI_TRAIL)
    return doi.lower()


def normalize_arxiv(raw: str) -> str | None:
    """Return an arXiv id without version (``2401.01234`` / ``hep-th/9901001``) or None."""
    s = raw.strip()
    s = _ARXIV_URL_RE.sub("", s)
    s = re.sub(r"^arxiv\s*:\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\.pdf$", "", s, flags=re.IGNORECASE)
    m = ARXIV_NEW_RE.fullmatch(s) or ARXIV_OLD_RE.fullmatch(s)
    if not m:
        return None
    return m.group(1)


def parse(raw: str) -> Identifier | None:
    """Recognise one identifier typed by a user or agent (DOI, arXiv, URL, prefixed ref)."""
    s = (raw or "").strip()
    if not s:
        return None
    low = s.lower()
    if SQA_RE.match(s) or (low.startswith("sqa:") and SQA_RE.match("sqa:" + s[4:].upper())):
        return Identifier("sqa", s[4:].upper())
    for prefix in ("s2:", "openalex:"):
        if low.startswith(prefix) and len(s) > len(prefix):
            return Identifier(prefix[:-1], s[len(prefix):].strip())
    if low.startswith("arxiv") or "arxiv.org/" in low:
        aid = normalize_arxiv(s)
        return Identifier("arxiv", aid) if aid else None
    if low.startswith("doi:") or "doi.org/" in low or low.startswith("10."):
        doi = normalize_doi(s)
        if doi:
            # arXiv DOIs (10.48550/arXiv.2401.01234) map to the arXiv id.
            m = re.fullmatch(r"10\.48550/arxiv\.(.+)", doi)
            if m and normalize_arxiv(m.group(1)):
                return Identifier("arxiv", normalize_arxiv(m.group(1)))
            return Identifier("doi", doi)
        return None
    aid = normalize_arxiv(s)
    return Identifier("arxiv", aid) if aid else None


def normalize_title(title: str) -> str:
    """Lower-case ASCII words joined by single spaces: the key behind ``title:`` aliases."""
    s = unicodedata.normalize("NFKD", title or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[{}\\$]", "", s).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def title_alias(title: str) -> str | None:
    """``title:<normalised>`` alias, or None for titles too short to be distinctive."""
    norm = normalize_title(title)
    return f"title:{norm}" if len(norm) >= 12 and len(norm.split()) >= 2 else None


def find_in_text(text: str) -> list[Identifier]:
    """Identifiers mentioned in free text (first PDF page, metadata), DOI before arXiv, deduplicated."""
    found: list[Identifier] = []
    for m in DOI_RE.finditer(text or ""):
        ident = parse(m.group(1))
        if ident and ident.kind == "doi" and is_placeholder_doi(ident.value):
            continue
        if ident and ident not in found:
            found.append(ident)
    for m in _ARXIV_TEXT_RE.finditer(text or ""):
        aid = normalize_arxiv(m.group(1))
        if aid and Identifier("arxiv", aid) not in found:
            found.append(Identifier("arxiv", aid))
    return found


def find_in_pdf(path: str) -> list[Identifier]:
    """Identifiers from PDF metadata and the first two pages' text."""
    from . import pdf  # local import: only the upload path needs it

    with pdf.open_pdf(path) as doc:
        parts = list(doc.metadata().values())
        parts += [doc.page(n).text() for n in range(1, min(2, len(doc)) + 1)]
    return find_in_text("\n".join(parts))


def pdf_title_guess(path: str) -> str:
    """Title from PDF metadata if it looks like a real title (not a file name)."""
    from . import pdf

    with pdf.open_pdf(path) as doc:
        title = doc.metadata().get("title", "").strip()
    if len(title) < 8 or re.search(r"\.(docx?|tex|pdf|dvi)$", title, re.IGNORECASE):
        return ""
    return title


def page_count(path: str) -> int:
    from . import pdf

    with pdf.open_pdf(path) as doc:
        return len(doc)


def new_sqa_ref() -> str:
    """Fresh internal ref ``sqa:<ulid>``."""
    from ulid import ULID

    return f"sqa:{ULID()}"
