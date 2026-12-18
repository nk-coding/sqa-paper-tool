"""Guard (ADR 8 §2, ADR 3): an id the archive does not explain goes nowhere. A crafted archive that names
another project's paper or a user it does not list gets NULL there, loses the row when the reference is
required, and an unknown id inside JSON becomes null (whole) or the nil id (inside a longer string), even
when an admin imports it (people matched as members). Token and share-link references never travel."""
# ruff: noqa: F811

import json
import uuid

from archive_support import chain, edit_rows, export, import_, rewritten, rich_project
from db_fixtures import app, ready_paper, signed_in, temp_db  # noqa: F401
from reorg_agents_support import hold
from test_projects_support import live_text  # noqa: F401

from sqa_papers import db
from sqa_papers.projects.archive.idmap import NIL


def _victim(app) -> tuple[dict, dict]:
    _client, user = signed_in(app)
    with db.connection() as conn:
        pid = conn.execute("INSERT INTO projects (slug, title, owner_id) VALUES (%s, 'Other', %s)"
                           " RETURNING id", (f"o-{uuid.uuid4().hex[:8]}", user["id"])).fetchone()["id"]
    paper = ready_paper()
    hold(pid, paper["id"], confidential=True)
    return user, paper


def _point_elsewhere(paper: str, user: str):
    def chat(row):
        return {**row, "paper_ids": [paper]}

    def message(row):
        return {**row, "message": {"paper": paper, "said": f"see {paper}#s:1"}}
    return chain(
        edit_rows("project_bib_keys", lambda r: {**r, "paper_id": paper}),
        edit_rows("claim_evidence", lambda r: {**r, "paper_id": paper}),
        edit_rows("chat_sources", lambda r: {**r, "paper_id": paper}),
        edit_rows("chats", chat), edit_rows("chat_messages", message),
        edit_rows("reports", lambda r: {**r, "shared_with": [user], "owner_id": user}),
        edit_rows("comments", lambda r: {**r, "author_id": user, "guest_name": None}),
        edit_rows("comment_threads", lambda r: {**r, "token_id": str(uuid.uuid4())}),
        edit_rows("ydoc_updates", lambda r: {**r, "share_link_id": str(uuid.uuid4())}))


def test_an_archive_can_never_point_at_another_projects_rows_or_people(app, live_text, tmp_path):
    rich = rich_project(app)
    victim, paper = _victim(app)
    crafted = rewritten(export(rich["pid"], rich["user"]["id"], tmp_path), tmp_path / "crafted.zip",
                        _point_elsewhere(str(paper["id"]), str(victim["id"])))
    _importer, importer = signed_in(app)
    report = import_(crafted, importer["id"], admin=True)
    new = report["project"]["id"]
    assert report["dropped"] == {"claim_evidence": 1}
    q = {"p": new}
    with db.connection() as conn:
        def one(sql):
            return conn.execute(sql, q).fetchall()
        keys = one("SELECT paper_id FROM project_bib_keys WHERE project_id = %(p)s")
        assert {r["paper_id"] for r in keys} == {None}
        assert one("SELECT c.paper_id FROM chat_sources c JOIN chats h ON h.id = c.chat_id"
                   " WHERE h.project_id = %(p)s") == [{"paper_id": None}]
        assert one("SELECT paper_ids FROM chats WHERE project_id = %(p)s") == [{"paper_ids": []}]
        messages = one("SELECT m.message FROM chat_messages m JOIN chats h ON h.id = m.chat_id"
                       " WHERE h.project_id = %(p)s")
        assert {json.dumps(m["message"], sort_keys=True) for m in messages} == \
            {json.dumps({"paper": None, "said": f"see {NIL}#s:1"}, sort_keys=True)}
        reports = one("SELECT owner_id, shared_with FROM reports WHERE project_id = %(p)s")
        assert reports == [{"owner_id": uuid.UUID(str(importer["id"])), "shared_with": []}]
        authors = one("SELECT c.author_id FROM comments c JOIN comment_threads t ON t.id = c.thread_id"
                      " WHERE t.project_id = %(p)s")
        assert {a["author_id"] for a in authors} == {None}
        assert one("SELECT 1 FROM comment_threads WHERE project_id = %(p)s AND token_id IS NOT NULL") == []
        assert one("SELECT 1 FROM ydoc_updates u JOIN project_files f ON f.id = u.file_id"
                   " WHERE f.project_id = %(p)s AND u.share_link_id IS NOT NULL") == []
        members = one("SELECT user_id FROM project_members WHERE project_id = %(p)s")
        assert {str(m["user_id"]) for m in members} == {str(importer["id"]), str(rich["user"]["id"])}
        held = conn.execute("SELECT project_id FROM project_papers WHERE paper_id = %s",
                            (paper["id"],)).fetchall()
    assert len(held) == 1 and str(held[0]["project_id"]) != new
