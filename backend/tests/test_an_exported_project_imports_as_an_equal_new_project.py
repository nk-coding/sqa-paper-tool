"""Guard (ADR 8 §2): a project with every kind of row an archive carries, exported and imported into the
same instance, arrives as a new project whose rows equal the original's up to ids: files with their Yjs
history (anchors resolve to the same passages), comments, suggestions, claims with evidence and logs
(still verified), groups (still signed off), sources with versions, papers with their analysis, chats,
reports, builds with their PDF, named versions and the git history."""
# ruff: noqa: F811

from archive_support import CLAIMED, SIGNED, TEXT, export, import_, ok, rich_project, table_rows
from db_fixtures import app, temp_db  # noqa: F401
from test_projects_support import live_text  # noqa: F401

from sqa_papers import db


def _claims(client, pid: str) -> dict[str, tuple]:
    return {c["anchor"]["quote"]: (c["anchor"]["state"], c["review"]["status"], c["review"]["by"]["id"])
            for c in ok(client.get(f"/api/projects/{pid}/claims"))}


def test_an_exported_project_imports_as_an_equal_new_project(app, live_text, tmp_path):
    rich = rich_project(app)
    client, pid, user = rich["client"], rich["pid"], rich["user"]
    before = table_rows(pid)
    assert all(before.values()), [t for t, rows in before.items() if not rows]  # every kind of row exists

    report = import_(export(pid, user["id"], tmp_path), user["id"])
    new = report["project"]["id"]
    assert new != pid and report["trusted"] and report["trust"] == "signed" and report["same_instance"]
    assert report["dropped"] == {} and report["git"] and report["embeddings"] == "kept"
    assert table_rows(new) == before

    files = {f["path"]: f for f in ok(client.get(f"/api/projects/{new}/files"))}
    assert client.get(f"/api/projects/{new}/files/{files['main.tex']['id']}/raw").text == TEXT
    assert _claims(client, new) == _claims(client, pid) == {
        CLAIMED: ("ok", "verified", str(user["id"])), SIGNED: ("ok", "verified", str(user["id"]))}
    group = ok(client.get(f"/api/projects/{new}/validation-groups"))["groups"][0]
    assert (group["name"], group["signoff"]["status"]) == ("Core", "signed")
    old_project, project = ok(client.get(f"/api/projects/{pid}")), ok(client.get(f"/api/projects/{new}"))
    assert project["git_head"] == old_project["git_head"] and project["role"] == "owner"
    versions = ok(client.get(f"/api/projects/{new}/versions"))
    assert [v["label"] for v in versions] == ["Submitted"]
    builds = ok(client.get(f"/api/projects/{new}/builds"))
    pdf = client.get(f"/api/projects/{new}/builds/{builds[0]['number']}/output.pdf")
    assert pdf.content == b"%PDF build 1"
    with db.connection() as conn:
        audit = conn.execute("SELECT tool, project_id, detail FROM audit_log WHERE tool LIKE 'project.%%'"
                             " AND project_id IN (%s, %s) ORDER BY id", (pid, new)).fetchall()
    assert [(a["tool"], str(a["project_id"])) for a in audit] == [("project.export", pid),
                                                                  ("project.import", new)]
    assert audit[0]["detail"]["confidential_papers"] == 1 and audit[0]["detail"]["confidential_sources"] == 1


def test_importing_the_same_archive_twice_gives_two_independent_projects(app, live_text, tmp_path):
    rich = rich_project(app)
    path = export(rich["pid"], rich["user"]["id"], tmp_path)
    first, second = (import_(path, rich["user"]["id"])["project"] for _ in range(2))
    assert first["id"] != second["id"] and first["slug"] != second["slug"]
    assert table_rows(first["id"]) == table_rows(second["id"])
