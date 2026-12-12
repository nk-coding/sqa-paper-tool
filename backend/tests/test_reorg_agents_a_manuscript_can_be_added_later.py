"""Guard (REORG §1): a project is created with a manuscript (template files) or "related work only"
(no files, template ignored); the API shows ``manuscript`` and ``description``. An editor adds a
manuscript later (template files plus ``sqa-refs.bib`` filled from the project's papers); turning it
off is refused once files exist (409 ``has_files``) — files are never deleted implicitly."""
# ruff: noqa: F811

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper, member
from test_projects_support import live_text  # noqa: F401


def test_related_work_only_projects_get_a_manuscript_later(app, live_text):
    owner, _ = signed_in(app)
    viewer_client, viewer = signed_in(app)
    made = owner.post("/api/projects", json={"title": "Survey", "template": "ieee", "manuscript": False,
                                             "description": "Papers on attention"})
    assert made.status_code == 201, made.text
    project = made.json()
    pid = project["id"]
    assert (project["manuscript"], project["description"]) == (False, "Papers on attention")
    assert owner.get(f"/api/projects/{pid}/files").json() == []
    listed = {p["id"]: p for p in owner.get("/api/projects").json()}
    assert listed[pid]["manuscript"] is False
    paper = held_paper(pid)

    member(owner, pid, viewer, "viewer")
    assert viewer_client.patch(f"/api/projects/{pid}", json={"manuscript": True}).status_code == 403
    added = owner.patch(f"/api/projects/{pid}", json={"manuscript": True, "template": "article"})
    assert added.status_code == 200, added.text
    assert added.json()["manuscript"] is True
    files = {f["path"]: f for f in owner.get(f"/api/projects/{pid}/files").json()}
    assert {"main.tex", "sqa-refs.bib"} <= set(files)
    bib = owner.get(f"/api/projects/{pid}/files/{files['sqa-refs.bib']['id']}/raw").text
    assert paper["title"] in bib  # filled from the project's papers right away

    off = owner.patch(f"/api/projects/{pid}", json={"manuscript": False})
    assert off.status_code == 409 and off.json()["code"] == "has_files"
    assert owner.get(f"/api/projects/{pid}").json()["manuscript"] is True


def test_a_new_project_has_a_manuscript_by_default_and_a_description_can_change(app, live_text):
    owner, _ = signed_in(app)
    project = owner.post("/api/projects", json={"title": "Paper"}).json()
    assert project["manuscript"] is True and project["description"] == ""
    patched = owner.patch(f"/api/projects/{project['id']}", json={"description": "Draft for ICSE"})
    assert patched.status_code == 200 and patched.json()["description"] == "Draft for ICSE"
    empty = owner.post("/api/projects", json={"title": "Nothing yet", "manuscript": False}).json()
    back = owner.patch(f"/api/projects/{empty['id']}", json={"manuscript": True})
    assert back.status_code == 200 and back.json()["manuscript"] is True
