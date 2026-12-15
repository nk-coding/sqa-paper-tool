"""Guard (ADR 2 §7, ADR 3 §7, ``writing.group_copying``): a project copy keeps its validation groups
(name, description, order) with each copied claim in the copy of its group. No sign-off and no review is
current in the copy: its groups start unsigned and its claims unverified, each showing who signed off or
verified in the original and when (``original``) until someone does it again in the copy. The
original's groups are untouched."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from test_projects_support import files_by_path, live_text, owner_with_project  # noqa: F401
from verify_support import put_review, put_signoff

SIGNED = "The signed sentence holds."
CHANGED = "The changed sentence holds."
LATE = "A late member joined after the sign-off."


def _ok(resp) -> dict:
    assert resp.status_code in (200, 201), resp.text
    return resp.json()


def _project(app):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    _ok(owner.put(f"/api/projects/{pid}/review-rule", json={"review_rule": "relaxed"}))  # one person signs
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
        _ok(put_review(owner, pid, ids[sentence]))
    return owner, pid, ids


def _group(owner, pid: str, name: str, description: str, members: list[str], sign: bool) -> str:
    base = f"/api/projects/{pid}/validation-groups"
    gid = _ok(owner.post(base, json={"name": name, "description": description}))["id"]
    if members:
        _ok(owner.post(f"{base}/assign", json={"claims": members, "group_id": gid}))
    if sign:
        _ok(put_signoff(owner, base, gid, f"{name} checked"))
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


def test_a_copy_keeps_groups_and_members_and_shows_sign_offs_and_reviews_as_from_the_original(app, live_text):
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
        assert (twin["description"], twin["position"], twin["progress"]["total"]) == \
            (original["description"], original["position"], original["progress"]["total"]), name
        assert twin["signoff"]["status"] == "none" and twin["signoff"]["by"] is None, name
        progress = twin["progress"]
        assert progress["verified"] == 0 and progress["unverified"] == original["progress"]["total"], name
        kept = twin["signoff"]["original"]
        if original["signoff"]["by"] is None:
            assert kept is None, name
            continue
        assert (kept["state"], kept["note"], kept["by"]["id"], kept["project_id"]) == \
            ("signed", original["signoff"]["note"], original["signoff"]["by"]["id"], pid), name
        assert kept["at"][:19].replace("T", " ") == original["signoff"]["at"][:19].replace("T", " "), name
    assert _members(owner, cid) == before_members == {"Signed": {SIGNED}, "Changed": {CHANGED, LATE}}
    for claim in _ok(owner.get(f"/api/projects/{cid}/claims")):
        review = claim["review"]
        assert (review["state"], review["status"], review["by"]) == ("unverified", "unverified", None)
        assert review["original"]["state"] == "verified" and review["original"]["project_id"] == pid

    assert _groups(owner, pid) == before and _members(owner, pid) == before_members


def test_re_verifying_in_the_copy_makes_the_review_current_there(app, live_text):
    owner, pid, ids = _project(app)
    cid = _ok(owner.post(f"/api/projects/{pid}/copy", json={"title": "Copy"}))["id"]
    claim = next(c for c in _ok(owner.get(f"/api/projects/{cid}/claims")) if c["anchor"]["quote"] == SIGNED)
    seen = {"state": "verified", "fingerprint": claim["fingerprint"]}  # ADR 3 §6: what was seen
    _ok(owner.put(f"/api/projects/{cid}/claims/{claim['id']}/review", json=seen))
    again = next(c for c in _ok(owner.get(f"/api/projects/{cid}/claims")) if c["id"] == claim["id"])
    assert again["review"]["status"] == "verified" and again["review"]["by"] is not None
