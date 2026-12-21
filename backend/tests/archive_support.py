"""Helpers for the project archive guards (ADR 8; no tests here): a project with every kind of row, the
export and import around it, and its rows as an import must reproduce them (ids and keys left out)."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from db_fixtures import signed_in
from psycopg.types.json import Jsonb
from reorg_agents_support import held_paper
from verify_support import put_review, put_signoff

from sqa_papers import blobs, db
from sqa_papers.projects.archive.catalogue import describe
from sqa_papers.projects.archive.export import export_project
from sqa_papers.projects.archive.idmap import UUID_RE
from sqa_papers.projects.archive.importing import import_archive
from sqa_papers.projects.archive.tables import TABLES
from sqa_papers.writing import refs
from sqa_papers.ydocs import store as ydoc_store

CLAIMED = "Attention sentence 2 is what prior work reported \\cite{k2}."
SIGNED = "The tool checks every claim."
TEXT = ("\\documentclass{article}\n\\begin{document}\n" + CLAIMED + "\n" + SIGNED
        + "\nWe build a new tool.\n\\end{document}\n")


def ok(resp) -> dict:
    assert resp.status_code in (200, 201, 202), resp.text
    return resp.json() if resp.content else {}


def _real_blob(table: str, column: str, row_id, data: bytes) -> str:
    sha = blobs.put(data)
    with db.connection() as conn:
        conn.execute(f"UPDATE {table} SET {column} = %s WHERE id = %s", (sha, row_id))
    return sha


def _papers(pid: str, user_id: str) -> dict:
    """An open paper cited as k2 and a confidential, locked one; real PDF blobs, a vector per chunk."""
    open_paper = held_paper(pid)
    secret = held_paper(pid, confidential=True)
    for paper in (open_paper, secret):
        _real_blob("paper_files", "sha256", paper["current_file_id"], f"%PDF {paper['id']}".encode())
    with db.connection() as conn:
        refs.add(conn, pid, user_id=user_id, paper_id=str(open_paper["id"]), key="k2")
        conn.execute("UPDATE project_papers SET confidential_locked = true, note = 'from a copy'"
                     " WHERE paper_id = %s", (secret["id"],))
        items = conn.execute("SELECT id FROM items WHERE file_id = %s ORDER BY ordinal LIMIT 3",
                             (open_paper["current_file_id"],)).fetchall()
        conn.execute("INSERT INTO item_links (src_id, dst_id, kind) VALUES (%s, %s, 'in_section')",
                     (items[1]["id"], items[0]["id"]))
        conn.execute("UPDATE items SET parent_id = %s WHERE id = %s", (items[0]["id"], items[2]["id"]))
        conn.execute("INSERT INTO item_citations (file_id, sentence_id, ref_id, marker, start_offset, "
                     "end_offset, locator) VALUES (%s, %s, %s, '[1]', 0, 3, '{\"page\": 1, \"rects\": []}')",
                     (open_paper["current_file_id"], items[1]["id"], items[2]["id"]))
        conn.execute("UPDATE chunks SET embedding = '[0.25, 0.5, 0.75]' WHERE paper_id = %s",
                     (open_paper["id"],))
    return {"open": open_paper, "secret": secret}


def _writing(client, pid: str, cited: str) -> dict:
    """The manuscript with Yjs history, a binary file, a source note, a claim verified and signed off
    in a group, a comment thread with a reply, a suggestion."""
    ok(client.put(f"/api/projects/{pid}/review-rule", json={"review_rule": "relaxed"}))
    ok(client.post(f"/api/projects/{pid}/files/upload", data={"path": "main.tex"},
                   files={"file": ("main.tex", TEXT.encode())}))
    ok(client.post(f"/api/projects/{pid}/files/upload", data={"path": "figures/plot.png"},
                   files={"file": ("plot.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)}))
    main = next(f for f in ok(client.get(f"/api/projects/{pid}/files")) if f["path"] == "main.tex")["id"]
    ok(client.post(f"/api/projects/{pid}/sources/notes", json={"text": "It holds.\n", "name": "Lab"}))
    claims = {}
    for sentence, evidence in ((CLAIMED, [{"paper": f"{cited}#s:2"}]), (SIGNED, [{"paper": "src:lab#L1"}])):
        start = TEXT.index(sentence)
        claims[sentence] = ok(client.post(f"/api/projects/{pid}/claims", json={
            "file_id": main, "start": start, "end": start + len(sentence), "evidence": evidence}))["id"]
        ok(put_review(client, pid, claims[sentence]))
    groups = f"/api/projects/{pid}/validation-groups"
    gid = ok(client.post(groups, json={"name": "Core", "description": "The tool's claims."}))["id"]
    ok(client.post(f"{groups}/assign", json={"claims": [claims[SIGNED]], "group_id": gid}))
    ok(put_signoff(client, groups, gid, "checked"))
    start = TEXT.index("We build")
    thread = ok(client.post(f"/api/projects/{pid}/threads",
                            json={"file_id": main, "start": start, "end": start + 8, "body": "Which tool?"}))
    ok(client.post(f"/api/projects/{pid}/threads/{thread['id']}/comments", json={"body": "This one."}))
    ok(client.post(f"/api/projects/{pid}/suggestions", json={
        "file_id": main, "start": start, "end": start + 8, "replacement": "We made"}))
    with db.connection() as conn:
        ydoc_store.compact(conn, main)  # main.tex as a snapshot, the template's other files as updates
    ok(client.post(f"/api/projects/{pid}/git/snapshot"))
    ok(client.post(f"/api/projects/{pid}/versions", json={"label": "Submitted"}))
    return {"main": main, "claims": claims, "group": gid, "thread": thread["id"]}


def _side_rows(pid: str, user_id: str, papers: dict, writing: dict) -> None:
    """Rows without a handy route here: a chat with a turn, messages and sources, a report shared with the
    owner, a build with its PDF, a build target, a git push, a needs-evidence mark, a mention, an editor,
    a passage a quote search proposed for a claim (ADR 12 §6)."""
    paper = str(papers["open"]["id"])
    with db.connection() as conn:
        chat = conn.execute("INSERT INTO chats (owner_id, project_id, title, paper_ids) VALUES (%s, %s,"
                            " 'Ask', %s) RETURNING id", (user_id, pid, [paper])).fetchone()["id"]
        turn = conn.execute("INSERT INTO chat_turns (chat_id, seq, user_text, answer, status) VALUES"
                            " (%s, 1, 'What?', 'This.', 'done') RETURNING id", (chat,)).fetchone()["id"]
        for seq, role in ((1, "user"), (2, "assistant")):
            conn.execute("INSERT INTO chat_messages (chat_id, turn_id, seq, message) VALUES (%s, %s, %s, %s)",
                         (chat, turn, seq, Jsonb({"role": role, "content": f"paper {paper} said so"})))
        conn.execute("INSERT INTO chat_sources (chat_id, no, address, paper_id, item_key, data) VALUES"
                     " (%s, 1, 'x#s:1', %s, 's:1', %s)", (chat, paper, Jsonb({"paper_id": paper})))
        conn.execute("INSERT INTO reports (owner_id, chat_id, title, markdown, sources, shared_with,"
                     " project_id) VALUES (%s, %s, 'Report', '# R', %s, %s, %s)",
                     (user_id, chat, Jsonb([{"paper_id": paper}]), [user_id], pid))
        build = conn.execute("INSERT INTO project_builds (project_id, number, status, engine, main_path,"
                             " started_by, counts) VALUES (%s, 1, 'success', 'pdflatex', 'main.tex', %s,"
                             " '{\"pages\": 1}') RETURNING id", (pid, user_id)).fetchone()["id"]
        conn.execute("INSERT INTO project_build_targets (project_id, main_path) VALUES (%s, 'main.tex')",
                     (pid,))
        conn.execute("INSERT INTO git_pushes (project_id, old_sha, new_sha, user_id)"
                     " VALUES (%s, NULL, %s, %s)", (pid, "a" * 40, user_id))
        anchor = conn.execute("SELECT anchor_id FROM claims WHERE id = %s",
                              (writing["claims"][CLAIMED],)).fetchone()["anchor_id"]
        conn.execute("INSERT INTO written_statements (project_id, anchor_id, written_via, user_id, note)"
                     " VALUES (%s, %s, 'user', %s, 'Which study?')", (pid, anchor, user_id))
        comment = conn.execute("SELECT id FROM comments WHERE thread_id = %s ORDER BY created_at LIMIT 1",
                               (writing["thread"],)).fetchone()["id"]
        conn.execute("INSERT INTO comment_mentions (comment_id, user_id) VALUES (%s, %s)", (comment, user_id))
        conn.execute("INSERT INTO file_editors (file_id, user_id, last_at) VALUES (%s, %s, now())"
                     " ON CONFLICT DO NOTHING", (writing["main"], user_id))
        conn.execute("INSERT INTO evidence_proposals (claim_id, paper_id, item_key, score, reason,"
                     " cited_from) VALUES (%s, %s, 's:3', 0.5, 'States it.', 'x#s:1')",
                     (writing["claims"][CLAIMED], paper))
        version = conn.execute("SELECT v.id FROM source_versions v JOIN sources s ON s.id = v.source_id"
                               " WHERE s.project_id = %s LIMIT 1", (pid,)).fetchone()["id"]
        conn.execute("INSERT INTO source_vision (version_id, model, description)"
                     " VALUES (%s, 'vlm', 'A note')", (version,))
        conn.execute("UPDATE sources SET confidential = true WHERE project_id = %s", (pid,))
    _real_blob("project_builds", "pdf_sha256", build, b"%PDF build 1")


def rich_project(app) -> dict:
    """A project with every kind of row an archive carries; returns client, user and ids."""
    client, user = signed_in(app)
    made = ok(client.post("/api/projects", json={"title": "Archive survey", "template": "article"}))
    pid = made["id"]
    papers = _papers(pid, str(user["id"]))
    writing = _writing(client, pid, papers["open"]["ref"])
    _side_rows(pid, str(user["id"]), papers, writing)
    return {"client": client, "user": user, "pid": pid, "papers": papers, **writing}


def export(pid: str, user_id, folder: Path) -> Path:
    target = folder / f"{uuid.uuid4().hex}.sqaproj.zip"
    export_project(pid, str(user_id), target)
    return target


def import_(path: Path, user_id, admin: bool = False) -> dict:
    return import_archive(path, str(user_id), admin=admin)


# ── comparing ─────────────────────────────────────────────────────────────────────────────────────

def _ids_out(value):
    if isinstance(value, str):
        return UUID_RE.sub("<id>", value)
    if isinstance(value, list):
        return [_ids_out(v) for v in value]
    if isinstance(value, dict):
        return {_ids_out(k): _ids_out(v) for k, v in value.items()}
    return value


def _compared(conn, table: str) -> list[str]:
    """Columns that must survive an import as they were: no keys, no references other than people, no
    fingerprints (hashes over ids)."""
    info = describe(conn, table)
    skip = set(info.pk) | {c for c, ref in info.fks.items() if ref != "users"}
    return [c for c in info.stored if c not in skip and info.columns[c].udt not in ("int8", "_int8")
            and "fingerprint" not in c and not (info.columns[c].udt in ("uuid", "_uuid")
                                                and info.fks.get(c) != "users")]


def table_rows(pid: str) -> dict[str, list[str]]:
    """table → its rows of the project (compared columns, ids masked) as sorted JSON strings."""
    out = {}
    with db.connection() as conn:
        for spec in TABLES:
            cols = _compared(conn, spec.name)
            rows = conn.execute(f"SELECT row_to_json(x) AS j FROM (SELECT {', '.join('t.' + c for c in cols)}"
                                f" FROM {spec.name} t WHERE {spec.where}) x", {"p": pid}).fetchall()
            out[spec.name] = sorted(json.dumps(_ids_out(r["j"]), sort_keys=True) for r in rows)
    return out


def rewritten(src: Path, dst: Path, edit, keep_signature: bool = False) -> Path:
    """A copy of the archive with ``edit(name, bytes) → bytes | None`` applied to every entry (None drops
    it); the signature goes unless ``keep_signature`` (then it no longer verifies, unless nothing changed)."""
    import zipfile

    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            if info.filename == "signature" and not keep_signature:
                continue
            data = edit(info.filename, zin.read(info))
            if data is not None:
                zout.writestr(info.filename, data)
    return dst


def edit_rows(table: str, change):
    """An ``edit`` for ``rewritten`` that applies ``change(row) → row`` to every row of ``table``."""
    def edit(name: str, data: bytes) -> bytes:
        if name != f"tables/{table}.jsonl":
            return data
        rows = [change(json.loads(line)) for line in data.decode().splitlines() if line.strip()]
        return ("\n".join(json.dumps(r) for r in rows) + "\n").encode()
    return edit


def chain(*edits):
    def edit(name: str, data: bytes):
        for one in edits:
            if data is None:
                return None
            data = one(name, data)
        return data
    return edit
