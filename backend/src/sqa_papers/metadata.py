"""Metadata resolution for registered papers (job ``resolve_metadata``).

Only identifiers leave the house: arXiv ids go to export.arxiv.org, DOIs to Crossref
(polite pool with ``mailto``) and, if a key is configured, OpenAlex. PDFs and extracted
text are never sent. Disabled entirely with ``METADATA_LOOKUPS=false``.
Provenance per field is kept in ``papers.metadata.sources`` (``user``, ``crossref``, ``arxiv``,
``openalex``, ``grobid``). A lookup fills empty fields and replaces values that came only from
PDF parsing (GROBID mis-reads affiliations as authors, picks the wrong year, …); values a
user typed (``sources.<field> == "user"``) or a better source already set are never overwritten.
Every project holding the paper gets a ``papers`` project event once the lookup is applied, so open
related-work lists show the resolved title without a reload.
"""

from __future__ import annotations

import html
import logging
import re
from typing import Any

import httpx
from lxml import etree
from psycopg.types.json import Jsonb

from . import db, identifiers, jobs, papers
from .config import settings
from .identifiers import Identifier
from .projects import events

log = logging.getLogger(__name__)

ARXIV_API = "https://export.arxiv.org/api/query"
CROSSREF_API = "https://api.crossref.org/works/"
OPENALEX_API = "https://api.openalex.org/works/"
_NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
_TIMEOUT = 20.0


# ── parsers (pure, unit-tested) ─────────────────────────────────────────────────────


def _clean(text: str | None) -> str:
    return " ".join(html.unescape(text or "").split())


def parse_arxiv_atom(xml: bytes) -> dict[str, Any] | None:
    """Metadata from an arXiv API Atom response (first entry), or None if there is none."""
    root = etree.fromstring(xml)
    entry = root.find("a:entry", _NS)
    if entry is None or entry.find("a:title", _NS) is None:
        return None
    published = _clean(entry.findtext("a:published", namespaces=_NS))
    return {
        "title": _clean(entry.findtext("a:title", namespaces=_NS)),
        "abstract": _clean(entry.findtext("a:summary", namespaces=_NS)),
        "authors": [{"name": _clean(a.findtext("a:name", namespaces=_NS))}
                    for a in entry.findall("a:author", _NS)],
        "year": int(published[:4]) if published[:4].isdigit() else None,
        "venue": _clean(entry.findtext("arxiv:journal_ref", namespaces=_NS)) or "arXiv",
        "doi": identifiers.normalize_doi(entry.findtext("arxiv:doi", namespaces=_NS) or "") or None,
    }


def _strip_jats(text: str | None) -> str:
    return _clean(re.sub(r"<[^>]+>", " ", text or ""))


def parse_crossref(message: dict[str, Any]) -> dict[str, Any]:
    """Metadata from a Crossref ``/works/{doi}`` ``message`` object."""
    authors = []
    for a in message.get("author") or []:
        name = " ".join(p for p in (a.get("given"), a.get("family")) if p) or a.get("name") or ""
        item = {"name": name}
        if a.get("ORCID"):
            item["orcid"] = a["ORCID"].rsplit("/", 1)[-1]
        authors.append(item)
    year = None
    for key in ("published-print", "published-online", "issued", "created"):
        parts = (message.get(key) or {}).get("date-parts") or []
        if parts and parts[0] and parts[0][0]:
            year = int(parts[0][0])
            break
    titles = message.get("title") or []
    subtitles = message.get("subtitle") or []
    venues = message.get("container-title") or []
    title = _strip_jats(titles[0]) if titles else ""
    if subtitles and title and _strip_jats(subtitles[0]).lower() not in title.lower():
        title = f"{title}: {_strip_jats(subtitles[0])}"
    return {
        "title": title,
        "abstract": _strip_jats(message.get("abstract")),
        "authors": authors,
        "year": year,
        "venue": _clean(venues[0]) if venues else "",
        "doi": identifiers.normalize_doi(message.get("DOI") or "") or None,
        "bib": _crossref_bib(message),
    }


def _crossref_bib(message: dict[str, Any]) -> dict[str, str]:
    """What only the paper's BibTeX entry needs (``bibtex._generated``)."""
    bib = {"type": message.get("type"), "volume": message.get("volume"), "number": message.get("issue"),
           "pages": message.get("page"), "publisher": message.get("publisher")}
    return {k: _clean(str(v)) for k, v in bib.items() if v}


# ── fetchers ────────────────────────────────────────────────────────────────────────


def _client() -> httpx.Client:
    agent = "sqa-paper-tool/0.1"
    if settings.metadata_mailto:
        agent += f" (mailto:{settings.metadata_mailto})"
    return httpx.Client(timeout=_TIMEOUT, headers={"User-Agent": agent}, follow_redirects=True)


def fetch_arxiv(client: httpx.Client, arxiv_id: str) -> dict[str, Any] | None:
    resp = client.get(ARXIV_API, params={"id_list": arxiv_id, "max_results": 1})
    resp.raise_for_status()
    return parse_arxiv_atom(resp.content)


def fetch_crossref(client: httpx.Client, doi: str) -> dict[str, Any] | None:
    params = {"mailto": settings.metadata_mailto} if settings.metadata_mailto else None
    resp = client.get(CROSSREF_API + doi, params=params)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return parse_crossref(resp.json().get("message") or {})


def fetch_openalex_id(client: httpx.Client, doi: str) -> str | None:
    """OpenAlex work id (``W…``) for a DOI; only with a configured API key."""
    if not settings.openalex_api_key:
        return None
    resp = client.get(OPENALEX_API + f"doi:{doi}", params={"api_key": settings.openalex_api_key})
    if resp.status_code != 200:
        return None
    return (resp.json().get("id") or "").rsplit("/", 1)[-1] or None


def lookup(ident: Identifier) -> dict[str, Any] | None:
    """Metadata for one identifier, merged from the available sources; None if nothing found."""
    with _client() as client:
        meta: dict[str, Any] | None = None
        if ident.kind == "arxiv":
            meta = fetch_arxiv(client, ident.value)
            if meta and meta.get("doi"):
                meta["source"] = "arxiv"
                return meta
        doi = ident.value if ident.kind == "doi" else None
        if doi:
            meta = fetch_crossref(client, doi)
            if meta:
                meta["source"] = "crossref"
                meta["openalex"] = fetch_openalex_id(client, doi)
        if meta and "source" not in meta:
            meta["source"] = ident.kind
        return meta


# ── apply ───────────────────────────────────────────────────────────────────────────


FIELDS = ("title", "authors", "year", "venue", "abstract")
# Higher wins. A field without recorded provenance but with a value counts as PDF-derived
# ("grobid") when the paper has been ingested, else as user input.
RANK = {"grobid": 1, "arxiv": 2, "openalex": 3, "crossref": 4, "user": 9}


def _provenance(stored: dict[str, Any], field: str) -> str:
    sources = stored.get("sources") or {}
    if field in sources:
        return sources[field]
    return "grobid" if "ingest" in stored else "user"


def fields_to_apply(row: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    """The fields of ``meta`` that should replace the paper row's values (pure, unit-tested)."""
    stored = dict(row.get("metadata") or {})
    source = meta.get("source", "lookup")
    rank = RANK.get(source, 2)
    out = {}
    for key in FIELDS:
        value = meta.get(key)
        if not value or value == row.get(key):
            continue
        if not row.get(key) or RANK.get(_provenance(stored, key), 9) < rank:
            out[key] = value
    return out


def apply(conn, paper_id: str, meta: dict[str, Any]) -> None:
    """Fill or upgrade fields, record provenance, add aliases; a found DOI promotes or merges the paper."""
    row = conn.execute("SELECT title, authors, year, venue, abstract, metadata FROM papers WHERE id = %s",
                       (paper_id,)).fetchone()
    if not row:
        return
    source = meta.get("source", "lookup")
    fields = fields_to_apply(row, meta)
    if fields:
        papers.update(conn, paper_id, fields)
    stored = dict(row["metadata"] or {})
    sources = dict(stored.get("sources") or {})
    for key in FIELDS:
        if key in fields:
            sources[key] = source
        elif row[key] and key not in sources:
            sources[key] = _provenance(stored, key)
    stored["sources"] = sources
    stored[source] = {k: v for k, v in meta.items() if k != "source"}
    conn.execute("UPDATE papers SET metadata = %s, updated_at = now() WHERE id = %s",
                 (Jsonb(stored), paper_id))
    if meta.get("openalex"):
        papers.add_aliases(conn, paper_id, [(f"openalex:{meta['openalex']}", "openalex")])
    if meta.get("doi"):
        _attach_doi(conn, paper_id, meta["doi"])


def _attach_doi(conn, paper_id: str, doi: str) -> None:
    """A DOI the lookup found: another row of the same project with it is the same work (merged);
    rows of other projects are never looked at (ADR 3 §2)."""
    ident = Identifier("doi", doi)
    if identifiers.is_placeholder_doi(ident.value):
        return
    project = conn.execute("SELECT project_id FROM papers WHERE id = %s", (paper_id,)).fetchone()
    owner = (papers.find_by_alias(conn, ident.ref, project["project_id"])
             if project and project["project_id"] else None)
    if owner and str(owner["id"]) != str(paper_id):
        log.info("paper %s is the same work as %s (%s): merging", paper_id, owner["id"], doi)
        papers.merge(conn, paper_id, str(owner["id"]))
        return
    papers.add_aliases(conn, paper_id, [(ident.ref, "doi")])
    papers.promote(conn, paper_id, ident)


def _identifier_of(conn, paper_id: str) -> Identifier | None:
    row = conn.execute("SELECT doi, arxiv_id FROM papers WHERE id = %s", (paper_id,)).fetchone()
    if not row:
        return None
    if row["doi"]:
        return Identifier("doi", row["doi"])
    if row["arxiv_id"]:
        return Identifier("arxiv", row["arxiv_id"])
    return None


@jobs.handler("resolve_metadata")
def resolve_metadata(payload: dict[str, Any]) -> dict[str, Any]:
    """Job: look up metadata for ``payload["paper_id"]`` (no-op when lookups are disabled)."""
    if not settings.metadata_lookups:
        return {"skipped": "METADATA_LOOKUPS=false"}
    paper_id = payload["paper_id"]
    with db.connection() as conn:
        ident = _identifier_of(conn, paper_id)
    if not ident:
        return {"skipped": "no public identifier"}
    meta = lookup(ident)
    if not meta:
        return {"found": False, "identifier": ident.ref}
    with db.connection() as conn:
        holders = [str(r["project_id"]) for r in conn.execute(
            "SELECT project_id FROM project_papers WHERE paper_id = %s", (paper_id,)).fetchall()]
        apply(conn, paper_id, meta)
        for project_id in holders:
            events.publish(conn, project_id, "papers", {"action": "metadata"})
    return {"found": True, "identifier": ident.ref, "source": meta.get("source")}
