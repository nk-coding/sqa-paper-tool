"""Copy a project: a new project owned by the caller with the source's files and references.

What is copied (``POST /api/projects/{id}/copy``, any member of the source):

- every folder, text file (its current live text) and binary (same blob, no byte copy), generated
  files stay generated; main file, engine and settings;
- the project's papers (``project_papers`` with their confidential flag, source ``reuse``) and the
  citation keys (``project_bib_keys``), so ``sqa-refs.bib`` and every ``\\cite`` keep working with
  the same keys;
- the claims with their evidence, status and last verdict. Each claim's anchor is re-created by
  its quote in the copied file (prefix/suffix, then nearest position); claims whose passage is
  orphaned in the source are left out.

Not copied: members (the caller becomes the only member, as owner), share links, comments,
suggestions, builds, git history and named versions, project chats. The copy starts unarchived.
Guard: tests/test_projects_a_copy_has_the_files_but_not_the_people.py.
"""

from __future__ import annotations

import logging

from . import store, textdocs

log = logging.getLogger(__name__)


def _copy_files(conn, src: str, dst: str, actor) -> dict[str, tuple[str, str]]:
    """Copy the file tree; returns source text file id → (new file id, text)."""
    texts: dict[str, tuple[str, str]] = {}
    system = textdocs.system_actor()
    for row in store.list_files(conn, src):
        if row["kind"] == "folder":
            if store.get_file_by_path(conn, dst, row["path"]) is None:
                store.create_folder(conn, dst, row["path"], actor)
        elif row["kind"] == "text":
            text = textdocs.read_text(conn, str(row["id"]))
            new = store.create_text_file(conn, dst, row["path"], text, system if row["generated"] else actor,
                                         generated=row["generated"])
            texts[str(row["id"])] = (str(new["id"]), text)
        else:
            store.insert_binary_row(conn, dst, row["path"], row["sha256"], row["size"], actor)
    return texts


def _copy_references(conn, src: str, dst: str, user_id: str) -> None:
    conn.execute(
        "INSERT INTO project_papers (project_id, paper_id, added_by, source, confidential, note, bibtex_key,"
        " entry) SELECT %s, paper_id, %s, 'reuse', confidential, note, bibtex_key, entry FROM project_papers"
        " WHERE project_id = %s",
        (dst, user_id, src),
    )
    conn.execute(
        "INSERT INTO project_bib_keys (project_id, key, paper_id, source, bib_path, match, pinned)"
        " SELECT %s, key, paper_id, source, bib_path, match, pinned FROM project_bib_keys"
        " WHERE project_id = %s",
        (dst, src),
    )


def _claim_rows(conn, src: str) -> list[dict]:
    from .. import anchors

    anchors.resolve_many(conn, src)  # refresh quotes/contexts to the live text first
    return conn.execute(
        "SELECT c.id, c.kind, c.cite_keys, c.status, c.verdict, c.note, c.verified_at,"
        " a.file_id, a.quote, a.prefix, a.suffix, a.pos_hint, a.state"
        " FROM claims c JOIN anchors a ON a.id = c.anchor_id WHERE c.project_id = %s ORDER BY c.created_at",
        (src,),
    ).fetchall()


def _anchor_in_copy(conn, dst: str, claim: dict, texts: dict[str, tuple[str, str]]) -> str | None:
    from .. import anchors
    from ..writing.latex import locate_quote

    target = texts.get(str(claim["file_id"]))
    if claim["state"] == "orphaned" or target is None or not claim["quote"]:
        return None
    file_id, text = target
    quote = claim["quote"]
    start = locate_quote(text, quote, claim["prefix"] or "", claim["suffix"] or "", claim["pos_hint"])
    if start is None:
        return None
    return anchors.create(conn, dst, file_id, start, start + len(quote))


def _copy_claims(conn, src: str, dst: str, texts: dict[str, tuple[str, str]], user_id: str) -> int:
    copied = 0
    for claim in _claim_rows(conn, src):
        anchor_id = _anchor_in_copy(conn, dst, claim, texts)
        if anchor_id is None:
            continue
        new = conn.execute(
            "INSERT INTO claims (project_id, anchor_id, kind, cite_keys, status, verdict, note, created_by,"
            " verified_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (dst, anchor_id, claim["kind"], claim["cite_keys"], claim["status"],
             _jsonb(claim["verdict"]), claim["note"], user_id, claim["verified_at"]),
        ).fetchone()
        conn.execute(
            "INSERT INTO claim_evidence (claim_id, paper_id, item_key, file_id, note, added_by)"
            " SELECT %s, paper_id, item_key, file_id, note, %s FROM claim_evidence WHERE claim_id = %s",
            (new["id"], user_id, claim["id"]),
        )
        copied += 1
    return copied


def _jsonb(value):
    from psycopg.types.json import Jsonb

    return None if value is None else Jsonb(value)


def copy_project(conn, source_id: str, owner_id: str, title: str, actor) -> dict:
    """The new project's row (see the module doc for what is copied)."""
    source = store.require_project(conn, source_id)
    project = store.insert_project(conn, title, owner_id)
    dst = str(project["id"])
    store.update_project(conn, dst, {"main_path": source["main_path"], "engine": source["engine"],
                                     "settings": dict(source["settings"] or {})})
    texts = _copy_files(conn, source_id, dst, actor)
    _copy_references(conn, source_id, dst, owner_id)
    claims = _copy_claims(conn, source_id, dst, texts, owner_id)
    log.info("project %s copied to %s (%d files, %d claims)", source_id, dst, len(texts), claims)
    return store.require_project(conn, dst)
