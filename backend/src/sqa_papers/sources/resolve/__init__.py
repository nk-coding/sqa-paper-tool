"""Per-kind resolvers (ADR 2 §3): one interface turns a version and a selector into the cited span.

A resolver knows its kind's formats and limits (:meth:`Resolver.prepare`, run on every new version),
resolves selectors (:meth:`Resolver.resolve` → :class:`Span` with ``text``, ``locator`` and the
``span_sha256`` of the *normalised* content), follows a selector onto a newer version
(:meth:`Resolver.follow`; ``None`` = the span is lost) and says what the checker reads
(:meth:`Resolver.judge_text`; ``judged = False`` kinds are verified by people only).

Phase 1 registers ``code`` and ``note``; data, web, image and HTML resolvers register themselves the
same way (``register``) when their streams land. Resolvers never fetch, execute or import anything:
they read the immutable bytes of a version.
"""

from __future__ import annotations

import hashlib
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


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Resolver:
    """The interface every kind implements (see the module doc)."""

    kind = ""
    selectors: tuple[str, ...] = ()   # parse_selector kinds accepted besides 'whole'
    judged = True                     # False: the checker answers cannot_judge (people verify)
    max_bytes = 0

    def prepare(self, data: bytes, name: str) -> Prepared:
        raise NotImplementedError

    def resolve(self, version, selector: str) -> Span:
        raise NotImplementedError

    def follow(self, old, new, selector: str) -> str | None:
        raise NotImplementedError

    def judge_text(self, span: Span) -> str:
        return span.text

    def pieces(self, span: Span) -> list[dict]:
        """The span as numbered pieces ``{no, text}``: what a capped excerpt counts and cuts."""
        return [{"no": 1, "text": span.text}] if span.text else []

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


from . import code, note  # noqa: E402, F401 - registers the phase 1 kinds
