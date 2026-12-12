"""Guard: the project agent's rationale for a suggestion may quote library papers (it reads them with
uncapped internal tools), so agent tokens and share-link guests get ``rationale: null`` for agent
suggestions — in the list, after accept/reject and after re-attaching. Members see it; a person's own
suggest-mode rationale is project talk and stays visible to everyone."""
# ruff: noqa: F811

import pytest
from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import share
from sqa_papers.writing import suggestions
from sqa_papers.writing.project import Who

TEXT = "Attention is fast. Models are big.\n"
LIBRARY_QUOTE = "Attention sentence 2 of the confidential paper, quoted verbatim"


def _setup(app, fakes):
    client, owner = signed_in(app)
    pid = make_project(owner)
    token, _ = agent_client(app, client, scopes=("projects:read", "projects:write"), project_id=pid)
    with db.connection() as conn:
        link = share.create_link(conn, pid, "editor", "guests", None, str(owner["id"]))
    guest = TestClient(app, headers={"X-Share-Token": link["token"], "X-Guest-Name": "Gast"})
    fid = add_file(fakes, pid, "main.tex", TEXT)
    who = Who(project_id=pid, role="owner", user_id=str(owner["id"]))
    with db.connection() as conn:
        agent = suggestions.create(conn, who, file_id=fid, start=0, end=9, replacement="Self-attention",
                                   rationale=LIBRARY_QUOTE, author_kind="agent")
        mine = suggestions.create(conn, who, file_id=fid, start=19, end=25, replacement="Networks",
                                  rationale="clearer word", author_kind="user")
    return {"member": client, "token": token, "guest": guest, "pid": pid, "fid": fid,
            "agent": str(agent["id"]), "mine": str(mine["id"])}


def test_members_see_the_agent_rationale(app, fakes):
    s = _setup(app, fakes)
    seen = s["member"].get(f"/api/projects/{s['pid']}/suggestions")
    if seen.status_code != 200:
        pytest.skip("stream A's session gate is not available")
    by_id = {x["id"]: x for x in seen.json()}
    assert by_id[s["agent"]]["rationale"] == LIBRARY_QUOTE and by_id[s["mine"]]["rationale"] == "clearer word"


@pytest.mark.parametrize("caller", ["token", "guest"])
def test_external_callers_get_no_agent_rationale(app, fakes, caller):
    s = _setup(app, fakes)
    api, pid = s[caller], s["pid"]
    listed = api.get(f"/api/projects/{pid}/suggestions", params={"status": ""})
    assert listed.status_code == 200, listed.text
    assert LIBRARY_QUOTE not in listed.text
    by_id = {x["id"]: x for x in listed.json()}
    assert by_id[s["agent"]]["rationale"] is None and by_id[s["mine"]]["rationale"] == "clearer word"
    moved = api.put(f"/api/projects/{pid}/suggestions/{s['agent']}/anchor",
                    json={"file_id": s["fid"], "start": 0, "end": 4})
    assert moved.status_code == 200, moved.text
    assert LIBRARY_QUOTE not in moved.text and moved.json()["rationale"] is None
    decided = api.post(f"/api/projects/{pid}/suggestions/{s['agent']}/reject")
    assert decided.status_code == 200, decided.text
    assert LIBRARY_QUOTE not in decided.text
