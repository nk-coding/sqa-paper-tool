"""GROBID client and TEI parser.

GROBID gives us header metadata, the section structure, sentences with coordinates,
figure/table/formula zones, the parsed bibliography and in-text citation callouts.
Consolidation (Crossref lookups) stays off: nothing about the PDF leaves the house here.
Coordinates in TEI are `page,x,y,w,h` (top-left origin, PDF points), several per element
separated by `;`.
"""

from __future__ import annotations

import dataclasses
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from lxml import etree

from .model import Citation, Header, Item, Link, Rect

TEI = "{http://www.tei-c.org/ns/1.0}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
NS = {"t": "http://www.tei-c.org/ns/1.0"}

TEI_COORDINATES = "s,head,ref,biblStruct,figure,formula,p"


class GrobidUnavailable(RuntimeError):
    """GROBID could not be asked (not reachable, gone mid-request, busy): usually transient, worth a retry."""


class GrobidFailed(RuntimeError):
    """GROBID answered, but not with TEI for this PDF (error status, timeout): asking again will not help."""


def process_fulltext(pdf_path: Path, base_url: str, timeout: float = 300.0) -> str:
    """POST the PDF to GROBID and return the TEI XML; ``GrobidUnavailable`` or ``GrobidFailed`` otherwise."""
    data = {
        "consolidateHeader": "0",
        "consolidateCitations": "0",
        "consolidateFunders": "0",
        "segmentSentences": "1",
        "includeRawCitations": "1",
        "teiCoordinates": TEI_COORDINATES.split(","),
    }
    return _post(pdf_path, base_url, "processFulltextDocument", data, timeout)


def process_header(pdf_path: Path, base_url: str, timeout: float = 60.0) -> str:
    """Only the header (title, authors, …) as TEI, in about a second; raises like ``process_fulltext``."""
    return _post(pdf_path, base_url, "processHeaderDocument", {"consolidateHeader": "0"}, timeout)


def _post(pdf_path: Path, base_url: str, service: str, data: dict, timeout: float) -> str:
    url = f"{base_url.rstrip('/')}/api/{service}"
    try:
        with pdf_path.open("rb") as fh:
            resp = httpx.post(url, data=data, files={"input": (pdf_path.name, fh, "application/pdf")},
                              headers={"Accept": "application/xml"}, timeout=timeout)
    except httpx.ConnectTimeout as exc:
        raise GrobidUnavailable(f"GROBID not reachable at {base_url}: {exc}") from exc
    except httpx.TimeoutException as exc:  # it is there, but this PDF takes too long
        raise GrobidFailed(f"GROBID timed out after {timeout:.0f} s") from exc
    except httpx.HTTPError as exc:  # refused, or the server went away mid-request (e.g. killed)
        raise GrobidUnavailable(f"GROBID not reachable at {base_url}: {exc}") from exc
    if resp.status_code == 503:  # its engine pool is full (grobid.yaml ``concurrency``)
        raise GrobidUnavailable("GROBID is busy (503)")
    if resp.status_code != 200:
        raise GrobidFailed(f"GROBID failed with {resp.status_code}: {resp.text[:300]}")
    return resp.text


def is_alive(base_url: str) -> bool:
    try:
        return httpx.get(base_url.rstrip("/") + "/api/isalive", timeout=5).status_code == 200
    except httpx.HTTPError:
        return False


def wait_until_alive(base_url: str, seconds: float, poll: float = 5.0) -> bool:
    """Whether GROBID answers ``/api/isalive`` within ``seconds`` (a restarted GROBID loads its models)."""
    deadline = time.monotonic() + seconds
    while True:
        if is_alive(base_url):
            return True
        left = deadline - time.monotonic()
        if left <= 0:
            return False
        time.sleep(min(poll, left))


# --------------------------------------------------------------------------- parsing


@dataclass
class TeiResult:
    header: Header
    items: list[Item]
    links: list[Link]
    # TEI xml:id → item key, for figures/tables/formulas/references
    id_map: dict[str, str] = field(default_factory=dict)
    citations: list[Citation] = field(default_factory=list)
    unresolved_markers: int = 0  # bibliographic <ref>s GROBID linked to no reference entry


def parse_coords(value: str | None) -> tuple[int | None, list[Rect]]:
    """`"3,72.0,100.5,200,9.8;3,72,111,150,9.8"` → (3, [[72,100.5,272,110.3], ...]).

    Only rects on the first page are kept; an element spanning a page break is anchored
    to where it starts.
    """
    if not value:
        return None, []
    page: int | None = None
    rects: list[Rect] = []
    for part in value.split(";"):
        bits = part.strip().split(",")
        if len(bits) != 5:
            continue
        try:
            p = int(float(bits[0]))
            x, y, w, h = (float(b) for b in bits[1:])
        except ValueError:
            continue
        if page is None:
            page = p
        if p == page:
            rects.append([x, y, x + w, y + h])
    return page, rects


def _text(el) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip() if el is not None else ""


def _first(el, path: str):
    found = el.find(path, NS) if el is not None else None
    return found


def _person_name(pers) -> str:
    fore = " ".join(_text(f) for f in pers.findall("t:forename", NS))
    sur = _text(pers.find("t:surname", NS))
    return " ".join(x for x in (fore, sur) if x)


def _authors(parent) -> list[dict]:
    out = []
    for author in parent.findall("t:author", NS) if parent is not None else []:
        pers = author.find("t:persName", NS)
        if pers is None:
            continue
        name = _person_name(pers)
        if not name:
            continue
        entry: dict = {"name": name}
        orcid = author.find("t:idno[@type='ORCID']", NS)
        if orcid is not None and _text(orcid):
            entry["orcid"] = _text(orcid)
        out.append(entry)
    return out


def _year(el) -> int | None:
    if el is None:
        return None
    for date in el.iter(f"{TEI}date"):
        when = date.get("when") or _text(date)
        m = re.search(r"(19|20)\d{2}", when or "")
        if m:
            return int(m.group(0))
    return None


def _idno(el, kind: str) -> str | None:
    if el is None:
        return None
    for idno in el.iter(f"{TEI}idno"):
        if (idno.get("type") or "").lower() == kind.lower() and _text(idno):
            return _text(idno)
    return None


def _clean_arxiv(value: str | None) -> str | None:
    if not value:
        return None
    m = re.search(r"(\d{4}\.\d{4,5}|[a-z\-]{1,20}+(?:\.[A-Z]{2})?/\d{7})(v\d+)?", value)  # bounded: linear
    return m.group(1) if m else None


def parse_header(root) -> Header:
    header_el = root.find("t:teiHeader", NS)
    bibl = header_el.find("t:fileDesc/t:sourceDesc/t:biblStruct", NS) if header_el is not None else None
    title = _text(header_el.find("t:fileDesc/t:titleStmt/t:title", NS)) if header_el is not None else ""
    analytic = bibl.find("t:analytic", NS) if bibl is not None else None
    monogr = bibl.find("t:monogr", NS) if bibl is not None else None
    abstract_el = header_el.find("t:profileDesc/t:abstract", NS) if header_el is not None else None
    venue = _text(monogr.find("t:title", NS)) if monogr is not None else ""
    doi = _idno(bibl, "DOI")
    return Header(
        title=title or None,
        authors=_authors(analytic),
        year=_year(monogr) or _year(header_el.find("t:fileDesc/t:publicationStmt", NS)
                                     if header_el is not None else None),
        venue=venue or None,
        abstract=_text(abstract_el) or None,
        doi=doi.lower() if doi else None,
        arxiv_id=_clean_arxiv(_idno(bibl, "arXiv")),
    )


def parse_reference(bibl) -> dict:
    analytic = bibl.find("t:analytic", NS)
    monogr = bibl.find("t:monogr", NS)
    a_title = _text(analytic.find("t:title", NS)) if analytic is not None else ""
    m_title = _text(monogr.find("t:title", NS)) if monogr is not None else ""
    authors = _authors(analytic) or _authors(monogr)
    doi = _idno(bibl, "DOI")
    raw = bibl.find("t:note[@type='raw_reference']", NS)
    return {
        "authors": [a["name"] for a in authors],
        "title": a_title or m_title or None,
        "venue": m_title if a_title else None,
        "year": _year(monogr),
        "doi": doi.lower() if doi else None,
        "arxiv": _clean_arxiv(_idno(bibl, "arXiv")),
        "raw": _text(raw) or None,
    }


class _Builder:
    """Walks the TEI body in document order and numbers items."""

    def __init__(self) -> None:
        self.items: list[Item] = []
        self.links: list[Link] = []
        self.id_map: dict[str, str] = {}
        self.pending_refs: list[tuple[str, str, str]] = []  # (src key, target xml id, ref type)
        self.pending_markers: list[tuple[Citation, list[str]]] = []  # (marker, its target xml ids)
        self.citations: list[Citation] = []
        self.unresolved_markers = 0
        self.used: set[str] = set()
        self.n_sent = 0
        self.n_par = 0
        self.n_sec = 0
        self.counters = {"fig": 0, "tab": 0, "eq": 0}

    def unique(self, key: str) -> str:
        if key not in self.used:
            self.used.add(key)
            return key
        i = 2
        while f"{key}-{i}" in self.used:
            i += 1
        self.used.add(f"{key}-{i}")
        return f"{key}-{i}"

    def add(self, item: Item) -> Item:
        item.key = self.unique(item.key)
        item.ordinal = len(self.items)
        self.items.append(item)
        return item

    def section(self, head, number: str | None, title: str, section_key: str | None) -> Item:
        self.n_sec += 1
        key = f"sec:{number}" if number else f"sec:{self.n_sec}"
        page, rects = parse_coords(head.get("coords")) if head is not None else (None, [])
        label = f"{number} {title}".strip() if number else title
        return self.add(Item(key=key, kind="section", text=title, label=label or None, page=page,
                             rects=rects, parent_key=section_key, section_key=None))

    def paragraph(self, p_el, section_key: str | None) -> None:
        self.n_par += 1
        sentences = p_el.findall("t:s", NS)
        page, rects = parse_coords(p_el.get("coords"))
        par = self.add(Item(key=f"p:{self.n_par}", kind="paragraph", text=_text(p_el), page=page,
                            rects=rects, parent_key=section_key, section_key=section_key))
        if not sentences:
            sentences = [p_el]  # no segmentation: treat paragraph as one sentence
        first_page = None
        all_rects: list[Rect] = []
        for s_el in sentences:
            sent = self.sentence(s_el, par.key, section_key)
            if sent.page is not None and first_page is None:
                first_page = sent.page
            if sent.page == first_page:
                all_rects.extend(sent.rects)
        if par.page is None and first_page is not None:
            par.page, par.rects = first_page, all_rects

    def sentence(self, s_el, parent_key: str, section_key: str | None) -> Item:
        self.n_sent += 1
        page, rects = parse_coords(s_el.get("coords"))
        item = self.add(Item(key=f"s:{self.n_sent}", kind="sentence", text=_text(s_el), page=page,
                             rects=rects, parent_key=parent_key, section_key=section_key))
        for ref in s_el.iter(f"{TEI}ref"):
            target = (ref.get("target") or "").lstrip("#")
            for tid in target.split():
                tid = tid.lstrip("#")
                if tid:
                    self.pending_refs.append((item.key, tid, ref.get("type") or ""))
        self._markers(s_el, item)
        return item

    def _markers(self, s_el, item: Item) -> None:
        """Keep each bibliographic ``<ref>`` of a sentence: its printed text, where it stands in the
        sentence's text and its boxes (resolved to references in ``resolve_refs``)."""
        cursor = 0
        for ref, before in _ref_prefixes(s_el):
            if ref.get("type") != "bibr":
                continue
            marker = _text(ref)
            guess = len(re.sub(r"\s+", " ", before).lstrip())
            at = item.text.find(marker, max(cursor, guess - 2)) if marker else -1
            if at < 0:
                at = item.text.find(marker, cursor) if marker else -1
            targets = [t.lstrip("#") for t in (ref.get("target") or "").split() if t.lstrip("#")]
            if at < 0 or not targets:
                self.unresolved_markers += 1
                continue
            cursor = at + len(marker)
            page, rects = parse_coords(ref.get("coords"))
            self.pending_markers.append(
                (Citation(item.key, "", marker, at, cursor, page, rects), targets))

    def formula(self, f_el, section_key: str | None) -> None:
        label = _text(f_el.find("t:label", NS))
        num = re.sub(r"[^\w.]", "", label)
        if not num:  # unnumbered display or inline formula: own key space, never collides
            self.counters["eq"] += 1
        key = f"eq:{num}" if num else f"eq:u{self.counters['eq']}"
        page, rects = parse_coords(f_el.get("coords"))
        text = _text(f_el)
        if label and text.endswith(label):
            text = text[: -len(label)].strip()
        item = self.add(Item(key=key, kind="equation", text=text,
                             label=f"Equation {label}" if num else "Unnumbered equation", page=page,
                             rects=rects, parent_key=section_key, section_key=section_key, data={}))
        if f_el.get(XML_ID):
            self.id_map[f_el.get(XML_ID)] = item.key

    def figure(self, fig_el, section_key: str | None) -> None:
        is_table = fig_el.get("type") == "table"
        prefix = "tab" if is_table else "fig"
        self.counters[prefix] += 1
        label = _text(fig_el.find("t:label", NS))
        head = _text(fig_el.find("t:head", NS))
        desc = _text(fig_el.find("t:figDesc", NS))
        num = re.sub(r"[^\w.]", "", label) or str(self.counters[prefix])
        page, rects = parse_coords(fig_el.get("coords"))
        noun = "Table" if is_table else "Figure"
        data: dict = {}
        if is_table:
            rows = []
            for row in fig_el.findall("t:table/t:row", NS):
                rows.append([_text(c) for c in row.findall("t:cell", NS)])
            if rows:
                data["rows"] = rows
        item = self.add(Item(key=f"{prefix}:{num}", kind="table" if is_table else "figure",
                             text=desc or head, label=f"{noun} {num}", page=page, rects=rects,
                             parent_key=section_key, section_key=section_key, data=data))
        if fig_el.get(XML_ID):
            self.id_map[fig_el.get(XML_ID)] = item.key
        if desc:
            cap_page, cap_rects = _desc_coords(fig_el.find("t:figDesc", NS))
            cap = self.add(Item(key=f"cap:{item.key}", kind="caption", text=desc, label=item.label,
                                page=cap_page or page, rects=cap_rects, parent_key=item.key,
                                section_key=section_key))
            self.links.append(Link(cap.key, item.key, "caption_of"))

    def references(self, root) -> None:
        bibls = root.findall(".//t:text/t:back//t:listBibl/t:biblStruct", NS)
        for i, bibl in enumerate(bibls, start=1):
            data = parse_reference(bibl)
            page, rects = parse_coords(bibl.get("coords"))
            text = data.get("raw") or "; ".join(
                str(x) for x in (", ".join(data["authors"]), data["title"], data["venue"], data["year"]) if x)
            item = self.add(Item(key=f"ref:{i}", kind="reference", text=text, label=f"[{i}]",
                                 page=page, rects=rects, data=data, section_key="sec:references"))
            if bibl.get(XML_ID):
                self.id_map[bibl.get(XML_ID)] = item.key

    def resolve_refs(self) -> None:
        seen = set()
        for src, tid, rtype in self.pending_refs:
            dst = self.id_map.get(tid)
            if not dst:
                continue
            kind = "cites" if rtype == "bibr" or dst.startswith("ref:") else "refers_to"
            if (src, dst, kind) not in seen:
                seen.add((src, dst, kind))
                self.links.append(Link(src, dst, kind))
        for marker, targets in self.pending_markers:
            refs = [d for d in (self.id_map.get(t) for t in targets) if d and d.startswith("ref:")]
            if not refs:
                self.unresolved_markers += 1
            for ref_key in dict.fromkeys(refs):  # a range "[3–5]" names each reference it covers
                self.citations.append(dataclasses.replace(marker, ref_key=ref_key))


def _ref_prefixes(s_el):
    """Each ``<ref>`` inside a sentence with the raw text before it (document order)."""
    parts: list[str] = []
    out: list[tuple] = []

    def walk(el) -> None:
        if el is not s_el and el.tag == f"{TEI}ref":
            out.append((el, "".join(parts)))
        if el.text:
            parts.append(el.text)
        for child in el:
            if isinstance(child.tag, str):
                walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(s_el)
    return out


def _desc_coords(desc_el) -> tuple[int | None, list[Rect]]:
    """Page and boxes of a caption: its own coords, else those of its sentences on the first page."""
    if desc_el is None:
        return None, []
    page, rects = parse_coords(desc_el.get("coords"))
    if rects:
        return page, rects
    for s_el in desc_el.iter(f"{TEI}s"):
        s_page, s_rects = parse_coords(s_el.get("coords"))
        if s_page is None:
            continue
        if page is None:
            page = s_page
        if s_page == page:
            rects.extend(s_rects)
    return page, rects


def _locate_from_first(b: _Builder, section: Item, kinds: tuple[str, ...]) -> None:
    """Give a synthetic section (abstract, references) the page and box of its first located child."""
    for item in b.items:
        if item.kind in kinds and item.page is not None and (
            item.section_key == section.key or item.parent_key == section.key or kinds == ("reference",)
        ):
            section.page, section.rects = item.page, list(item.rects[:1])
            return


def _walk_div(b: _Builder, div, parent_section: str | None) -> None:
    head = div.find("t:head", NS)
    section_key = parent_section
    if head is not None and _text(head):
        sec = b.section(head, head.get("n"), _text(head), parent_section)
        section_key = sec.key
    for child in div:
        tag = etree.QName(child).localname if isinstance(child.tag, str) else ""
        if tag == "p":
            b.paragraph(child, section_key)
        elif tag == "formula":
            b.formula(child, section_key)
        elif tag == "figure":
            b.figure(child, section_key)
        elif tag == "div":
            _walk_div(b, child, section_key)


def _root(xml: str | bytes):
    raw = xml.encode() if isinstance(xml, str) else xml
    return etree.fromstring(raw, parser=etree.XMLParser(huge_tree=True, recover=True))


def parse_header_tei(xml: str | bytes) -> Header:
    """The header of ``process_header``'s TEI."""
    return parse_header(_root(xml))


def parse_tei(xml: str | bytes) -> TeiResult:
    root = _root(xml)
    header = parse_header(root)
    b = _Builder()
    abstract = root.find("t:teiHeader/t:profileDesc/t:abstract", NS)
    if abstract is not None and _text(abstract):
        abstract_sec = b.add(Item(key="sec:abstract", kind="section", text="Abstract", label="Abstract"))
        for p_el in abstract.iter(f"{TEI}p"):
            b.paragraph(p_el, "sec:abstract")
        _locate_from_first(b, abstract_sec, ("paragraph", "sentence"))
    body = root.find("t:text/t:body", NS)
    if body is not None:
        for child in body:
            tag = etree.QName(child).localname if isinstance(child.tag, str) else ""
            if tag == "div":
                _walk_div(b, child, None)
            elif tag == "figure":
                b.figure(child, None)
            elif tag == "formula":
                b.formula(child, None)
            elif tag == "p":
                b.paragraph(child, None)
    # Figures/tables GROBID moves to the end of <body> or into <back> are still figures.
    back = root.find("t:text/t:back", NS)
    if back is not None:
        for div in back.findall("t:div", NS):
            if div.get("type") in ("acknowledgement", "annex", "availability", "funding"):
                _walk_div(b, div, None)
        for fig in back.findall(".//t:figure", NS):
            b.figure(fig, None)
    refs_sec = None
    if root.find(".//t:text/t:back//t:listBibl/t:biblStruct", NS) is not None:
        refs_sec = b.add(Item(key="sec:references", kind="section", text="References", label="References"))
    b.references(root)
    if refs_sec is not None:
        _locate_from_first(b, refs_sec, ("reference",))
    b.resolve_refs()
    for item in b.items:
        if item.section_key is None and item.kind not in ("section",):
            item.section_key = item.parent_key if (item.parent_key or "").startswith("sec:") else None
    return TeiResult(header=header, items=b.items, links=b.links, id_map=b.id_map, citations=b.citations,
                     unresolved_markers=b.unresolved_markers)
