"""Guard (ADR 3 §3, §7; ``projects.confidentiality``): un-flagging a confidential paper or source needs an
explicit ``confirm`` (409 ``confirm_required`` names what becomes visible); every flip, either way, is
written to ``audit_log`` and, as its own commit naming the paper or source either way (ADR 10), to the
project history, and the owner sees it under "Recent confidentiality changes". Only owners copy a
project; what was confidential in the original stays confidential in the copy, locked."""
# ruff: noqa: F811

from db_fixtures import add_member, app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper, project_of

from sqa_papers import db
from sqa_papers.gitrepo.jobs import snapshot_job

UNFLAG = {"confidential": False, "confirm": True}


def _ok(resp) -> dict:
    assert resp.status_code in (200, 201), resp.text
    return resp.json()


def _editor(app, owner, pid: str):
    editor, row = signed_in(app)
    add_member(owner, pid, row["id"], "editor")
    return editor, row


def _audit(pid: str) -> list[tuple]:
    with db.connection() as conn:
        rows = conn.execute("SELECT tool, paper_id, source_id, user_id, detail FROM audit_log"
                            " WHERE project_id = %s AND tool LIKE 'confidential:%%' ORDER BY id", (pid,))
        return [(r["tool"], str(r["paper_id"] or r["source_id"]), str(r["user_id"]),
                 r["detail"]["confidential"]) for r in rows]


def _run_history_jobs(pid: str) -> list[str]:
    """Run the queued history commits of the flips; returns their messages."""
    with db.connection() as conn:
        jobs = conn.execute("DELETE FROM jobs WHERE kind = 'git_snapshot' AND payload->>'project_id' = %s"
                            " RETURNING id, payload", (pid,)).fetchall()
    payloads = [j["payload"] for j in sorted(jobs, key=lambda j: j["id"])]
    for payload in payloads:
        assert payload["allow_empty"] is True and snapshot_job(payload)["sha"], payload
    return [p["message"] for p in payloads]


def test_an_editor_un_flags_a_paper_only_with_confirm_and_every_flip_is_audited(app):
    owner, _ = signed_in(app)
    pid = project_of(owner)
    editor, editor_row = _editor(app, owner, pid)
    paper = held_paper(pid, confidential=True)
    url = f"/api/projects/{pid}/papers/{paper['id']}"

    refused = editor.patch(url, json={"confidential": False})
    assert refused.status_code == 409 and refused.json()["code"] == "confirm_required"
    for exposed in ("share-link guests", "agent tokens (its PDF and full text"):
        assert exposed in refused.json()["detail"]
    assert _audit(pid) == []
    assert _ok(editor.patch(url, json=UNFLAG))["confidential"] is False
    assert _ok(editor.patch(url, json={"confidential": True}))["confidential"] is True  # no confirm needed
    assert _ok(editor.patch(url, json={"confidential": True, "note": "same flag"}))["note"] == "same flag"
    who = str(editor_row["id"])
    assert _audit(pid) == [("confidential:paper", str(paper["id"]), who, False),
                           ("confidential:paper", str(paper["id"]), who, True)]

    messages = _run_history_jobs(pid)
    assert len(messages) == 2 and all(paper["title"] in m for m in messages)
    assert "no longer confidential" in messages[0] and "marked confidential" in messages[1]
    history = [c["message"] for c in _ok(owner.get(f"/api/projects/{pid}/history"))]
    assert history[:2] == messages[::-1]

    changes = _ok(owner.get(f"/api/projects/{pid}/confidentiality-changes"))
    assert [(c["kind"], c["id"], c["confidential"], c["by"]["id"]) for c in changes] == [
        ("paper", str(paper["id"]), True, who), ("paper", str(paper["id"]), False, who)]
    assert changes[0]["label"] == paper["title"]
    assert editor.get(f"/api/projects/{pid}/confidentiality-changes").status_code == 403


def test_an_editor_un_flags_a_source_only_with_confirm_and_every_flip_is_audited(app):
    owner, _ = signed_in(app)
    pid = project_of(owner)
    editor, editor_row = _editor(app, owner, pid)
    source = _ok(owner.post(f"/api/projects/{pid}/sources/notes", json={"text": "Secret.\n", "name": "Lab"}))
    url = f"/api/projects/{pid}/sources/{source['key']}"
    assert _ok(editor.patch(url, json={"confidential": True}))["confidential"] is True
    refused = editor.patch(url, json={"confidential": False})
    assert refused.status_code == 409 and refused.json()["code"] == "confirm_required"
    assert _ok(editor.patch(url, json=UNFLAG))["confidential"] is False
    who = str(editor_row["id"])
    assert _audit(pid) == [("confidential:source", str(source["id"]), who, True),
                           ("confidential:source", str(source["id"]), who, False)]
    changes = _ok(owner.get(f"/api/projects/{pid}/confidentiality-changes"))
    assert [(c["kind"], c["confidential"]) for c in changes] == [("source", False), ("source", True)]
    assert source["key"] in changes[0]["label"]
    messages = _run_history_jobs(pid)
    assert all(source["key"] in m for m in messages)


def test_only_owners_copy_and_the_copy_keeps_confidential_papers_and_sources_locked(app):
    owner, _ = signed_in(app)
    pid = project_of(owner)
    editor, _ = _editor(app, owner, pid)
    secret, open_ = held_paper(pid, confidential=True), held_paper(pid)
    source = _ok(owner.post(f"/api/projects/{pid}/sources/notes", json={"text": "Secret.\n", "name": "Lab"}))
    _ok(owner.patch(f"/api/projects/{pid}/sources/{source['key']}", json={"confidential": True}))
    assert editor.post(f"/api/projects/{pid}/copy", json={"title": "Mine"}).status_code == 403

    cid = _ok(owner.post(f"/api/projects/{pid}/copy", json={"title": "Copy"}))["id"]
    papers = {p["ref"]: p for p in _ok(owner.get(f"/api/projects/{cid}/papers"))}  # the copy's own rows
    secret_copy, open_copy = papers[secret["ref"]], papers[open_["ref"]]
    assert secret_copy["confidential"] and secret_copy["confidential_locked"]
    assert not open_copy["confidential_locked"]
    locked = owner.patch(f"/api/projects/{cid}/papers/{secret_copy['id']}", json=UNFLAG)
    assert locked.status_code == 409 and locked.json()["code"] == "locked"
    copied = _ok(owner.get(f"/api/projects/{cid}/sources/{source['key']}"))
    assert copied["confidential"] and copied["confidential_locked"]
    locked = owner.patch(f"/api/projects/{cid}/sources/{source['key']}", json=UNFLAG)
    assert locked.status_code == 409 and locked.json()["code"] == "locked"
    # an open paper of the copy may still be flagged, and then un-flagged again: it was open in the original
    url = f"/api/projects/{cid}/papers/{open_copy['id']}"
    _ok(owner.patch(url, json={"confidential": True}))
    assert _ok(owner.patch(url, json=UNFLAG))["confidential"] is False
    assert _ok(owner.get(f"/api/projects/{cid}/confidentiality-changes"))[0]["id"] == open_copy["id"]
    # the original's people still decide there
    original = owner.patch(f"/api/projects/{pid}/papers/{secret['id']}", json=UNFLAG)
    assert original.status_code == 200 and original.json()["confidential"] is False
