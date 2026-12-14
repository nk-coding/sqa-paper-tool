"""Per-kind resolvers (ADR 2 §3): one interface turns a version and a selector into the cited span.

A resolver knows its kind's formats and limits (:meth:`Resolver.prepare`, run on every new version),
resolves selectors (:meth:`Resolver.resolve` → :class:`Span` with ``text``, ``locator`` and the
``span_sha256`` of the *normalised* content), follows a selector onto a newer version
(:meth:`Resolver.follow`; ``None`` = the span is lost) and says what the checker reads
(:meth:`Resolver.judge_text`; ``judged = False`` kinds are verified by people only).

Phase 1 registers ``code`` and ``note``, S1 ``data`` (``data.py``), S2 ``web``, S3 ``image``, S4
``html``. Optional hooks beside the interface: ``extensions`` (:func:`kind_for_name`), ``empty_reason``,
:meth:`Resolver.report`, :meth:`Resolver.extras`, :meth:`Resolver.follow_in` (with the source's
``settings``), :meth:`Resolver.view` (reading windows) and :meth:`Resolver.search_units` (what
:mod:`sqa_papers.sources.search` looks at). Resolvers never fetch, execute or import
anything: they read the immutable bytes of a version.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass, field

from ...access.common import AccessError
from .. import address


@dataclass(frozen=True)
class Prepared:
    """What :meth:`Resolver.prepare` makes of new bytes: mime, format and ``meta`` of the version."""

    mime: str
    format: str
    meta: dict = field(default_factory=dict)
    text_layer: list | None = None


@dataclass(frozen=True)
class Span:
    """A resolved selector: canonical ``selector`` (in terms of its version), the cited ``text`` as
    people read it, the ``locator`` for viewers and the hash of the normalised content."""

    selector: str
    text: str
    locator: dict
    span_sha256: str
    label: str


@dataclass(frozen=True)
class Unit:
    """One searchable piece of a version: the ``selector`` that cites it, what it is (``unit``: line,
    row, value, sentence, element), its ``text``, and for nested units (HTML elements) its ``span``
    (start, end) in the version's text, so a search keeps the innermost match."""

    selector: str
    unit: str
    text: str
    span: tuple[int, int] | None = None


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Resolver:
    """The interface every kind implements (see the module doc)."""

    kind = ""
    selectors: tuple[str, ...] = ()   # parse_selector kinds accepted besides 'whole'
    judged = True                     # False: the checker answers cannot_judge (people verify)
    vision = False                    # True: the vision judge reads it when LLM_VISION_MODEL is set
    max_bytes = 0
    extensions: tuple[str, ...] = ()  # file names an upload of this kind ends with (kind_for_name)
    empty_reason = ""                 # the checker's reason when a span has no text to judge

    def prepare(self, data: bytes, name: str) -> Prepared:
        raise NotImplementedError

    def resolve(self, version, selector: str) -> Span:
        raise NotImplementedError

    def follow(self, old, new, selector: str) -> str | None:
        raise NotImplementedError

    def follow_in(self, source: dict, old, new, selector: str) -> str | None:
        """:meth:`follow` with the source row at hand (its ``settings``, e.g. a CSV's ``row_key``)."""
        return self.follow(old, new, selector)

    def view(self, version, span: Span, offset: int = 0, limit: int | None = None) -> dict | None:
        """A window of the span for reading (``{text, pieces, data}``), or None: the span whole. Kinds
        whose spans can be large (data) answer windows, so no read returns 50 MB."""
        return None

    def judge_text(self, span: Span) -> str:
        return span.text

    def search_units(self, version) -> Iterator[Unit]:
        """The units a text search looks at, in reading order; kinds without text yield none (images:
        the search reads their vision descriptions instead)."""
        return iter(())

    def pieces(self, span: Span) -> list[dict]:
        """The span as numbered pieces ``{no, text}``: what a capped excerpt counts and cuts."""
        return [{"no": 1, "text": span.text}] if span.text else []

    def report(self, data: bytes) -> dict:
        """Extra fields for the answer to whoever added a version (HTML: blocked external references)."""
        return {}

    def extras(self, version, *, whole: bool) -> dict:
        """Extra fields for ``read_source`` (``whole``: the caller may get the source whole)."""
        return {}

    def check_selector(self, selector: str) -> dict:
        parsed = address.parse_selector(selector)
        if parsed["kind"] != "whole" and parsed["kind"] not in self.selectors:
            raise AccessError(f"a {self.kind} source takes no {parsed['kind']} selector "
                              f"({selector!r}); use {', '.join(self.selectors) or 'none'}", "invalid", 422)
        return parsed


_RESOLVERS: dict[str, Resolver] = {}


def register(resolver: Resolver) -> Resolver:
    _RESOLVERS[resolver.kind] = resolver
    return resolver


def for_kind(kind: str) -> Resolver:
    found = _RESOLVERS.get(kind)
    if found is None:
        raise AccessError(f"sources of kind {kind!r} are not supported on this server yet",
                          "unsupported", 422)
    return found


def kinds() -> list[str]:
    return sorted(_RESOLVERS)


def kind_for_name(name: str, default: str = "code") -> str:
    """The kind an uploaded file becomes, by its name's ending (``report.html`` → ``html``)."""
    low = (name or "").lower()
    return next((r.kind for r in _RESOLVERS.values() if r.extensions and low.endswith(r.extensions)), default)


from . import (  # noqa: E402, F401 - registers the kinds (one per line)
    code,
    html,
    image,
    note,
    web,
)
from . import data as _data  # noqa: E402, F401, I001 - CSV/TSV, JSON and logs (ADR 2 stream S1)
