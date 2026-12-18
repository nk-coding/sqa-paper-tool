"""Guard (ADR 8 §5): people are matched in every archive, but only a trusted one (its signature verifies
here, or an admin imports it) makes them members with their old roles and keeps their rows in their name.
An archive this instance cannot vouch for invites them instead (an owner as editor), and what they wrote
is the importer's row with their name kept as text: a comment's ``guest_name``, a review or sign-off as
``review_original`` / ``signoff_original``, never current. The importer always owns the new project."""
# ruff: noqa: F811

from archive_support import SIGNED, export, import_, ok, rewritten, rich_project
from db_fixtures import add_member, app, signed_in, temp_db  # noqa: F401
from test_projects_support import live_text  # noqa: F401

from sqa_papers import db


def _members(pid: str) -> dict[str, str]:
    with db.connection() as conn:
        rows = conn.execute("SELECT user_id, role FROM project_members WHERE project_id = %s",
                            (pid,)).fetchall()
        invited = conn.execute("SELECT invitee_id, role FROM project_invitations WHERE project_id = %s",
                               (pid,)).fetchall()
    members = {str(r["user_id"]): r["role"] for r in rows}
    return members | {f"invited:{r['invitee_id']}": r["role"] for r in invited}


def _setup(app, tmp_path):
    rich = rich_project(app)
    editor_client, editor = signed_in(app)
    add_member(rich["client"], rich["pid"], editor["id"], "editor")
    ok(editor_client.post(f"/api/projects/{rich['pid']}/threads/{rich['thread']}/comments",
                          json={"body": "From the editor."}))
    path = export(rich["pid"], rich["user"]["id"], tmp_path)
    return rich, editor, path


def test_an_unsigned_archive_invites_matched_people_and_keeps_only_their_names(app, live_text, tmp_path):
    rich, editor, path = _setup(app, tmp_path)
    owner = rich["user"]
    unsigned = rewritten(path, tmp_path / "unsigned.zip", lambda _name, data: data)
    importer_client, importer = signed_in(app)
    report = import_(unsigned, importer["id"])
    new = report["project"]["id"]
    assert (report["trusted"], report["trust"]) == (False, "unsigned")
    assert _members(new) == {str(importer["id"]): "owner", f"invited:{owner['id']}": "editor",
                             f"invited:{editor['id']}": "editor"}
    assert {p["username"] for p in report["invited"]} == {owner["username"], editor["username"]}
    assert {p["username"] for p in report["by_name"]} == {owner["username"], editor["username"]}
    threads = ok(importer_client.get(f"/api/projects/{new}/threads"))
    with db.connection() as conn:
        comments = conn.execute("SELECT c.author_id, c.guest_name FROM comments c JOIN comment_threads t"
                                " ON t.id = c.thread_id WHERE t.project_id = %s", (new,)).fetchall()
    assert len(threads) == 1 and {c["author_id"] for c in comments} == {None}
    assert sorted(c["guest_name"] for c in comments) == sorted(
        [owner["display_name"] or owner["username"]] * 2 + [editor["display_name"] or editor["username"]])
    for claim in ok(importer_client.get(f"/api/projects/{new}/claims")):
        review = claim["review"]
        assert (review["state"], review["by"]) == ("unverified", None)
        original = review["original"]
        assert (original["state"], original["by"]["username"]) == ("verified", owner["username"])
    group = ok(importer_client.get(f"/api/projects/{new}/validation-groups"))["groups"][0]
    assert group["signoff"]["status"] == "none"
    assert group["signoff"]["original"]["by"]["username"] == owner["username"]


def test_a_signed_archive_restores_members_with_their_roles_and_names_their_rows(app, live_text, tmp_path):
    rich, editor, path = _setup(app, tmp_path)
    owner = rich["user"]
    importer_client, importer = signed_in(app)
    report = import_(path, importer["id"])
    new = report["project"]["id"]
    assert (report["trusted"], report["trust"]) == (True, "signed") and report["invited"] == []
    assert _members(new) == {str(importer["id"]): "owner", str(owner["id"]): "owner",
                             str(editor["id"]): "editor"}
    listed = ok(importer_client.get(f"/api/projects/{new}/claims"))
    claims = {c["anchor"]["quote"]: c["review"] for c in listed}
    assert (claims[SIGNED]["status"], claims[SIGNED]["by"]["id"]) == ("verified", str(owner["id"]))


def test_an_altered_archive_no_longer_verifies(app, live_text, tmp_path):
    rich, _editor, path = _setup(app, tmp_path)

    def retitle(name: str, data: bytes) -> bytes:
        if name != "tables/projects.jsonl":
            return data
        return data.replace(b"Archive survey", b"Archive survey!")
    altered = rewritten(path, tmp_path / "altered.zip", retitle, keep_signature=True)
    _client, importer = signed_in(app)
    report = import_(altered, importer["id"])
    assert (report["trusted"], report["trust"]) == (False, "not_verified")
    assert report["project"]["title"] == "Archive survey!"
