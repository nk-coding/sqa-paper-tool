"""Search the text of a project's sources (ADR 2 §10): one function for the project chat and the agent
tool ``search_sources``.

A query is up to :data:`MAX_WORDS` words; a hit is a unit of a source's head version that contains all
of them (case-insensitive substrings). The units come from the kind's resolver
(:meth:`~sqa_papers.sources.resolve.Resolver.search_units`), each with the selector that cites it:

=======  =====================================================================  ==================
kind     unit                                                                   selector
=======  =====================================================================  ==================
code     a line                                                                 ``L<n>``
note     a line                                                                 ``L<n>``
data     CSV/TSV: a data row (cells joined by `` | ``); JSON: a scalar value     ``row:<n>``,
         (``<pointer>: <value>``); logs: a line                                 ``key:<ptr>``, ``L<n>``
web      a sentence of the extracted text                                       ``s:<n>``
html     the static text of the innermost citable element that matches          ``el:<id>``
image    what a vision model said about the image or a region (if anything;     ``''`` / ``rect:…``
         images have no text layer)
=======  =====================================================================  ==================

Callers decide who gets what: the chat (internal) reads every hit; the agent tool caps and charges
confidential ones (:mod:`sqa_papers.access.project_tools.sources`). Nothing here fetches or writes.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from ..writing.project import Who
from . import address, model, resolve, service
from .resolve import Unit

MAX_WORDS = 8
MAX_HITS = 20
SNIPPET = 240


def words_of(query: str) -> list[str]:
    """The query's words, lower-cased (at most :data:`MAX_WORDS`)."""
    return [w.lower() for w in re.findall(r"\S+", str(query or ""))][:MAX_WORDS]


def snippet(text: str, words: list[str], width: int = SNIPPET) -> str:
    """``text`` on one line, cut to ``width`` characters around the first word found."""
    flat = " ".join(str(text or "").split())
    if len(flat) <= width:
        return flat
    low = flat.lower()
    found = [i for i in (low.find(w) for w in words) if i >= 0]
    start = max(0, min(found, default=0) - width // 3)
    start = min(start, len(flat) - width)
    return ("…" if start else "") + flat[start:start + width] + ("…" if start + width < len(flat) else "")


@dataclass(frozen=True)
class Hit:
    source: dict              # the source row (model.get / list_rows shape)
    version: model.Version    # always the head
    unit: Unit
    snippet: str

    @property
    def address(self) -> str:
        return address.format_address(self.source["key"], self.version.sha256, self.unit.selector)

    def brief(self) -> dict:
        """The hit as tools show it (``snippet`` is what callers may cap)."""
        src = self.source
        return {"source": src["key"], "kind": src["kind"], "name": src["name"], "detail": src["detail"],
                "path": src.get("file_path"),
                "format": src["format"], "confidential": bool(src["confidential"]),
                "version": self.version.short, "seq": self.version.seq, "unit": self.unit.unit,
                "selector": self.unit.selector, "address": self.address, "snippet": self.snippet}


def _vision_units(conn, version: model.Version) -> Iterator[Unit]:
    rows = conn.execute("SELECT region, model, description FROM source_vision WHERE version_id = %s "
                        "ORDER BY region, created_at DESC", (version.id,)).fetchall()
    for r in rows:
        yield Unit(r["region"], "vision", f"(vision model {r['model']}) {r['description']}")


def units(conn, source: dict, version: model.Version) -> Iterator[Unit]:
    resolver = resolve.for_kind(source["kind"])
    return _vision_units(conn, version) if resolver.vision else resolver.search_units(version)


def _innermost(hits: list[Hit]) -> list[Hit]:
    """Drop a nested unit's hit when a unit inside it matched too (HTML: a section and its paragraph);
    nested units form a tree, so in document order a container is followed by what it contains."""
    nested = sorted((h for h in hits if h.unit.span), key=lambda h: (h.unit.span[0], -h.unit.span[1]))
    dropped = {id(h) for h, nxt in zip(nested, nested[1:], strict=False) if nxt.unit.span[0] < h.unit.span[1]}
    return [h for h in hits if id(h) not in dropped]


def _search_source(conn, source: dict, words: list[str], room: int) -> list[Hit]:
    """Up to ``room`` hits in one source's head version (nested units are scanned whole first)."""
    version = model.version(conn, source)
    found: list[Hit] = []
    for unit in units(conn, source, version):
        low = unit.text.lower()
        if not unit.text or len(unit.selector) > address.MAX_SELECTOR or not all(w in low for w in words):
            continue
        found.append(Hit(source, version, unit, snippet(unit.text, words)))
        if unit.span is None and len(found) >= room:
            break
    return _innermost(found)[:room]


def _rows(conn, who: Who, kinds: list[str] | None, ident: str | None) -> list[dict]:
    if ident:
        rows = [service.get_content(conn, who, ident)]
    else:  # share-link guests search only what they may read (open sources)
        rows = [r for r in model.list_rows(conn, who.project_id) if not service.content_refused(who, r)]
    return [r for r in rows if r.get("head_version_id") and (not kinds or r["kind"] in kinds)]


def search(conn, who: Who, words: list[str], *, limit: int = MAX_HITS, kinds: list[str] | None = None,
           source: str | None = None, admit: Callable[[dict], bool] | None = None) -> list[Hit]:
    """Hits for ``words`` in the head versions of the project's sources (by name order), at most
    ``limit``. ``kinds`` / ``source`` narrow the sources; ``admit(row)`` lets a caller skip sources
    (the agent tool: confidential images, used-up budgets). Share-link guests never search a confidential
    source's content (ADR 10: they see that it exists, not what it holds)."""
    hits: list[Hit] = []
    for row in _rows(conn, who, kinds, source):
        if len(hits) >= limit:
            break
        if admit is None or admit(row):
            hits.extend(_search_source(conn, row, words, limit - len(hits)))
    return hits
