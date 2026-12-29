"""HTML artefacts (ADR 2 §1, §9): self-contained pages an agent publishes (or a person uploads).

- :func:`publish` stores a page as an ``html`` source (origin ``artefact``), or as a new version of the
  html source ``key``; the answer lists the external references, blocked at view time.
- :func:`document` is what the sandboxed viewer needs: the page as ``srcdoc`` with the no-network policy
  already in front of it, plus its citable elements (the static text the checker sees).

Nothing here serves the page as ``text/html``: the raw route answers a ``text/plain`` attachment and the
viewer renders ``srcdoc`` in ``<iframe sandbox="allow-scripts">`` (never ``allow-same-origin``). See
docs/develop/claim-verification.md "HTML artefacts" for the viewer's rules and its guard.
"""

from __future__ import annotations

from ..access.common import AccessError, jsonable
from ..writing import evidence as paper_evidence
from ..writing.project import Who
from . import address, model, resolve, service
from .resolve import html

MAX_TITLE = 200
FRAME_CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
             "img-src data: blob:; font-src data:; media-src data: blob:; connect-src 'none'; "
             "form-action 'none'; base-uri 'none'")
CSP_META = f'<meta http-equiv="Content-Security-Policy" content="{FRAME_CSP}">'
SRCDOC_PREFIX = "<!DOCTYPE html>" + CSP_META


def srcdoc(text: str) -> str:
    """The page behind :data:`SRCDOC_PREFIX`: our own doctype (standards mode) and the policy at offset 0,
    then the author's text unchanged. Nothing of the author's is parsed to find a place for the meta: a
    leading comment can end earlier than it seems (``<!-->``, ``--!>``) and run a script before a policy
    placed after it. The parser ignores a later doctype of the page and moves the meta into ``head`` before
    anything the page says; a meta policy only adds restrictions, so the page cannot loosen it."""
    return SRCDOC_PREFIX + text


def publish(conn, who: Who, text: str, *, title: str | None = None, key: str | None = None) -> dict:
    """Publish ``text`` (one HTML document) as a new artefact, or as a new version of the html source
    ``key`` (an artefact or an uploaded page). A new artefact is named by ``title``, else the page's
    ``<title>``."""
    service.require_writer(who)
    text = str(text or "")
    if len(text) > html.MAX_BYTES:
        raise AccessError(f"an HTML artefact is at most {html.MAX_BYTES // 2**20} MB", "too_large", 413)
    data = text.encode("utf-8")
    title = (title or "").strip()[:MAX_TITLE]
    source = _existing(conn, who, key)
    if source is not None:
        if title and title != source["name"]:
            conn.execute("UPDATE sources SET name = %s WHERE id = %s", (title, source["id"]))
        return service.new_version(conn, who, source, data)
    prepared = resolve.for_kind("html").prepare(data, title or "artefact")
    name = title or prepared.meta.get("title") or "Artefact"
    source = model.create(conn, who.project_id, kind="html", name=name, origin="artefact", key=key,
                          created_by=who.user_id, created_via=paper_evidence.via_of(who), fmt="html")
    return service.new_version(conn, who, source, data)


def _existing(conn, who: Who, key: str | None) -> dict | None:
    if not key:
        return None
    try:
        source = model.get(conn, who.project_id, key)
    except AccessError:
        return None
    if source["kind"] != "html":
        raise AccessError(f"source {source['key']!r} is a {source['kind']} source, not an HTML artefact",
                          "conflict", 409)
    return source


def document(conn, who: Who, ident: str, version: str | None = None) -> dict:
    """The viewer's payload for one version (default: the head) of an html source."""
    row = service.get_content(conn, who, ident)
    if row["kind"] != "html":
        raise AccessError(f"source {row['key']!r} is not an HTML artefact", "invalid", 422)
    ver = model.version(conn, row, version)
    ex = html.extract_version(ver.sha256)
    return jsonable({
        "source": service.brief(row), "version": ver.short, "seq": ver.seq,
        "head": ver.id == str(row["head_version_id"]),
        "address": address.format_address(row["key"], ver.sha256),
        "title": ex.title, "srcdoc": srcdoc(ver.text), "frame_csp": FRAME_CSP,
        "elements": [html.element_entry(ex, e) for e in ex.elements], "elements_truncated": ex.truncated,
        "text_chars": len(ex.text), "scripts": ex.scripts, "external_refs": list(ex.refs),
        "external_ref_count": ex.ref_count, "blocked": html.BLOCKED if ex.ref_count else None})
