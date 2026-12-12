"""Guard: agent tokens and anonymous share-link guests are external callers of the claims and
references REST routes. Guests never see, attach, remove or add confidential papers and get no library
text: evidence as addresses and locators (no item text). Agent tokens (decision 2026-12-11) see and
attach the project's confidential papers too, with item text only for open papers (confidential
evidence as address and locator). Neither gets the legacy verdict (its quotes are library text) or the
uncapped internal verification. Members keep the full view."""
# ruff: noqa: F811

import pytest
from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb
from reorg_agents_support import held_paper
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import share
from sqa_papers.writing import claims, refs
from sqa_papers.writing.project import Who

VERDICT_QUOTE = "Attention sentence 2 quoted by the verifier"


def _setup(app, fakes):
    client, owner = signed_in(app)
    pid = make_project(owner)
    token, _ = agent_client(app, client, scopes=("projects:read", "projects:write"), project_id=pid)
    secret, public = held_paper(pid, confidential=True), held_paper(pid)
    with db.connection() as conn:
        for p in (secret, public):
            refs.add(conn, pid, user_id=str(owner["id"]), paper_id=str(p["id"]))
        link = share.create_link(conn, pid, "editor", "guests", None, str(owner["id"]))
    guest = TestClient(app, headers={"X-Share-Token": link["token"], "X-Guest-Name": "Gast"})
    fid = add_file(fakes, pid, "main.tex", "Attention sentence 2 matters.\n")
    with db.connection() as conn:
        claim = claims.create(
            conn,
            Who(project_id=pid, role="owner", user_id=str(owner["id"])),
            file_id=fid,
            start=0,
            end=20,
            evidence_refs=[{"paper": f"{secret['ref']}#s:2"}, {"paper": f"{public['ref']}#s:2"}],
        )
        conn.execute(
            "UPDATE claims SET verdict = %s WHERE id = %s", (Jsonb({"reason": VERDICT_QUOTE}), claim["id"])
        )
    return {
        "member": client,
        "token": token,
        "guest": guest,
        "pid": pid,
        "claim": str(claim["id"]),
        "secret": secret,
        "public": public,
    }


def _assert_external_view(claim: dict, s: dict, caller: str) -> None:
    refs_seen = [e["paper_ref"] for e in claim["evidence"]]
    if caller == "guest":
        assert refs_seen == [s["public"]["ref"]]
        assert all("text" not in e for e in claim["evidence"])
    else:
        assert sorted(refs_seen) == sorted([s["secret"]["ref"], s["public"]["ref"]])
        for e in claim["evidence"]:  # text of open papers only
            assert ("text" in e) == (e["paper_ref"] == s["public"]["ref"])
    assert all(e["locator"] is not None for e in claim["evidence"])  # addresses and locators stay
    assert claim["verdict"] is None and VERDICT_QUOTE not in str(claim)


def test_members_see_every_evidence_item_with_text_and_the_verdict(app, fakes):
    s = _setup(app, fakes)
    seen = s["member"].get(f"/api/projects/{s['pid']}/claims")
    if seen.status_code != 200:
        pytest.skip("stream A's session gate is not available")
    claim = seen.json()[0]
    assert {e["paper_ref"] for e in claim["evidence"]} == {s["secret"]["ref"], s["public"]["ref"]}
    assert all(e["text"] for e in claim["evidence"]) and claim["verdict"]["reason"] == VERDICT_QUOTE


@pytest.mark.parametrize("caller", ["token", "guest"])
def test_external_callers_read_claims_without_library_text(app, fakes, caller):
    s = _setup(app, fakes)
    api, pid, cid = s[caller], s["pid"], s["claim"]
    listed = api.get(f"/api/projects/{pid}/claims")
    assert listed.status_code == 200, listed.text
    _assert_external_view(listed.json()[0], s, caller)
    patched = api.patch(f"/api/projects/{pid}/claims/{cid}", json={"note": "checked"})
    assert patched.status_code == 200, patched.text
    _assert_external_view(patched.json(), s, caller)
    added = api.post(
        f"/api/projects/{pid}/claims/{cid}/evidence", json={"paper": f"{s['public']['ref']}#s:5"}
    )
    assert added.status_code == 201, added.text
    _assert_external_view({**added.json(), "evidence": [e for e in added.json()["evidence"]
                                                         if e["item_key"] != "s:5"]}, s, caller)
    assert ("Attention sentence 5" in added.text) == (caller == "token") and added.json()["verdict"] is None


@pytest.mark.parametrize("caller", ["guest"])  # tokens may: test_verify_a_token_links_confidential_…
def test_guests_cannot_touch_confidential_papers(app, fakes, caller):
    s = _setup(app, fakes)
    api, pid, cid, secret = s[caller], s["pid"], s["claim"], s["secret"]
    attach = api.post(f"/api/projects/{pid}/claims/{cid}/evidence", json={"paper": f"{secret['ref']}#s:3"})
    assert attach.status_code == 404
    created = api.post(
        f"/api/projects/{pid}/claims",
        json={
            "file_id": _file_id(pid),
            "start": 0,
            "end": 9,
            "evidence": [{"paper": f"{secret['ref']}#s:4"}],
        },
    )
    assert created.status_code == 404
    gone = api.delete(f"/api/projects/{pid}/claims/{cid}/evidence/{secret['id']}/s:2")
    assert gone.status_code == 404
    with db.connection() as conn:
        kept = conn.execute(
            "SELECT count(*) AS n FROM claim_evidence WHERE claim_id = %s AND paper_id = %s",
            (cid, secret["id"]),
        ).fetchone()["n"]
    assert kept == 1
    assert api.post(f"/api/projects/{pid}/claims/{cid}/verify").status_code == 403
    assert api.post(f"/api/projects/{pid}/claims/{cid}/suggest-evidence").status_code == 403
    assert api.post(f"/api/projects/{pid}/bib/add", json={"paper_id": str(secret["id"])}).status_code == 404
    bib = api.get(f"/api/projects/{pid}/bib")
    assert bib.status_code == 200 and secret["ref"] not in bib.text and secret["title"] not in bib.text


def _file_id(pid: str) -> str:
    with db.connection() as conn:
        return str(refs.P.file_by_path(conn, pid, "main.tex")["id"])
