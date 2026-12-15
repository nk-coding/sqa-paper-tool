"""Guard: evidence notes are internal. The project agent (and members) may write anything into them —
quotes of confidential or uncapped paper text included — so agent tokens and share-link guests never
get them: not in the REST claim views, not through ``list_project_claims``, not in the git sidecar
``.sqa/claims.json``. Importing the sidecar (which carries empty notes) keeps the stored notes.
Evidence must name a paper of the claim's own project (confidential ones: not for share-link guests)."""
# ruff: noqa: F811

import json
import uuid

import pytest
from db_fixtures import clone_paper, ready_paper, temp_db  # noqa: F401
from reorg_agents_support import hold
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.access.common import AccessError
from sqa_papers.auth import users
from sqa_papers.chat import scope as S
from sqa_papers.chat import sources
from sqa_papers.chat.project_tools import tool_names
from sqa_papers.chat.tools import ToolContext, dispatch
from sqa_papers.writing import claims, sidecar
from sqa_papers.writing.project import Who

TEXT = "Attention sentence 1 is what we build on.\n"
NOTE = "Agent: the confidential appendix says 'Attention sentence 1 xxxxxxxx'."


def _setup(fakes):
    owner = users.create_user(f"n{uuid.uuid4().hex[:8]}", "password123")
    pid = make_project(owner)
    fid = add_file(fakes, pid, "main.tex", TEXT)
    paper = ready_paper()
    hold(pid, paper["id"])
    who = Who(project_id=pid, role="owner", user_id=str(owner["id"]))
    with db.connection() as conn:
        claim = claims.create(conn, who, file_id=fid, start=0, end=len(TEXT) - 1)
    ctx = ToolContext(scope=S.Scope("project", [paper]), chat_id=None, owner_id=str(owner["id"]), lang="en",
                      reg=sources.new(), project_id=pid, manuscript=True)
    res = dispatch(ctx, "attach_evidence", {"claim": str(claim["id"]), "paper": "P1", "item_key": "s:1",
                                            "note": NOTE}, tool_names(True))
    assert res.ok, res.text
    return who, pid, paper, str(claim["id"])


def test_agent_notes_stay_internal(temp_db, fakes):
    who, pid, _paper, cid = _setup(fakes)
    with db.connection() as conn:
        member_view = claims.list_claims(conn, pid)
        external_view = claims.list_claims(conn, pid, external=True)
        exported = json.loads(sidecar.export_claims(conn, pid))
    assert member_view[0]["evidence"][0]["note"] == NOTE
    assert external_view[0]["evidence"][0]["note"] == ""
    assert NOTE not in json.dumps(external_view) and NOTE not in json.dumps(exported)
    assert exported["claims"][0]["evidence"][0]["note"] == ""

    with db.connection() as conn:  # a push of the exported file (empty notes) keeps the stored note
        sidecar.import_claims(conn, pid, json.dumps(exported).encode(), external=True)
        assert claims.list_claims(conn, pid)[0]["evidence"][0]["note"] == NOTE
        exported["claims"][0]["evidence"][0]["note"] = "written in git"
        sidecar.import_claims(conn, pid, json.dumps(exported).encode(), external=True)
        assert claims.list_claims(conn, pid)[0]["evidence"][0]["note"] == "written in git"


def test_evidence_must_be_a_paper_of_the_claims_project(temp_db, fakes):
    who, pid, _paper, cid = _setup(fakes)
    stranger_paper = ready_paper()  # in the store, but not in this project
    other = make_project(users.create_user(f"o{uuid.uuid4().hex[:8]}", "password123"))
    hold(other, stranger_paper["id"])
    with db.connection() as conn, pytest.raises(AccessError) as err:
        claims.add_evidence(conn, who, cid, stranger_paper["ref"], "s:1")
    assert err.value.status == 404
    hold(pid, clone_paper(stranger_paper["id"], pid)["id"], confidential=True)  # the project's own row
    guest = Who(project_id=pid, role="editor", user_id=None, share_link_id=str(uuid.uuid4()), origin="guest")
    with db.connection() as conn, pytest.raises(AccessError):
        claims.add_evidence(conn, guest, cid, stranger_paper["ref"], "s:1")
    with db.connection() as conn:
        assert claims.add_evidence(conn, who, cid, stranger_paper["ref"], "s:1")["item_key"] == "s:1"
