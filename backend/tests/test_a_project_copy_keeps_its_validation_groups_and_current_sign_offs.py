"""Guard (ADR 2 §7, ``writing.group_copying``): a project copy keeps its validation groups (name,
description, order) with each copied claim in the copy of its group. A sign-off that is current in the
original stays ``signed`` in the copy, whose group fingerprint names other claim ids; one that already
shows ``changed`` stays ``changed``. The original's groups are untouched."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from test_projects_support import files_by_path, live_text, owner_with_project  # noqa: F401

SIGNED = "The signed sentence holds."
CHANGED = "The changed sentence holds."
LATE = "A late member joined after the sign-off."


def _ok(resp) -> dict:
    assert resp.status_code in (200, 201), resp.text
    return resp.json()


def _project(app):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    intro = files_by_path(owner, pid)["sections/introduction.tex"]["id"]
    text = owner.get(f"/api/projects/{pid}/files/{intro}/raw").text + f"\n{SIGNED}\n{CHANGED}\n{LATE}\n"
    _ok(owner.post(f"/api/projects/{pid}/files/upload", data={"path": "sections/introduction.tex"},
                   files={"file": ("introduction.tex", text.encode())}))
    _ok(owner.post(f"/api/projects/{pid}/sources/notes", json={"text": "It holds.\n", "name": "Lab"}))
    ids = {}
    for sentence in (SIGNED, CHANGED, LATE):
        start = text.index(sentence)
        ids[sentence] = _ok(owner.post(f"/api/projects/{pid}/claims", json={
            "file_id": intro, "start": start, "end": start + len(sentence),
            "evidence": [{"paper": "src:lab#L1"}]}))["id"]
        _ok(owner.put(f"/api/projects/{pid}/claims/{ids[sentence]}/review", json={"state": "verified"}))
    return owner, pid, ids


def _group(owner, pid: str, name: str, description: str, members: list[str], sign: bool) -> str:
    base = f"/api/projects/{pid}/validation-groups"
    gid = _ok(owner.post(base, json={"name": name, "description": description}))["id"]
    if members:
        _ok(owner.post(f"{base}/assign", json={"claims": members, "group_id": gid}))
    if sign:
        _ok(owner.put(f"{base}/{gid}/signoff", json={"note": f"{name} checked"}))
    return gid


def _groups(owner, pid: str) -> dict[str, dict]:
    return {g["name"]: g for g in _ok(owner.get(f"/api/projects/{pid}/validation-groups"))["groups"]}


def _members(owner, pid: str) -> dict[str, set[str]]:
    names = {g["id"]: name for name, g in _groups(owner, pid).items()}
    out: dict[str, set[str]] = {}
    for c in _ok(owner.get(f"/api/projects/{pid}/claims")):
        if c.get("group_id"):
            out.setdefault(names[c["group_id"]], set()).add(c["anchor"]["quote"])
    return out


def test_a_copy_keeps_groups_their_members_and_current_sign_offs(app, live_text):
    owner, pid, ids = _project(app)
    _group(owner, pid, "Signed", "All verified.", [ids[SIGNED]], sign=True)
    changed = _group(owner, pid, "Changed", "", [ids[CHANGED]], sign=True)
    _ok(owner.post(f"/api/projects/{pid}/validation-groups/assign",
                   json={"claims": [ids[LATE]], "group_id": changed}))  # a member joined after it
    _group(owner, pid, "Empty", "Nothing yet.", [], sign=False)
    before, before_members = _groups(owner, pid), _members(owner, pid)
    assert before["Signed"]["signoff"]["status"] == "signed"
    assert before["Changed"]["signoff"]["status"] == "changed"

    cid = _ok(owner.post(f"/api/projects/{pid}/copy", json={"title": "Copy"}))["id"]
    copy = _groups(owner, cid)
    assert list(copy) == list(before) == ["Signed", "Changed", "Empty"]
    for name, original in before.items():
        twin = copy[name]
        assert twin["id"] != original["id"]
        assert (twin["description"], twin["position"], twin["progress"]) == \
            (original["description"], original["position"], original["progress"]), name
        assert twin["signoff"] == original["signoff"], name  # status, note, who and when
    assert copy["Signed"]["signoff"]["status"] == "signed"
    assert _members(owner, cid) == before_members == {"Signed": {SIGNED}, "Changed": {CHANGED, LATE}}

    assert _groups(owner, pid) == before and _members(owner, pid) == before_members
