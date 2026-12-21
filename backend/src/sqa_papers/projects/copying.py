"""Copy a project: a new project owned by the caller with the source's files and references.

What is copied (``POST /api/projects/{id}/copy``, owners of the source only, ADR 3 §7):

- every folder, text file (its current live text) and binary (same blob, no byte copy), generated
  files stay generated; main file, engine and settings;
- the project's papers as rows of the copy (ADR 3 §2: every paper row belongs to one project): each
  row is cloned with its metadata, aliases, file versions (same sha256) and their analysis
  (``sqa_copy_file_analysis``), linked with its confidential flag and note (source ``reuse``; a paper
  confidential in the original is ``confidential_locked`` in the copy: it cannot be un-flagged there),
  and the citation keys (``project_bib_keys``) point at the clones, so ``sqa-refs.bib`` and every
  ``\\cite`` keep working with the same keys;
- the project's sources (ADR 2) with all their versions, settings, confidential flags (locked like
  papers) and notes
  (``sources.copying``: blobs are shared by content hash, project-file sources point at the copied
  files, web sources keep their fetch facts but no queued fetch);
- the claims with their evidence (paper and source evidence, the latter on the copied sources) and the
  checker's last result. Paper evidence keeps its key, quote, locator and state: what a re-analysis
  lost in the original (``lost:<old key>``) is lost in the copy too, pinned to what it cited.
  Each claim's anchor is re-created by its quote in the copied file
  (prefix/suffix, then nearest position); claims whose passage is orphaned in the source are left out.
  A claim's fingerprint names source ids, which differ in the copy, so a check that matched the
  original's current fingerprint is carried over to the copy's. A review is **not** carried as
  current: the copy starts ``unverified`` and keeps "verified (or rejected) in the original by X on D"
  as ``review_original`` until someone reviews it in the copy;
- the validation groups with their order, each copied claim in the copy of its group
  (``writing.group_copying``); a sign-off is kept as ``signoff_original``, the copy starts unsigned.

Not copied: members (the caller becomes the only member, as owner), share links, comments,
suggestions, builds, git history and named versions, project chats, review, checker and sign-off
logs. The copy starts unarchived.
Guards: tests/test_projects_a_copy_has_the_files_but_not_the_people.py,
tests/test_a_project_copy_keeps_its_sources_and_the_source_evidence_of_its_claims.py,
tests/test_a_copy_keeps_lost_evidence_lost_with_the_quote_it_cited.py,
tests/test_a_project_copy_keeps_its_validation_groups_and_shows_sign_offs_as_from_the_original.py,
tests/test_un_flagging_confidential_is_confirmed_audited_and_locked_in_copies.py.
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


def _copy_references(conn, src: str, dst: str, user_id: str) -> dict[str, str]:
    """Clone every paper the source owns into the copy; returns source paper id → clone id. Papers
    confidential in the original stay confidential in the copy, locked (ADR 3 §7)."""
    paper_map = {str(r["id"]): str(conn.execute("SELECT sqa_clone_paper(%s, %s) AS id", (r["id"], dst))
                                    .fetchone()["id"])
                 for r in conn.execute("SELECT id FROM papers WHERE project_id = %s ORDER BY created_at, id",
                                       (src,)).fetchall()}
    old, new = list(paper_map), list(paper_map.values())
    conn.execute(
        "INSERT INTO project_papers (project_id, paper_id, added_by, source, confidential,"
        " confidential_locked, note, bibtex_key, entry) SELECT %s, m.new, %s, 'reuse', confidential,"
        " confidential, note, bibtex_key, entry FROM project_papers pp"
        " JOIN unnest(%s::uuid[], %s::uuid[]) AS m(old, new) ON m.old = pp.paper_id WHERE pp.project_id = %s",
        (dst, user_id, old, new, src),
    )
    conn.execute(
        "INSERT INTO project_bib_keys (project_id, key, paper_id, source, bib_path, match, pinned)"
        " SELECT %s, key, m.new, source, bib_path, match, pinned FROM project_bib_keys k"
        " LEFT JOIN unnest(%s::uuid[], %s::uuid[]) AS m(old, new) ON m.old = k.paper_id"
        " WHERE k.project_id = %s",
        (dst, old, new, src),
    )
    return paper_map


_REVIEW = ("review_state", "review_note", "reviewed_by", "reviewed_at")
_CHECK = ("check_result", "check_fingerprint", "checked_at")


def _claim_rows(conn, src: str) -> list[dict]:
    from .. import anchors

    anchors.resolve_many(conn, src)  # refresh quotes/contexts to the live text first
    return conn.execute(
        "SELECT c.id, c.anchor_id, c.kind, c.cite_keys, c.status, c.verdict, c.note, c.verified_at, "
        + ", ".join(f"c.{col}" for col in _REVIEW + _CHECK) +
        ", a.file_id, a.quote, a.prefix, a.suffix, a.pos_hint, a.state"
        " FROM claims c JOIN anchors a ON a.id = c.anchor_id WHERE c.project_id = %s AND c.deleted_at IS NULL"
        " ORDER BY c.created_at",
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


def _insert_claim(conn, dst: str, src: str, claim: dict, anchor_id: str, user_id: str,
                  paper_map: dict[str, str]) -> str:
    """The copy starts unverified; the original's review is kept as ``review_original`` (ADR 3 §7).
    Paper evidence points at the copy's clones (``paper_map``), file versions matched by number, and
    keeps its quote, locator and state (the clone has the same analysis, so what was lost stays lost)."""
    check = [_jsonb(claim[c]) if c == "check_result" else claim[c] for c in _CHECK]
    new = conn.execute(
        "INSERT INTO claims (project_id, anchor_id, kind, cite_keys, status, verdict, note, created_by,"
        " verified_at, review_original, " + ", ".join(_CHECK) + ") VALUES ("
        + ", ".join(["%s"] * (10 + len(_CHECK))) + ") RETURNING id",
        (dst, anchor_id, claim["kind"], claim["cite_keys"], claim["status"], _jsonb(claim["verdict"]),
         claim["note"], user_id, claim["verified_at"], _jsonb(_original_review(conn, src, claim)), *check),
    ).fetchone()
    conn.execute(
        "INSERT INTO claim_evidence (claim_id, paper_id, item_key, file_id, note, added_by, quote,"
        " locator, state)"
        " SELECT %s, m.new, e.item_key, nf.id, e.note, %s, e.quote, e.locator, e.state"
        " FROM claim_evidence e"
        " JOIN unnest(%s::uuid[], %s::uuid[]) AS m(old, new) ON m.old = e.paper_id"
        " LEFT JOIN paper_files of_ ON of_.id = e.file_id"
        " LEFT JOIN paper_files nf ON nf.paper_id = m.new AND nf.version = of_.version"
        " WHERE e.claim_id = %s",
        (new["id"], user_id, list(paper_map), list(paper_map.values()), claim["id"]),
    )
    return str(new["id"])


def _original_review(conn, src: str, claim: dict) -> dict | None:
    """``{state, note, by, at, project_id}`` of a reviewed original claim (None if unreviewed)."""
    if (claim["review_state"] or "unverified") == "unverified":
        return None
    return original(conn, src, claim["review_state"], claim["review_note"], claim["reviewed_by"],
                    claim["reviewed_at"])


def original(conn, src: str, state: str, note: str | None, user_id, at) -> dict:
    """What a copy keeps of a review or sign-off in the original: shown, never current."""
    by = None
    if user_id:
        row = conn.execute("SELECT id, username, display_name FROM users WHERE id = %s",
                           (user_id,)).fetchone()
        by = {"id": str(row["id"]), "username": row["username"], "display_name": row["display_name"]} \
            if row else None
    return {"state": state, "note": note or "", "by": by, "at": at.isoformat() if at else None,
            "project_id": str(src)}


def _carry_fingerprints(conn, src: str, dst: str, copied: list[tuple[dict, str, str]]) -> None:
    """A check that matched the original's current fingerprint matches the copy's (whose source
    evidence names the copied sources); one that no longer matched keeps its stale value. Reviews are
    not carried (the copy starts unverified)."""
    from ..writing import review

    for claim, new_id, anchor_id in copied:
        before = review.current_fingerprint(conn, src, claim)
        after = review.current_fingerprint(conn, dst, {"id": new_id, "anchor_id": anchor_id})
        if before == after or before is None:
            continue
        conn.execute(
            "UPDATE claims SET check_fingerprint = CASE WHEN check_fingerprint = %s THEN %s "
            "ELSE check_fingerprint END WHERE id = %s", (before, after, new_id))


def _copy_claims(conn, src: str, dst: str, texts: dict[str, tuple[str, str]], user_id: str,
                 sources: Copied, paper_map: dict[str, str]) -> dict[str, str]:
    """Original claim id → its copy's id (claims whose passage is gone are left out)."""
    from ..sources import copying as source_copying

    copied: list[tuple[dict, str, str]] = []
    for claim in _claim_rows(conn, src):
        anchor_id = _anchor_in_copy(conn, dst, claim, texts)
        if anchor_id is not None:
            new_id = _insert_claim(conn, dst, src, claim, anchor_id, user_id, paper_map)
            copied.append((claim, new_id, anchor_id))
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
    paper_map = _copy_references(conn, source_id, dst, owner_id)
    sources = source_copying.copy_sources(conn, source_id, dst)
    claims = _copy_claims(conn, source_id, dst, texts, owner_id, sources, paper_map)
    groups = group_copying.copy_groups(conn, source_id, dst, claims)
    log.info("project %s copied to %s (%d files, %d sources, %d claims, %d groups)", source_id, dst,
             len(texts), len(sources.sources), len(claims), groups)
    return store.require_project(conn, dst)
