"""Guard (ADR 2 §3 "Following a new version", web): a refetch whose bytes differ makes a new version, and
the evidence follows by quote relocation (the anchors' scoring). A cited passage found again unchanged
moves silently (new selector, same fingerprint, the review stays ``verified``); a passage found with
other words advances and the claim shows ``changed`` (the previous version and selector kept for the
diff); a passage gone from the page is ``lost``. Identical bytes make no version and only refresh the
fetch date. A section follows its heading."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from sources_support import claim, claim_on_sentence, setup, verify
from web_fetch_support import Answer, LocalServer, add_link, policy, run_fetch
from writing_fakes import fakes  # noqa: F401

from sqa_papers.sources import fetch

V1 = ("<html><body><h1>Guide</h1><p>Intro text. The tool reports F1 on the test split. Nothing else.</p>"
      "<h2>Limits</h2><p>At most 10 MB per page.</p></body></html>")


@pytest.fixture
def web(app, fakes, monkeypatch):
    srv = LocalServer()
    srv.answers["/docs"] = Answer(200, V1.encode())
    monkeypatch.setattr(fetch, "policy", lambda: policy(srv))
    yield setup(app, fakes), srv
    srv.close()


def _refetch(s, srv, key: str, html: str) -> dict:
    srv.answers["/docs"] = Answer(200, html.encode())
    asked = s["member"].post(f"/api/projects/{s['pid']}/sources/{key}/refetch")
    assert asked.status_code == 202 and asked.json()["fetch"]["state"] == "queued", asked.text
    done = run_fetch(asked.json()["id"])
    assert done["state"] == "done", done
    return done


def _item(s, cid) -> dict:
    (item,) = [e for e in claim(s["member"], s, cid)["evidence"] if e["type"] == "source"]
    return item


def test_a_passage_found_again_moves_a_changed_one_shows_changed_a_gone_one_is_lost(web):
    s, srv = web
    detail = add_link(s["member"], s["pid"], srv.url("/docs"))
    key, v1 = detail["key"], detail["versions"][0]
    cid = claim_on_sentence(s, [f"src:{key}#s:3"])
    item = _item(s, cid)
    assert item["text"] == "The tool reports F1 on the test split." and item["url"] == srv.url("/docs")
    assert item["fetched_at"] == v1["meta"]["fetched_at"]
    verify(s, cid)
    fingerprint = claim(s["member"], s, cid)["fingerprint"]

    same = _refetch(s, srv, key, V1)
    assert same["new_version"] is False and same["seq"] == 1
    assert _item(s, cid)["fetched_at"] > v1["meta"]["fetched_at"]

    moved = _refetch(s, srv, key, V1.replace("<h1>Guide</h1>", "<h1>Guide</h1><p>A new first line.</p>"))
    item = _item(s, cid)
    assert moved["new_version"] and item["selector"] == "s:4" and item["version_seq"] == 2
    assert item["prev_version"] is None and item["state"] == "current"
    after = claim(s["member"], s, cid)
    assert after["fingerprint"] == fingerprint and after["review"]["status"] == "verified"

    _refetch(s, srv, key, V1.replace("reports F1 on", "reports F1 and recall on"))
    item = _item(s, cid)
    assert item["selector"] == "s:3" and item["text"] == "The tool reports F1 and recall on the test split."
    assert (item["prev_version"], item["prev_selector"]) == (moved["version"], "s:4")
    assert claim(s["member"], s, cid)["review"]["status"] == "changed"

    _refetch(s, srv, key, "<html><body><h1>Guide</h1><p>Entirely different content now.</p></body></html>")
    assert _item(s, cid)["state"] == "lost"


def test_a_cited_section_follows_its_heading(web):
    s, srv = web
    key = add_link(s["member"], s["pid"], srv.url("/docs"))["key"]
    cid = claim_on_sentence(s, [f"src:{key}#sec:2"])
    verify(s, cid)
    _refetch(s, srv, key, V1.replace("<h2>Limits</h2>", "<h2>Setup</h2><p>Install it.</p><h2>Limits</h2>"))
    item = _item(s, cid)
    assert item["selector"] == "sec:3" and item["text"] == "Limits\n\nAt most 10 MB per page."
    assert claim(s["member"], s, cid)["review"]["status"] == "verified"
