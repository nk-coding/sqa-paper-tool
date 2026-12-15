"""Guards (Postgres): what an external agent token may and may not see or receive (caps and budget
apply to confidential project papers; open ones may be read whole, decision 2026-12-11)."""
# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)

from db_fixtures import agent_client, app, override, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper

from sqa_papers.config import settings


def _tool(client, name, **args):
    return client.post(f"/api/v1/agent/tools/{name}", json=args)


def _agent(app, user, scopes=("read", "register", "verify")):
    """A token of ``user`` and its project."""
    agent, created = agent_client(app, user, scopes=scopes)
    return agent, created, created["project_id"]


def test_a_token_reaches_a_confidential_paper_only_in_excerpts(app):
    """Decision 2026-12-11 (docs/PLAN.md §10): confidential papers are reachable, never whole."""
    user, _ = signed_in(app)
    agent, _, pid = _agent(app, user)
    secret = held_paper(pid, confidential=True)
    open_ = held_paper(pid)

    assert _tool(agent, "paper_overview", paper=secret["ref"]).status_code == 200
    assert _tool(agent, "get_passage", paper=secret["ref"], item="s:1").status_code == 200
    found = _tool(agent, "find_paper", query=secret["ref"]).json()["papers"]
    assert [p["ref"] for p in found] == [secret["ref"]]
    assert _tool(agent, "get_paper_text", paper=secret["ref"]).status_code == 403
    assert _tool(agent, "get_paper_text", paper=open_["ref"]).status_code == 200
    # the signed-in user (internal) still sees it
    assert user.get(f"/api/projects/{pid}/papers/{secret['id']}").status_code == 200


def test_an_agent_response_about_a_confidential_paper_never_exceeds_the_excerpt_cap(app):
    user, _ = signed_in(app)
    agent, _, pid = _agent(app, user)
    paper = held_paper(pid, sentences=30, sentence_len=200, confidential=True)

    body = _tool(agent, "get_passage", paper=paper["ref"], item="sec:1").json()
    assert body["truncated"] is True
    assert len(body["sentences"]) <= settings.external_max_sentences
    assert sum(len(s["text"]) for s in body["sentences"]) <= settings.external_max_chars


def test_the_daily_budget_stops_further_excerpts_of_a_confidential_paper(app):
    user, _ = signed_in(app)
    agent, _, pid = _agent(app, user)
    # 40 000 chars: the lifetime cap (25 % = 10 000) stays above the 2 500 daily budget of this test
    paper = held_paper(pid, sentences=200, sentence_len=200, confidential=True)

    statuses, delivered = [], 0
    with override(external_budget_chars_per_paper=2500):
        for _ in range(10):
            resp = _tool(agent, "get_passage", paper=paper["ref"], item="sec:1")
            statuses.append(resp.status_code)
            if resp.status_code != 200:
                break
            delivered += sum(len(s["text"]) for s in resp.json()["sentences"])
    assert statuses[0] == 200 and statuses[-1] == 429
    assert delivered <= 2500
    # figures/verdicts are not charged; another token of the same user has its own budget
    other, _ = agent_client(app, user, project_id=pid)
    assert _tool(other, "get_passage", paper=paper["ref"], item="s:1").status_code == 200


def test_a_revoked_token_is_rejected(app):
    user, _ = signed_in(app)
    agent, created, pid = _agent(app, user)
    assert agent.get("/api/v1/agent/ping").status_code == 200
    assert user.delete(f"/api/projects/{pid}/tokens/{created['token']['id']}").status_code == 200
    assert agent.get("/api/v1/agent/ping").status_code == 401


def test_a_token_without_the_verify_scope_cannot_verify(app):
    user, _ = signed_in(app)
    agent, _, pid = _agent(app, user, scopes=("read",))
    paper = held_paper(pid)
    resp = _tool(agent, "verify_claim", paper=paper["ref"], claim="Attention sentence 3 exists.")
    assert resp.status_code == 403


def test_every_agent_call_lands_in_the_audit_log(app):
    user, _ = signed_in(app)
    agent, created, pid = _agent(app, user)
    paper = held_paper(pid)
    _tool(agent, "get_passage", paper=paper["ref"], item="s:2")
    calls = user.get(f"/api/projects/{pid}/tokens/{created['token']['id']}/calls").json()
    rows = calls if isinstance(calls, list) else calls.get("items", calls.get("calls", []))
    assert any(r.get("tool") == "get_passage" and (r.get("chars_returned") or 0) > 0 for r in rows)
