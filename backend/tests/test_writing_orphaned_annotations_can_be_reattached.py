"""Guard: a comment thread, claim or suggestion whose text is gone (orphaned) can be re-attached to a
passage a person picks: ``PUT …/anchor`` keeps the annotation (and its anchor id), sets the anchor to
``ok`` with confidence 1 and announces the change. Threads need the commenter role, claims and
suggestions the editor role. A re-attached claim on other words loses its verdict; a re-attached
suggestion expects the new text on accept."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from psycopg.types.json import Jsonb
from writing_fakes import add_file, fakes, make_project, override_project_gates  # noqa: F401

from sqa_papers import db

TEXT = "Intro sentence here. Transformers scale with data \\cite{vaswani}. Closing words.\n"
GONE = "Transformers scale with data \\cite{vaswani}."
NEW_TEXT = "Intro sentence here. Larger models need more data \\cite{kaplan}. Closing words.\n"
NEW = "Larger models need more data \\cite{kaplan}."


@pytest.fixture
def gated(app, fakes):
    override_project_gates(app)
    yield app
    app.dependency_overrides.clear()


def _setup(app, fakes):
    owner_client, owner = signed_in(app)
    commenter_client, commenter = signed_in(app)
    pid = make_project(owner, {str(commenter["id"]): "commenter"})
    fid = add_file(fakes, pid, "main.tex", TEXT)
    return owner_client, commenter_client, pid, fid


def _orphan(fakes, fid, check=None):
    """The annotated text disappears (``check`` sees that state), then the passage is rewritten."""
    fakes.docs.texts[fid] = "Short.\n"
    if check:
        check()
    fakes.docs.texts[fid] = NEW_TEXT


def _range(fid, quote):
    start = NEW_TEXT.index(quote)
    return {"file_id": fid, "start": start, "end": start + len(quote)}


def _anchor_row(anchor_id):
    with db.connection() as conn:
        return conn.execute("SELECT * FROM anchors WHERE id = %s", (anchor_id,)).fetchone()


def test_an_orphaned_thread_is_reattached_by_a_commenter(gated, fakes):
    owner, commenter, pid, fid = _setup(gated, fakes)
    start = TEXT.index(GONE)
    made = commenter.post(f"/api/projects/{pid}/threads",
                          json={"file_id": fid, "start": start, "end": start + len(GONE), "body": "Source?"})
    assert made.status_code == 201, made.text
    thread = made.json()

    def check():
        listed = commenter.get(f"/api/projects/{pid}/threads").json()[0]
        assert listed["anchor"]["state"] == "orphaned" and listed["anchor"]["quote"] == GONE

    _orphan(fakes, fid, check)
    fakes.events.sent.clear()
    moved = commenter.put(f"/api/projects/{pid}/threads/{thread['id']}/anchor", json=_range(fid, NEW))
    assert moved.status_code == 200, moved.text
    anchor = moved.json()["anchor"]
    assert anchor["id"] == thread["anchor"]["id"] and anchor["state"] == "ok" and anchor["confidence"] == 1.0
    assert anchor["quote"] == NEW and moved.json()["comments"][0]["body"] == "Source?"
    assert _anchor_row(anchor["id"])["state"] == "ok"
    assert [e[1] for e in fakes.events.sent] == ["comments"]


def test_a_reattached_claim_takes_the_new_cite_keys_and_drops_its_verdict(gated, fakes):
    owner, commenter, pid, fid = _setup(gated, fakes)
    start = TEXT.index(GONE)
    claim = owner.post(f"/api/projects/{pid}/claims",
                       json={"file_id": fid, "start": start, "end": start + len(GONE)}).json()
    assert claim["kind"] == "citation" and claim["cite_keys"] == ["vaswani"]
    with db.connection() as conn:
        conn.execute("UPDATE claims SET status = 'supported', verdict = %s WHERE id = %s",
                     (Jsonb({"reason": "old"}), claim["id"]))
    _orphan(fakes, fid)
    url = f"/api/projects/{pid}/claims/{claim['id']}/anchor"
    assert commenter.put(url, json=_range(fid, NEW)).status_code == 403
    fakes.events.sent.clear()
    moved = owner.put(url, json=_range(fid, NEW))
    assert moved.status_code == 200, moved.text
    body = moved.json()
    assert body["anchor"]["state"] == "ok" and body["anchor"]["quote"] == NEW
    assert body["cite_keys"] == ["kaplan"] and body["status"] == "unchecked" and body["verdict"] is None
    assert [e[1] for e in fakes.events.sent] == ["claims"]


def test_a_reattached_suggestion_applies_at_its_new_place(gated, fakes):
    owner, commenter, pid, fid = _setup(gated, fakes)
    start = TEXT.index(GONE)
    sug = owner.post(f"/api/projects/{pid}/suggestions",
                     json={"file_id": fid, "start": start, "end": start + len(GONE),
                           "replacement": "Models scale \\cite{vaswani}."}).json()
    _orphan(fakes, fid)
    url = f"/api/projects/{pid}/suggestions/{sug['id']}/anchor"
    assert commenter.put(url, json=_range(fid, NEW)).status_code == 403
    moved = owner.put(url, json=_range(fid, NEW))
    assert moved.status_code == 200, moved.text
    assert moved.json()["original"] == NEW and moved.json()["status"] == "pending"
    assert moved.json()["anchor"]["state"] == "ok"
    accepted = owner.post(f"/api/projects/{pid}/suggestions/{sug['id']}/accept")
    assert accepted.status_code == 200, accepted.text
    assert fakes.docs.texts[fid] == NEW_TEXT.replace(NEW, "Models scale \\cite{vaswani}.")
    again = owner.put(url, json=_range(fid, "Intro sentence here."))
    assert again.status_code == 409  # decided suggestions stay where they were


def test_reattaching_needs_a_valid_range_of_a_project_file(gated, fakes):
    owner, _commenter, pid, fid = _setup(gated, fakes)
    claim = owner.post(f"/api/projects/{pid}/claims", json={"file_id": fid, "start": 0, "end": 5}).json()
    url = f"/api/projects/{pid}/claims/{claim['id']}/anchor"
    assert owner.put(url, json={"file_id": fid, "start": 5, "end": 9999}).status_code == 422
    assert owner.put(url, json={"file_id": fid}).status_code == 422
    other = make_project(signed_in(gated)[1])
    foreign = add_file(fakes, other, "x.tex", "Foreign text.\n")
    assert owner.put(url, json={"file_id": foreign, "start": 0, "end": 3}).status_code == 404
