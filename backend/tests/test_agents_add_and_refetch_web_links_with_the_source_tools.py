"""Guard (ADR 2 §10 "Add a web link, refetch", agent parity): a project-token agent adds a web link
(``add_source`` with ``url``) and refetches it (``refetch_source``) like a member does through
``POST …/sources/links`` and ``POST …/sources/{source}/refetch``; the worker fetches, the agent polls
``get_source`` and reads and cites the page's sentences. Static URL rules answer at once (422), a link
the project has already answers its source, a switched-off server says so, guests cannot add links, and
fetches count against the upload allowance of the user (members and tokens alike)."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from psycopg.types.json import Jsonb
from sources_support import SENTENCE, guest, setup
from web_fetch_support import Answer, LocalServer, policy, run_fetch
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.access.project_tools import limits
from sqa_papers.sources import fetch

PAGE = b"<html><head><title>Vendor docs</title></head><body><p>Intro. The tool reports F1.</p></body></html>"


def tool(client, tool_name, /, **args):
    return client.post(f"/api/v1/agent/tools/{tool_name}", json=args)


def _ok(resp) -> dict:
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture
def web(app, fakes, monkeypatch):
    srv = LocalServer()
    srv.answers["/docs"] = Answer(200, PAGE)
    monkeypatch.setattr(fetch, "policy", lambda: policy(srv))
    yield setup(app, fakes), srv
    srv.close()


def test_an_agent_adds_polls_reads_cites_and_refetches_a_link(web):
    s, srv = web
    agent = s["token"]
    made = _ok(tool(agent, "add_source", url=srv.url("/docs")))["source"]
    assert made["fetch"]["state"] == "queued" and made["created_via"] == "token" and made["existing"] is False
    assert srv.seen == []
    assert run_fetch(made["id"])["state"] == "done"
    polled = _ok(tool(agent, "get_source", source=made["key"]))["source"]
    assert polled["fetch"]["state"] == "done" and polled["name"] == "Vendor docs"
    assert polled["head"]["seq"] == 1

    read = _ok(tool(agent, "read_source", source=made["key"], selector="s:2"))
    assert read["lines"] == [{"no": 2, "text": "The tool reports F1."}] and read["address"].endswith("#s:2")
    linked = _ok(tool(agent, "link_evidence", path="main.tex", quote=SENTENCE, evidence=[read["address"]]))
    assert linked["evidence"] == [read["address"]]

    again = _ok(tool(agent, "add_source", url=srv.url("/docs")))["source"]
    assert again["existing"] is True and again["id"] == made["id"]
    queued = _ok(tool(agent, "refetch_source", source=made["key"]))["source"]
    assert queued["fetch"]["state"] == "queued"
    assert _ok(tool(agent, "refetch_source", source=made["key"]))["source"]["fetch"]["job_id"] == \
        queued["fetch"]["job_id"]  # one fetch at a time
    assert run_fetch(made["id"])["new_version"] is False
    with db.connection() as conn:
        audited = {r["tool"] for r in conn.execute("SELECT tool FROM audit_log WHERE token_id = %s",
                                                   (s["token_id"],)).fetchall()}
    assert {"add_source", "refetch_source"} <= audited


def test_a_refused_link_answers_at_once_or_records_why_the_fetch_failed(web, monkeypatch):
    s, srv = web
    agent = s["token"]
    for url, why in [("http://169.254.169.254/latest/meta-data/", "link-local"),
                     ("file:///etc/passwd", "http and https"), ("http://intranet/", "single-label")]:
        resp = tool(agent, "add_source", url=url)
        assert resp.status_code == 422 and why in resp.text, resp.text
    assert tool(agent, "add_source").status_code == 422
    assert tool(agent, "add_source", url=srv.url("/docs"), project_file="main.tex").status_code == 422

    srv.answers["/paper.pdf"] = Answer(200, b"%PDF-1.7", {"Content-Type": "application/pdf"})
    made = _ok(tool(agent, "add_source", url=srv.url("/paper.pdf")))["source"]
    failed = run_fetch(made["id"])
    assert failed["state"] == "failed" and "add it as a paper" in failed["error"]
    assert _ok(tool(agent, "get_source", source=made["key"]))["source"]["fetch"]["code"] == "pdf"

    monkeypatch.setattr(fetch, "policy", lambda: policy(srv, enabled=False))
    off = s["member"].post(f"/api/projects/{s['pid']}/sources/links", json={"url": srv.url("/docs")})
    assert off.status_code == 409 and "fetching is disabled on this server" in off.text


def test_guests_cannot_add_links_and_fetches_count_against_the_allowance(app, web):
    s, srv = web
    viewer = guest(app, s)
    assert viewer.post(f"/api/projects/{s['pid']}/sources/links", json={"url": srv.url("/docs")}) \
        .status_code in (401, 403)
    with db.connection() as conn:
        user = conn.execute("SELECT user_id FROM api_tokens WHERE id = %s", (s["token_id"],)).fetchone()
        for _ in range(limits.UPLOADS_PER_HOUR):
            conn.execute("INSERT INTO jobs (kind, payload, status) VALUES (%s, %s, 'done')",
                         (limits.FETCH_JOB, Jsonb({"user_id": str(user["user_id"])})))
    resp = tool(s["token"], "add_source", url=srv.url("/docs"))
    assert resp.status_code == 429, resp.text
    upload = tool(s["token"], "upload_source", filename="a.py", content_base64="eA==")
    assert upload.status_code == 429
