"""Guard (ADR 2 §9 "What leaves the house"): fetching a web link sends only the URL: a ``GET`` with a
generic ``User-Agent``, ``Accept`` and ``Accept-Encoding`` (and ``Host``), no cookies (not even ones the
site set on a redirect), no ``Referer``, no ``Authorization``, no body, and nothing of the project. The
fetch runs in the worker job ``source_fetch``, never in the request that adds the link."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from sources_support import SENTENCE, setup
from web_fetch_support import Answer, LocalServer, policy
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.sources import fetch, web

ALLOWED = {"host", "user-agent", "accept", "accept-encoding"}
PAGE = Answer(200, b"<html><head><title>Vendor docs</title></head><body><p>The tool reports F1.</p></body>")


@pytest.fixture
def server():
    srv = LocalServer()
    srv.answers["/start"] = Answer(302, b"", {"Location": "/page", "Set-Cookie": "session=abc; Path=/"})
    srv.answers["/page"] = PAGE
    yield srv
    srv.close()


def _only_the_url(seen) -> None:
    for req in seen:
        names = {k.lower() for k, _v in req.headers}
        assert req.method == "GET" and req.body == b"", req
        assert names <= ALLOWED, names - ALLOWED
        agent = dict((k.lower(), v) for k, v in req.headers)["user-agent"]
        assert agent == fetch.USER_AGENT and "sqa" not in agent.lower()


def test_a_fetch_sends_a_bare_get_and_keeps_no_cookie_across_redirects(server):
    got = fetch.fetch(server.url("/start?ref=1#section"), policy(server))
    assert [s.path for s in server.seen] == ["/start?ref=1", "/page"]
    _only_the_url(server.seen)
    assert dict((k.lower(), v) for k, v in server.seen[1].headers)["host"] == f"fetch.test:{server.port}"
    assert got.final_url == server.url("/page") and got.redirects == (server.url("/start?ref=1"),)


def test_adding_a_link_queues_the_worker_and_sends_nothing_of_the_project(app, fakes, server, monkeypatch):
    monkeypatch.setattr(fetch, "policy", lambda: policy(server))
    s = setup(app, fakes)
    made = s["member"].post(f"/api/projects/{s['pid']}/sources/links", json={"url": server.url("/start")})
    assert made.status_code == 201, made.text
    source = made.json()
    assert source["kind"] == "web" and source["fetch"]["state"] == "queued" and source["head"] is None
    assert server.seen == []  # the API request fetched nothing

    with db.connection() as conn:
        job = conn.execute("SELECT id, payload FROM jobs WHERE kind = 'source_fetch' "
                           "AND payload->>'source_id' = %s", (source["id"],)).fetchone()
    assert set(job["payload"]) == {"source_id", "project_id", "user_id", "via"}
    done = web.run(job["payload"])
    assert done["state"] == "done", done
    _only_the_url(server.seen)
    sent = " ".join(f"{r.path} {r.headers}" for r in server.seen)
    assert SENTENCE[:20] not in sent and s["pid"] not in sent and source["key"] not in sent

    detail = s["member"].get(f"/api/projects/{s['pid']}/sources/{source['key']}").json()
    assert detail["name"] == "Vendor docs" and detail["fetch"]["state"] == "done"
    assert detail["versions"][0]["meta"]["final_url"] == server.url("/page")


def test_through_the_egress_proxy_the_same_bare_request_leaves_after_the_same_vetting(server):
    target = "http://docs.example.org/page"
    server.answers[target] = PAGE  # the proxy sees the absolute URL
    proxied = policy(server, {"docs.example.org": ["93.184.216.34"]}, proxy=f"http://127.0.0.1:{server.port}")
    got = fetch.fetch(target, proxied)
    assert got.status == 200 and [s.path for s in server.seen] == [target]
    _only_the_url(server.seen)
    with pytest.raises(fetch.FetchError):  # the names are still vetted before the proxy is asked
        fetch.fetch("http://inside.example.org/", policy(server, {"inside.example.org": ["10.0.0.1"]},
                                                         proxy=f"http://127.0.0.1:{server.port}"))
    assert len(server.seen) == 1
