"""Source evidence of claims (``claim_source_evidence``), beside paper evidence (``claim_evidence``).

``writing.evidence`` sends ``src:`` and ``file:`` addresses here, so every evidence path (tools, REST,
the project chat, the git sidecar) takes them; ``writing.evidence.for_claims`` returns the union of
both tables in one item shape. A row cites a span of one version; ``attach`` at an older version
follows it to the head at once (``sources.follow``).

Fingerprint keys (``review.evidence_keys``): ``src:<source id>=<span_sha256>`` for current evidence,
so a span that only moves keeps the claim's fingerprint, and ``src:<source id>#<selector>=lost`` for
lost evidence. Paper keys are untouched: a claim with paper evidence only keeps its fingerprint.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from ..access.common import AccessError, jsonable
from . import address, follow, model, project_files, resolve

log = logging.getLogger(__name__)


def _target(conn, project_id: str, addr: address.Address, *, user_id: str | None, via: str) -> dict:
    if addr.scheme == "file":
        return project_files.ensure(conn, project_id, addr.target, user_id=user_id, via=via)
    return model.get(conn, project_id, addr.target)


def attach(conn, claim_id: str, project_id: str, text: str, *, note: str = "", user_id: str | None = None,
           via: str = "user", keep_note: bool = False) -> dict:
    """Attach (or refresh) the span ``text`` names; returns ``{type, source_id, source_key, selector,
    version, address}`` as stored after following to the head."""
    addr = address.parse(text)
    source = _target(conn, project_id, addr, user_id=user_id, via=via)
    version = model.version(conn, source, addr.version)
    span = resolve.for_kind(source["kind"]).resolve(version, addr.selector)
    note_sql = ("CASE WHEN EXCLUDED.note = '' THEN claim_source_evidence.note ELSE EXCLUDED.note END"
                if keep_note else "EXCLUDED.note")
    row = conn.execute(
        "INSERT INTO claim_source_evidence (claim_id, source_id, selector, version_id, span_sha256, note, "
        "added_by, added_via) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (claim_id, source_id, selector) DO UPDATE SET version_id = EXCLUDED.version_id, "
        "span_sha256 = EXCLUDED.span_sha256, state = 'current', prev_version_id = NULL, "
        "prev_selector = NULL, "
        f"note = {note_sql} RETURNING *",
        (str(claim_id), source["id"], span.selector, version.id, span.span_sha256, (note or "")[:2000],
         user_id, via)).fetchone()
    selector = span.selector
    if str(version.id) != str(source["head_version_id"]):
        selector = follow.follow_row(conn, source, row, model.version_by_id(conn, source["head_version_id"]))
        if selector is None:  # lost on the way to the head: stays pinned where it was cited
            selector = span.selector
    head = model.version_by_id(conn, source["head_version_id"])
    conn.execute("UPDATE claims SET updated_at = now() WHERE id = %s", (str(claim_id),))
    return {"type": "source", "source_id": str(source["id"]), "source_key": source["key"],
            "selector": selector, "item_key": selector, "version": head.short,
            "address": address.format_address(source["key"], head.sha256, selector)}


def detach(conn, claim_id: str, source_id: str, selector: str) -> bool:
    cur = conn.execute("DELETE FROM claim_source_evidence WHERE claim_id = %s AND source_id = %s "
                       "AND selector = %s", (str(claim_id), str(source_id), selector))
    conn.execute("UPDATE claims SET updated_at = now() WHERE id = %s", (str(claim_id),))
    return cur.rowcount > 0


def _rows(conn, claim_ids: list[str]) -> list[dict]:
    return conn.execute(
        "SELECT e.*, s.key, s.kind, s.name, s.detail, s.format, s.confidential, s.removed_at, s.project_id, "
        "s.url, v.meta->>'fetched_at' AS fetched_at, "
        "f.path AS file_path, v.seq, v.sha256, v.mime, v.meta, pv.sha256 AS prev_sha256 "
        "FROM claim_source_evidence e "
        "JOIN sources s ON s.id = e.source_id JOIN source_versions v ON v.id = e.version_id "
        "LEFT JOIN source_versions pv ON pv.id = e.prev_version_id "
        "LEFT JOIN project_files f ON f.id = s.project_file_id "
        "WHERE e.claim_id = ANY(%s::uuid[]) ORDER BY e.added_at, e.selector", (list(claim_ids),)).fetchall()


def span_of(row: dict) -> resolve.Span | None:
    """The cited span of an evidence row (its pinned version), or None when it cannot be read."""
    try:
        version = model.Version(str(row["version_id"]), str(row["source_id"]), int(row["seq"]),
                                row["sha256"], 0, row.get("mime") or "", dict(row.get("meta") or {}), None,
                                None, "")
        return resolve.for_kind(row["kind"]).resolve(version, row["selector"])
    except (AccessError, FileNotFoundError, ValueError):
        log.warning("source evidence %s#%s cannot be resolved", row["key"], row["selector"], exc_info=True)
        return None


Reveal = Callable[[dict], bool]  # charges a confidential item's ``text`` (False: withheld, ``access.budget``)


def with_item_text(item: dict, text: str | None, withheld: bool, reveal: Reveal | None) -> None:
    """Put ``text`` on an evidence item (paper or source): always for open items; for withheld
    (confidential) ones only when ``reveal`` charges it (it sets ``text`` None and ``text_withheld``
    when the budget does not cover it)."""
    if not withheld:
        item["text"] = text
    elif reveal is not None and text:
        item["text"] = text
        reveal(item)


def _item(r: dict, *, with_text: bool, with_notes: bool, withheld: bool, reveal: Reveal | None) -> dict:
    span = span_of(r)
    item = {"type": "source", "address": address.format_address(r["key"], r["sha256"], r["selector"]),
            "kind": r["kind"], "source_id": r["source_id"], "source_key": r["key"], "name": r["name"],
            "detail": r["detail"], "format": r["format"], "path": r["file_path"], "selector": r["selector"],
            "version": r["sha256"][:address.VERSION_HEX], "version_seq": r["seq"],
            "version_id": r["version_id"],
            "locator": span.locator if span else address.parse_selector(r["selector"]),
            "state": r["state"], "removed": r["removed_at"] is not None,
            "prev_version": (r["prev_sha256"] or "")[:address.VERSION_HEX] or None,
            "prev_selector": r["prev_selector"], "confidential": bool(r["confidential"]),
            "url": r["url"], "fetched_at": r["fetched_at"],
            "note": r["note"] if with_notes and not withheld else "", "added_via": r["added_via"],
            "added_at": r["added_at"]}
    if with_text:
        with_item_text(item, span.text if span else None, withheld, reveal)
    return item


def for_claims(conn, claim_ids: list[str], *, with_text: bool = True, with_notes: bool = True,
               open_text_only: bool = False, reveal: Reveal | None = None) -> dict[str, list[dict]]:
    """claim id → source evidence items (same switches as ``writing.evidence.for_claims``)."""
    out: dict[str, list[dict]] = {}
    for r in _rows(conn, claim_ids) if claim_ids else []:
        withheld = open_text_only and r["confidential"]
        item = _item(r, with_text=with_text, with_notes=with_notes, withheld=withheld, reveal=reveal)
        out.setdefault(str(r["claim_id"]), []).append(jsonable(item))
    return out


def keys(conn, claim_ids: list[str]) -> dict[str, list[str]]:
    """claim id → fingerprint keys of its source evidence (see the module doc)."""
    if not claim_ids:
        return {}
    rows = conn.execute("SELECT claim_id, source_id, selector, span_sha256, state FROM claim_source_evidence "
                        "WHERE claim_id = ANY(%s::uuid[])", (list(claim_ids),)).fetchall()
    out: dict[str, list[str]] = {}
    for r in rows:
        key = (f"src:{r['source_id']}#{r['selector']}=lost" if r["state"] == "lost"
               else f"src:{r['source_id']}={r['span_sha256']}")
        out.setdefault(str(r["claim_id"]), []).append(key)
    return out


def matches(item: dict, text: str, *, previous: bool = False) -> bool:
    """Whether a source evidence item is the one an address names: the same source (key, or path for
    ``file:``) and the same selector (``previous``: the selector before it last moved); the version
    is not compared."""
    try:
        addr = address.parse(text)
    except AccessError:
        return False
    same = item.get("source_key") == addr.target if addr.scheme == "src" else item.get("path") == addr.target
    return same and addr.selector == item.get("prev_selector" if previous else "selector")
