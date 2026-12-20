"""Guard (ADR 3 §1, docs/develop/auth.md): a caller is external when it is a token, came through a
share link, or is anonymous. A signed-in account that is not a member of the project but sends one of
its share tokens is a guest of that link: for viewer, commenter and editor links it gets exactly what an
anonymous guest of the same link gets — every paper and source listed, confidential ones too (ADR 10),
but no confidential source's content, no evidence text, verdict or agent rationale, no validation report,
none of the uncapped internal checks; it attaches evidence like an anonymous guest and never verifies,
sets or removes needs-evidence marks, signs off or manages groups. Its account stays
the author of what it writes (``origin`` ``guest`` with ``user_id`` and ``share_link_id``). A member who
also sends a share token keeps the membership role and the member view."""
# ruff: noqa: F811

import io
import uuid
import zipfile

import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from sources_support import CODE, claim_on_sentence, setup, upload
from verify_support import put_review
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.config import settings
from sqa_papers.projects import access, share
from sqa_papers.writing import refs, suggestions
from sqa_papers.writing.project import Who

VERDICT = "Attention sentence 2 quoted by the checker"
RATIONALE = "Attention sentence 3 of the confidential paper, quoted verbatim"


def _project(app, fakes) -> dict:
    """The verify project: an open and a confidential paper (both cited), an open and a confidential
    source, a claim citing all four with a checker verdict, and an agent suggestion with a rationale."""
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CODE, name="open.py")
    s["source"] = upload(s["member"], s["pid"], CODE.replace("evaluation", "hidden"), name="secret.py").json()
    flip = s["member"].patch(f"/api/projects/{s['pid']}/sources/secret-py", json={"confidential": True})
    assert flip.status_code == 200, flip.text
    owner = Who(project_id=s["pid"], role="owner", user_id=str(s["owner"]["id"]))
    with db.connection() as conn:
        cited = refs.add(conn, s["pid"], user_id=str(s["owner"]["id"]), paper_id=str(s["secret"]["id"]))
        s["key"] = cited["key"]
        suggestions.create(conn, owner, file_id=s["fid"], start=0, end=9, replacement="\\documentclass",
                           rationale=RATIONALE, author_kind="agent")
    s["cid"] = claim_on_sentence(s, [f"{s['paper']['ref']}#s:2", f"{s['secret']['ref']}#s:2",
                                     "src:open-py#L1", "src:secret-py#L2"])
    with db.connection() as conn:
        conn.execute("UPDATE claims SET verdict = jsonb_build_object('reason', %s::text) WHERE id = %s",
                     (VERDICT, s["cid"]))
    s["base"] = f"/api/projects/{s['pid']}"
    return s


def _visitors(app, s: dict, role: str) -> tuple[TestClient, TestClient, dict]:
    """An anonymous guest and a signed-in non-member holding the same ``role`` link."""
    with db.connection() as conn:
        token = share.create_link(conn, s["pid"], role, "guests", None, str(s["owner"]["id"]))["token"]
    anon = TestClient(app, headers={"X-Share-Token": token})
    stranger, user = signed_in(app)
    assert stranger.get(s["base"]).status_code == 404  # no access of its own
    stranger.headers["X-Share-Token"] = token
    return anon, stranger, user


def _same(anon: TestClient, stranger: TestClient, method: str, path: str, **kw):
    """Both answer identically (status and body); returns the guest's response."""
    a, b = anon.request(method, path, **kw), stranger.request(method, path, **kw)
    assert (a.status_code, a.content) == (b.status_code, b.content), (path, a.text[:300], b.text[:300])
    return a


def _unzip(data: bytes) -> dict[str, bytes]:
    """The members of a zip (the archive bytes differ by their timestamps)."""
    archive = zipfile.ZipFile(io.BytesIO(data))
    return {name: archive.read(name) for name in archive.namelist()}


def _no_content(text: str) -> None:
    """Guests read no paper or source content, no legacy verdict and no agent rationale."""
    for secret in ("hidden", VERDICT, RATIONALE):
        assert secret not in text, secret


def _session(client: TestClient) -> str:
    return client.cookies.get(settings.session_cookie)


@pytest.mark.parametrize("role", ["viewer", "commenter", "editor"])
def test_a_signed_in_stranger_reads_what_an_anonymous_guest_reads(app, fakes, role):
    s = _project(app, fakes)
    anon, stranger, _user = _visitors(app, s, role)
    base, version = s["base"], s["source"]["head"]["version"]
    listed = _same(anon, stranger, "GET", f"{base}/sources")
    assert [x["key"] for x in listed.json()] == ["open-py", "secret-py"]
    assert _same(anon, stranger, "GET", f"{base}/sources/secret-py").status_code == 200
    for path in ("/content", "/document", f"/versions/{version}/raw"):
        assert _same(anon, stranger, "GET", f"{base}/sources/secret-py{path}").status_code == 403, path
    real = ("/search?q=" + s["key"],) if fakes.real else ()  # project search needs the real file store
    for path in ("/claims", "/verify", "/bib", "/papers", "/suggestions?status=", *real):
        seen = _same(anon, stranger, "GET", base + path)
        assert seen.status_code == 200, (path, seen.text)
        _no_content(seen.text)
    [claim] = _same(anon, stranger, "GET", f"{base}/claims").json()
    assert claim["verdict"] is None and all("text" not in e for e in claim["evidence"])
    assert s["secret"]["ref"] in {e.get("paper_ref") for e in claim["evidence"]}
    assert _same(anon, stranger, "GET", f"{base}/validation-groups/report").status_code == 403
    if fakes.real:
        with db.connection() as conn:
            bib = refs.P.file_by_path(conn, s["pid"], refs.BIB_PATH)
        raw = _same(anon, stranger, "GET", f"{base}/files/{bib['id']}/raw")
        assert raw.status_code == 200 and "{" + s["key"] + "," in raw.text
        guest, other = (_unzip(c.get(f"{base}/download.zip").content) for c in (anon, stranger))
        assert guest == other and "{" + s["key"] + "," in guest[refs.BIB_PATH].decode()


@pytest.mark.parametrize("role", ["viewer", "commenter", "editor"])
def test_a_signed_in_stranger_resolves_to_a_guest_of_the_link(app, fakes, role):
    s = _project(app, fakes)
    _anon, stranger, _user = _visitors(app, s, role)
    creds = access.Credentials(session=_session(stranger), share=stranger.headers["X-Share-Token"])
    with db.connection() as conn:
        viewer, _ = access.resolve(conn, s["pid"], creds)
    assert viewer.user is not None and viewer.share_link_id and viewer.role == role
    who = Who.of(viewer)
    assert who.is_external and who.is_guest and not who.token_id


@pytest.mark.parametrize("role", ["commenter", "editor"])
def test_a_signed_in_stranger_gets_no_internal_checks_and_never_verifies(app, fakes, role):
    s = _project(app, fakes)
    anon, stranger, _user = _visitors(app, s, role)
    base, cid = s["base"], s["cid"]
    for client, item in ((anon, "s:3"), (stranger, "s:4")):  # confidential evidence like open (ADR 10)
        attach = client.post(f"{base}/claims/{cid}/evidence",
                             json={"paper": s["secret"]["ref"], "item_key": item})
        assert attach.status_code == 201, attach.text
        assert all("text" not in e for e in attach.json()["evidence"])
    for path in (f"/claims/{cid}/suggest-evidence", f"/claims/{cid}/verify", f"/claims/{cid}/check"):
        assert _same(anon, stranger, "POST", base + path).status_code == 403, path
    review = _same(anon, stranger, "PUT", f"{base}/claims/{cid}/review", json={"state": "verified"})
    assert review.status_code == 403
    gone = _same(anon, stranger, "DELETE", f"{base}/statements/{uuid.uuid4()}")
    assert gone.status_code == 403  # nor set or remove a needs-evidence mark
    marked = _same(anon, stranger, "POST", f"{base}/statements", json={"file_id": str(uuid.uuid4()),
                                                                        "start": 0, "end": 5})
    assert marked.status_code == 403
    with db.connection() as conn:
        state = conn.execute("SELECT review_state FROM claims WHERE id = %s", (cid,)).fetchone()
    assert (state["review_state"] or "unverified") == "unverified"


def test_a_signed_in_stranger_with_an_edit_link_cannot_manage_or_sign_off_groups(app, fakes):
    s = _project(app, fakes)
    groups = f"{s['base']}/validation-groups"
    made = s["member"].post(groups, json={"name": "RQ1"})
    assert made.status_code == 201, made.text
    gid = made.json()["id"]
    assigned = s["member"].post(groups + "/assign", json={"claims": [s["cid"]], "group_id": gid})
    assert assigned.status_code == 200, assigned.text
    anon, stranger, _user = _visitors(app, s, "editor")
    assert _same(anon, stranger, "POST", groups, json={"name": "Guests"}).status_code == 403
    assert _same(anon, stranger, "PATCH", f"{groups}/{gid}", json={"name": "Renamed"}).status_code == 403
    assert _same(anon, stranger, "PUT", f"{groups}/{gid}/signoff", json={"note": "fine"}).status_code == 403
    assert _same(anon, stranger, "DELETE", f"{groups}/{gid}/signoff").status_code == 403
    assert _same(anon, stranger, "DELETE", f"{groups}/{gid}").status_code == 403
    files = {"file": ("x.py", b"x = 1\n")}
    assert _same(anon, stranger, "POST", f"{s['base']}/sources/upload", files=files).status_code == 403
    assert _same(anon, stranger, "PATCH", f"{s['base']}/sources/open-py",
                 json={"confidential": True}).status_code == 403


def test_a_signed_in_stranger_stays_the_author_of_what_it_writes(app, fakes):
    s = _project(app, fakes)
    _anon, stranger, user = _visitors(app, s, "commenter")
    made = stranger.post(f"{s['base']}/threads", json={"file_id": s["fid"], "start": 0, "end": 9,
                                                      "body": "Is this right?"})
    assert made.status_code == 201, made.text
    with db.connection() as conn:
        row = conn.execute("SELECT author_id, share_link_id FROM comments WHERE thread_id = %s",
                           (made.json()["id"],)).fetchone()
    assert str(row["author_id"]) == str(user["id"]) and row["share_link_id"] is not None
    creds = access.Credentials(session=_session(stranger), share=stranger.headers["X-Share-Token"])
    with db.connection() as conn:
        viewer, _ = access.resolve(conn, s["pid"], creds)
    assert Who.of(viewer).origin == viewer.origin == "guest"
    assert Who.of(viewer).actor().user_id == str(user["id"])


def test_a_member_who_also_sends_a_share_token_keeps_the_member_view(app, fakes):
    s = _project(app, fakes)
    anon, _stranger, _user = _visitors(app, s, "viewer")
    member = s["member"]
    member.headers["X-Share-Token"] = anon.headers["X-Share-Token"]
    assert member.get(s["base"]).json()["role"] == "owner"
    assert [x["key"] for x in member.get(f"{s['base']}/sources").json()] == ["open-py", "secret-py"]
    [claim] = member.get(f"{s['base']}/claims").json()
    assert s["secret"]["ref"] in {e.get("paper_ref") for e in claim["evidence"]}
    assert claim["verdict"]["reason"] == VERDICT
    assert s["member"].get(f"{s['base']}/validation-groups/report").status_code == 200
    review = put_review(member, s["pid"], s["cid"])
    assert review.status_code == 200, review.text
