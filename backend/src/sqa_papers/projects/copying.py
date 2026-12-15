"""Copy a project: a new project owned by the caller with the source's files and references.

What is copied (``POST /api/projects/{id}/copy``, any member of the source):

- every folder, text file (its current live text) and binary (same blob, no byte copy), generated
  files stay generated; main file, engine and settings;
- the project's papers (``project_papers`` with their confidential flag, source ``reuse``) and the
  citation keys (``project_bib_keys``), so ``sqa-refs.bib`` and every ``\\cite`` keep working with
  the same keys;
- the project's sources (ADR 2) with all their versions, settings, confidential flags and notes
  (``sources.copying``: blobs are shared by content hash, project-file sources point at the copied
  files, web sources keep their fetch facts but no queued fetch);
- the claims with their evidence (paper and source evidence, the latter on the copied sources), their
  review (state, note, who and when) and the checker's last result. Each claim's anchor is re-created
  by its quote in the copied file (prefix/suffix, then nearest position); claims whose passage is
  orphaned in the source are left out. A claim's fingerprint names source ids, which differ in the
  copy, so a review (and a check) that matched the original's current fingerprint is carried over to
  the copy's: a verified claim stays verified, a ``changed`` one stays ``changed``;
- the validation groups with their order and sign-off, each copied claim in the copy of its group
  (``writing.group_copying``: a sign-off current in the original stays ``signed`` when all its
  members were copied, otherwise it shows ``changed``).

Not copied: members (the caller becomes the only member, as owner), share links, comments,
suggestions, builds, git history and named versions, project chats, review, checker and sign-off
logs. The copy starts unarchived.
Guards: tests/test_projects_a_copy_has_the_files_but_not_the_people.py,
tests/test_a_project_copy_keeps_its_sources_and_the_source_evidence_of_its_claims.py,
tests/test_a_project_copy_keeps_its_validation_groups_and_current_sign_offs.py.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from . import store, textdocs

if TYPE_CHECKING:
    from ..sources.copying import Copied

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


_REVIEW = ("review_state", "review_note", "reviewed_by", "reviewed_at", "review_fingerprint", "check_result",
           "check_fingerprint", "checked_at")


def _claim_rows(conn, src: str) -> list[dict]:
    from .. import anchors

    anchors.resolve_many(conn, src)  # refresh quotes/contexts to the live text first
    return conn.execute(
        "SELECT c.id, c.anchor_id, c.kind, c.cite_keys, c.status, c.verdict, c.note, c.verified_at, "
        + ", ".join(f"c.{col}" for col in _REVIEW) +
        ", a.file_id, a.quote, a.prefix, a.suffix, a.pos_hint, a.state"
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


def _insert_claim(conn, dst: str, claim: dict, anchor_id: str, user_id: str) -> str:
    review = [_jsonb(claim[c]) if c == "check_result" else claim[c] for c in _REVIEW]
    new = conn.execute(
        "INSERT INTO claims (project_id, anchor_id, kind, cite_keys, status, verdict, note, created_by,"
        " verified_at, " + ", ".join(_REVIEW) + ") VALUES (" + ", ".join(["%s"] * (9 + len(_REVIEW))) +
        ") RETURNING id",
        (dst, anchor_id, claim["kind"], claim["cite_keys"], claim["status"], _jsonb(claim["verdict"]),
         claim["note"], user_id, claim["verified_at"], *review),
    ).fetchone()
    conn.execute(
        "INSERT INTO claim_evidence (claim_id, paper_id, item_key, file_id, note, added_by)"
        " SELECT %s, paper_id, item_key, file_id, note, %s FROM claim_evidence WHERE claim_id = %s",
        (new["id"], user_id, claim["id"]),
    )
    return str(new["id"])


def _carry_fingerprints(conn, src: str, dst: str, copied: list[tuple[dict, str, str]]) -> None:
    """A review or check that matched the original's current fingerprint matches the copy's (whose
    source evidence names the copied sources); one that no longer matched keeps its stale value."""
    from ..writing import review

    for claim, new_id, anchor_id in copied:
        before = review.current_fingerprint(conn, src, claim)
        after = review.current_fingerprint(conn, dst, {"id": new_id, "anchor_id": anchor_id})
        if before == after or before is None:
            continue
        conn.execute(
            "UPDATE claims SET review_fingerprint = CASE WHEN review_fingerprint = %s THEN %s "
            "ELSE review_fingerprint END, check_fingerprint = CASE WHEN check_fingerprint = %s THEN %s "
            "ELSE check_fingerprint END WHERE id = %s", (before, after, before, after, new_id))


def _copy_claims(conn, src: str, dst: str, texts: dict[str, tuple[str, str]], user_id: str,
                 sources: Copied) -> dict[str, str]:
    """Original claim id → its copy's id (claims whose passage is gone are left out)."""
    from ..sources import copying as source_copying

    copied: list[tuple[dict, str, str]] = []
    for claim in _claim_rows(conn, src):
        anchor_id = _anchor_in_copy(conn, dst, claim, texts)
        if anchor_id is not None:
            copied.append((claim, _insert_claim(conn, dst, claim, anchor_id, user_id), anchor_id))
    claim_map = {str(c["id"]): new for c, new, _a in copied}
    source_copying.copy_evidence(conn, claim_map, sources)
    _carry_fingerprints(conn, src, dst, copied)
    return claim_map


def _jsonb(value):
    from psycopg.types.json import Jsonb

    return None if value is None else Jsonb(value)


def copy_project(conn, source_id: str, owner_id: str, title: str, actor) -> dict:
    """The new project's row (see the module doc for what is copied)."""
    from ..sources import copying as source_copying
    from ..writing import group_copying

    source = store.require_project(conn, source_id)
    project = store.insert_project(conn, title, owner_id)
    dst = str(project["id"])
    store.update_project(conn, dst, {"main_path": source["main_path"], "engine": source["engine"],
                                     "settings": dict(source["settings"] or {})})
    texts = _copy_files(conn, source_id, dst, actor)
    _copy_references(conn, source_id, dst, owner_id)
    sources = source_copying.copy_sources(conn, source_id, dst)
    claims = _copy_claims(conn, source_id, dst, texts, owner_id, sources)
    groups = group_copying.copy_groups(conn, source_id, dst, claims)
    log.info("project %s copied to %s (%d files, %d sources, %d claims, %d groups)", source_id, dst,
             len(texts), len(sources.sources), len(claims), groups)
    return store.require_project(conn, dst)
