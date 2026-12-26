"""Source operations for the REST routes, the agent tools and the project chat (one place each).

Who may do what (ADR 2 §8, decisions 2026-12-14):

- reading: members everything; agent tokens every source (confidential ones only as capped, budgeted
  excerpts — the tools apply :mod:`sqa_papers.access.budget`); share-link guests (signed in or not,
  ADR 3 §1) open sources only (confidential ones answer 404, like papers);
- writing (upload, cite a project file, notes, remove): the editor role, people and agent tokens, never
  share-link guests;
- the confidential flag: people with the editor role only (agent parity: excluded).

Every new source starts open. Shapes are the ones ADR 2 names for the frontend (``brief``, ``detail``,
``read``).
"""

from __future__ import annotations

from psycopg.types.json import Jsonb

from ..access.common import AccessError, jsonable
from ..writing import evidence as paper_evidence
from ..writing.project import Who
from . import address, follow, model, names, pixels, project_files, resolve, vision

MAX_NOTE_NAME = 120


def viewer_of(who: Who) -> dict:
    """The ``access.visibility`` view of a :class:`Who` (members, tokens, guests; ``external`` is
    ``access.common.is_external``: share-link visitors are guests even when signed in)."""
    return {"user_id": who.user_id, "project_id": who.project_id, "external": who.is_external,
            "token_id": who.token_id, "share_link_id": who.share_link_id}


def content_refused(who: Who, row: dict) -> bool:
    """A confidential source's content (text, pixels, bytes) stays with members and the capped agent
    tools; share-link guests see that it exists and its metadata, never its content (ADR 10)."""
    return bool(row.get("confidential")) and who.is_external and not who.token_id


def get_content(conn, who: Who, ident: str) -> dict:
    """The source row for a read of its content; 403 for a guest on a confidential source."""
    row = get(conn, who, ident)
    if content_refused(who, row):
        raise AccessError("The content of a confidential source stays with the project's members",
                          "confidential", 403)
    return row


def require_writer(who: Who) -> None:
    """People and agent tokens with the editor role; never share-link visitors, signed in or not."""
    if who.is_external and not who.token_id:
        raise AccessError("share-link guests cannot change sources", "forbidden", 403)
    who.require("editor")


def _citations(conn, source_ids: list[str]) -> dict[str, dict]:
    rows = conn.execute(
        "SELECT source_id, count(*) FILTER (WHERE state = 'current') AS current, "
        "count(*) FILTER (WHERE state = 'lost') AS lost, count(DISTINCT claim_id) AS claims, "
        "count(*) FILTER (WHERE state = 'current' AND prev_version_id IS NOT NULL) AS changed "
        "FROM claim_source_evidence WHERE source_id = ANY(%s::uuid[]) GROUP BY source_id",
        (source_ids,)).fetchall()
    return {str(r["source_id"]): {"current": r["current"], "lost": r["lost"], "claims": r["claims"],
                                  "changed": r["changed"]} for r in rows}


def brief(row: dict, citations: dict | None = None) -> dict:
    """The list shape of a source."""
    head = None
    if row.get("head_version_id"):
        head = {"id": row["head_version_id"], "version": row["head_sha256"][:address.VERSION_HEX],
                "seq": row["head_seq"], "size": row["head_size"], "created_at": row["head_at"]}
    return jsonable({
        "id": row["id"], "key": row["key"], "kind": row["kind"], "format": row["format"], "name": row["name"],
        "detail": row["detail"], "origin": row["origin"], "path": row.get("file_path"), "url": row.get("url"),
        "confidential": bool(row["confidential"]),
        "confidential_locked": row["origin"] == "project_file" or bool(row.get("confidential_locked")),
        "settings": row.get("settings") or {},
        "head": head, "address": (address.format_address(row["key"], row["head_sha256"])
                                  if row.get("head_sha256") else f"src:{row['key']}"),
        "citations": citations or {"current": 0, "lost": 0, "claims": 0, "changed": 0},
        "fetch": (row.get("settings") or {}).get("fetch") if row["kind"] == "web" else None,
        "created_via": row["created_via"], "created_at": row["created_at"], "updated_at": row["updated_at"]})


def list_sources(conn, who: Who) -> list[dict]:
    rows = model.list_rows(conn, who.project_id)
    counts = _citations(conn, [str(r["id"]) for r in rows])
    return [brief(r, counts.get(str(r["id"]))) for r in rows]


def get(conn, who: Who, ident: str) -> dict:
    return model.get(conn, who.project_id, ident)


def _evidence_of(conn, source_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT e.claim_id, e.selector, e.state, e.prev_selector, e.added_via, e.added_at, v.sha256, "
        "pv.sha256 AS prev_sha256, s.key FROM claim_source_evidence e JOIN sources s ON s.id = e.source_id "
        "JOIN source_versions v ON v.id = e.version_id "
        "LEFT JOIN source_versions pv ON pv.id = e.prev_version_id "
        "WHERE e.source_id = %s ORDER BY e.added_at", (source_id,)).fetchall()
    return [{"claim_id": r["claim_id"],
             "address": address.format_address(r["key"], r["sha256"], r["selector"]),
             "selector": r["selector"], "state": r["state"], "version": r["sha256"][:address.VERSION_HEX],
             "prev_version": (r["prev_sha256"] or "")[:address.VERSION_HEX] or None,
             "prev_selector": r["prev_selector"], "added_via": r["added_via"], "added_at": r["added_at"]}
            for r in rows]


def detail(conn, who: Who, ident: str) -> dict:
    """A source with its versions and the evidence that cites it."""
    row = get(conn, who, ident)
    head = str(row["head_version_id"])
    hide_meta = content_refused(who, row)  # a version's meta describes its content
    versions = [{"id": v.id, "version": v.short, "seq": v.seq, "size": v.size, "mime": v.mime,
                 "meta": None if hide_meta else v.meta,
                 "created_at": v.created_at, "created_via": v.created_via, "head": v.id == head}
                for v in reversed(model.versions(conn, str(row["id"])))]
    out = brief(row, _citations(conn, [str(row["id"])]).get(str(row["id"])))
    return jsonable({**out, "versions": versions, "evidence": _evidence_of(conn, str(row["id"]))})


def read(conn, who: Who, ident: str, *, version: str | None = None, selector: str | None = None,
         offset: int = 0, limit: int | None = None, with_layer: bool = False) -> dict:
    """The cited span (or the whole source) of a version (default: the head) as text and numbered pieces.
    Kinds with large spans (data) answer a window (``offset``, ``limit``) and its structure in ``data``
    (a table's rows, a JSON node's children, a log's lines). Callers that cap (agent tools on
    confidential sources) cut ``pieces``, rebuild ``text`` and drop ``data``. ``with_layer`` (the
    people's viewer only): kinds with a text layer add it whole as ``layer``."""
    row = get_content(conn, who, ident)
    ver = model.version(conn, row, version)
    resolver = resolve.for_kind(row["kind"])
    span = resolver.resolve(ver, address.canonical(selector))
    view = resolver.view(ver, span, offset, limit)
    out = {
        "source": brief(row), "version": ver.short, "seq": ver.seq,
        "head": ver.id == str(row["head_version_id"]),
        "address": address.format_address(row["key"], ver.sha256, span.selector), "selector": span.selector,
        "label": span.label, "locator": span.locator, "text": span.text, "pieces": resolver.pieces(span),
        "meta": ver.meta, "mime": ver.mime, "truncated": False,
        **({"layer": resolver.layer_view(ver)} if with_layer and hasattr(resolver, "layer_view") else {})}
    if view is not None:
        out.update(text=view["text"], pieces=view["pieces"], data=view["data"])
    if resolver.vision:  # what vision models said about this region: beside the text layer, never in it
        out["vision"] = vision.descriptions(conn, ver.id, span.selector)
    return jsonable(out)


def image(conn, who: Who, ident: str, *, version: str | None = None, selector: str | None = None,
          max_side: int | None = None) -> dict:
    """An image source's region (default: the whole image) of a version as PNG, scaled down to
    ``max_side``: ``{row, version, span, png, width, height}``. Callers decide who may get pixels."""
    row = get_content(conn, who, ident)
    if row["kind"] != "image":
        raise AccessError(f"source {row['key']!r} is not an image", "invalid", 422)
    ver = model.version(conn, row, version)
    resolver = resolve.for_kind("image")
    span = resolver.resolve(ver, address.canonical(selector))
    png, width, height = pixels.crop_png(ver.sha256, resolver.box(ver, span.selector), max_side)
    return {"row": row, "version": ver, "span": span, "png": png, "width": width, "height": height}


def raw(conn, who: Who, ident: str, version: str | None) -> tuple[dict, model.Version, bytes]:
    row = get_content(conn, who, ident)
    ver = model.version(conn, row, version)
    return row, ver, ver.data


def _new_head(conn, who: Who, source: dict, data: bytes) -> dict:
    _ver, changed = model.add_version(conn, source, data, created_by=who.user_id,
                                      created_via=paper_evidence.via_of(who))
    fresh = model.get(conn, who.project_id, str(source["id"]))
    if changed:
        follow.follow_source(conn, fresh)
    return {**brief(fresh), "new_version": changed}


def _retell(conn, who: Who, source: dict, detail: str) -> dict:
    """The source with a new detail (an empty one keeps what is there)."""
    detail = names.clean_detail(detail)
    if not detail or detail == source["detail"]:
        return source
    conn.execute("UPDATE sources SET detail = %s, updated_at = now() WHERE id = %s", (detail, source["id"]))
    return model.get(conn, who.project_id, str(source["id"]))


def upload(conn, who: Who, name: str, data: bytes, *, key: str | None = None,
           detail: str | None = None) -> dict:
    """An upload: a new source of the kind its name says (``.html`` → html; data: ``.csv``/``.tsv``,
    ``.json``, logs ``.log``/``.txt``/``.out``; ``.png``/``.jpg``/``.webp`` → image; else code), or a new
    version of the uploaded source ``key`` (its kind and name stay). HTML artefacts take uploads too.
    ``detail`` says where the file is from; brackets at the end of ``name`` count as one (:mod:`.names`)."""
    require_writer(who)
    name, bracketed = names.split(str(name or ""))
    name, detail = name.rsplit("/", 1)[-1].strip(), detail or bracketed
    if not name:
        raise AccessError("a file name is required", "invalid", 422)
    if key:
        try:
            source = model.get(conn, who.project_id, key)
        except AccessError:
            source = None
        if source is not None:
            if source["origin"] not in ("upload", "artefact"):
                raise AccessError(f"source {source['key']!r} is not an upload ({source['origin']})",
                                  "conflict", 409)
            return new_version(conn, who, _retell(conn, who, source, detail), data)
    kind = resolve.kind_for_name(name)
    resolve.for_kind(kind).prepare(data, name)  # refuse bad bytes before a source exists
    source = model.create(conn, who.project_id, kind=kind, name=name, origin="upload", key=key,
                          created_by=who.user_id, created_via=paper_evidence.via_of(who), detail=detail)
    return new_version(conn, who, source, data)


def new_version(conn, who: Who, source: dict, data: bytes) -> dict:
    """``data`` as the source's head, answered with what the kind reports about it."""
    return {**_new_head(conn, who, source, data), **resolve.for_kind(source["kind"]).report(data)}


def add_project_file(conn, who: Who, path: str) -> dict:
    """Cite a project file: its source (created once), snapshotted now."""
    require_writer(who)
    row = project_files.ensure(conn, who.project_id, path, user_id=who.user_id,
                               via=paper_evidence.via_of(who))
    return brief(row)


def write_note(conn, who: Who, text: str, *, name: str | None = None, ident: str | None = None) -> dict:
    """A new note, or a new version of the note ``ident``."""
    require_writer(who)
    data = str(text or "").encode("utf-8")
    if ident:
        source = model.get(conn, who.project_id, ident)
        if source["kind"] != "note":
            raise AccessError(f"source {source['key']!r} is not a note", "conflict", 409)
        if name and name.strip() and name.strip() != source["name"]:
            conn.execute("UPDATE sources SET name = %s WHERE id = %s",
                         (name.strip()[:MAX_NOTE_NAME], source["id"]))
        return _new_head(conn, who, source, data)
    resolve.for_kind("note").prepare(data, name or "note")
    title = (name or "").strip()[:MAX_NOTE_NAME] or "Note"
    source = model.create(conn, who.project_id, kind="note", name=title, origin="note",
                          created_by=who.user_id, created_via=paper_evidence.via_of(who), fmt="markdown")
    return _new_head(conn, who, source, data)


def remove(conn, who: Who, ident: str) -> dict:
    """Hide a source; its key stays reserved and the evidence citing it is lost (claims ``changed``)."""
    require_writer(who)
    source = get(conn, who, ident)
    model.remove(conn, source)
    lost = follow.lose_all(conn, source)
    return {"key": source["key"], "removed": True, "claims_changed": sorted(lost)}


def set_confidential(conn, who: Who, ident: str, confidential: bool, *, confirm: bool = False) -> dict:
    """People only (agent parity: excluded): the flag decides what tokens get whole and guests see.
    Un-flagging needs ``confirm``, a copy's locked source stays confidential and every flip is audited
    (``projects.confidentiality``)."""
    from ..projects import confidentiality

    if who.is_external or who.user_id is None:
        raise AccessError("only members mark a source confidential", "forbidden", 403)
    who.require("editor")
    source = get(conn, who, ident)
    if confidentiality.check(source["confidential"], confidential, locked=source["confidential_locked"],
                             confirm=confirm):
        model.set_confidential(conn, source, confidential)
        confidentiality.record(conn, who.project_id, who.user_id, "source", str(source["id"]),
                               f"{source['key']} · {source['name']}", bool(confidential))
    return brief(model.get(conn, who.project_id, str(source["id"])))


def set_row_key(conn, who: Who, ident: str, row_key: list[str] | None) -> dict:
    """The columns that identify a CSV/TSV source's rows across versions (``settings.row_key``; empty or
    None: rows follow by content). Checked against the head: the columns exist and identify every row.
    It changes how evidence follows later versions, not the evidence already followed."""
    require_writer(who)
    source = get(conn, who, ident)
    head = model.version(conn, source)
    if source["kind"] != "data" or (head.meta or {}).get("format") not in ("csv", "tsv"):
        raise AccessError(f"source {source['key']!r} is not a CSV/TSV table", "conflict", 409)
    key = [str(k).strip() for k in row_key or [] if str(k).strip()][:8]
    if key:
        from .resolve import table

        table.check_key(head.sha256, head.meta["format"], tuple(key))
    settings = {**(source.get("settings") or {}), "row_key": key}
    if not key:
        settings.pop("row_key")
    conn.execute("UPDATE sources SET settings = %s, updated_at = now() WHERE id = %s",
                 (Jsonb(settings), source["id"]))
    return brief(model.get(conn, who.project_id, str(source["id"])))
