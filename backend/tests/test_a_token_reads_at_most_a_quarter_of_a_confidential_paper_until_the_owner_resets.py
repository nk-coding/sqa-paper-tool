"""Guard (ADR 3 §8, docs/develop/agent-api.md "Caps and budget"): beside the 24 h rate, one user's tokens
get at most ``LIFETIME_SHARE`` (25 %) of a confidential paper's text over all time. Only the project's
owner sees the use and resets it for a member and paper; the reset is audited. Captions (and every other
field that carries paper text) count against the budget and are withheld beyond it."""
# ruff: noqa: F811

import json

from db_fixtures import agent_client, app, override, signed_in, temp_db  # noqa: F401
from psycopg.types.json import Jsonb
from reorg_agents_support import held_paper, member, project_of

from sqa_papers import db
from sqa_papers.access import budget


def _tool(client, name, **args):
    return client.post(f"/api/v1/agent/tools/{name}", content=json.dumps(args),
                       headers={"Content-Type": "application/json"})


def _page(agent, ref: str) -> tuple[int, object]:
    got = 0
    for i in range(5, 400, 11):
        resp = _tool(agent, "get_passage", paper=ref, item=f"s:{i}", around=5)
        if resp.status_code != 200:
            return got, resp
        got += sum(len(s["text"]) for s in resp.json()["sentences"])
    return got, None


def _setup(app):
    owner, owner_row = signed_in(app)
    pid = project_of(owner)
    agent, _ = agent_client(app, owner, scopes=("read",), project_id=pid)
    return owner, owner_row, pid, agent


def test_the_lifetime_cap_stops_paging_and_the_owner_resets_it(app):
    owner, owner_row, pid, agent = _setup(app)
    secret = held_paper(pid, confidential=True, sentences=100, sentence_len=200)  # 20 000 chars
    cap = 20_000 // 4
    with db.connection() as conn:
        assert budget.lifetime_cap(conn, str(secret["id"])) == cap
    with override(external_budget_chars_per_paper=100_000):  # the 24 h rate does not bind here
        got, refused = _page(agent, secret["ref"])
        assert refused is not None and refused.status_code == 429, "paging never stopped"
        assert refused.json()["code"] == "budget_exhausted" and "lifetime" in refused.json()["detail"]
        assert cap - 200 <= got <= cap

        listed = owner.get(f"/api/projects/{pid}/excerpt-budgets")
        assert listed.status_code == 200, listed.text
        row = [u for u in listed.json()["usage"] if u["paper_id"] == str(secret["id"])][0]
        assert row["used"] == got and row["cap"] == cap and row["user_id"] == str(owner_row["id"])

        body = {"user_id": str(owner_row["id"]), "paper_id": str(secret["id"])}
        reset = owner.post(f"/api/projects/{pid}/excerpt-budgets/reset", json=body)
        assert reset.status_code == 200, reset.text
        assert reset.json()["used_before"] == got
        assert _tool(agent, "get_passage", paper=secret["ref"], item="s:1").status_code == 200
    with db.connection() as conn:
        audit = conn.execute("SELECT user_id, paper_id, detail FROM audit_log "
                             "WHERE tool = 'excerpt_budget_reset'").fetchall()
    assert len(audit) == 1 and str(audit[0]["user_id"]) == str(owner_row["id"])
    assert audit[0]["detail"]["used_before"] == got


def test_only_the_owner_resets_and_only_confidential_papers_of_the_project(app):
    owner, owner_row, pid, agent = _setup(app)
    secret, open_ = held_paper(pid, confidential=True), held_paper(pid)
    editor, editor_row = signed_in(app)
    member(owner, pid, editor_row, "editor")
    body = {"user_id": str(owner_row["id"]), "paper_id": str(secret["id"])}
    url = f"/api/projects/{pid}/excerpt-budgets"
    assert editor.post(url + "/reset", json=body).status_code in (403, 404)
    assert editor.get(url).status_code in (403, 404)
    assert agent.post(url + "/reset", json=body).status_code in (401, 403, 404)
    other = owner.post(url + "/reset", json={**body, "paper_id": str(open_["id"])})
    assert other.status_code == 404


def test_captions_count_against_the_budget_and_are_withheld_beyond_it(app):
    _owner, _row, pid, agent = _setup(app)
    secret = held_paper(pid, confidential=True, sentences=20, sentence_len=200)  # 4 000 chars → 1 000
    with db.connection() as conn:
        for i in range(1, 6):
            conn.execute(
                "INSERT INTO items (file_id, paper_id, kind, key, ordinal, label, locator, data) "
                "VALUES (%s, %s, 'figure', %s, %s, %s, %s, %s)",
                (secret["current_file_id"], secret["id"], f"fig:{i}", 100 + i, f"Figure {i}",
                 Jsonb({"page": 1, "rects": []}), Jsonb({"caption": f"Caption {i} " + "c" * 290})))
    first = _tool(agent, "list_figures", paper=secret["ref"])
    assert first.status_code == 200, first.text
    figures = first.json()["figures"]
    assert len(figures) == 5
    shown = [f for f in figures if f["caption"]]
    assert len(shown) == 3 and all(f.get("caption_withheld") for f in figures[3:])
    with db.connection() as conn:
        charged = conn.execute("SELECT sum(chars_returned) AS n FROM audit_log WHERE tool = 'list_figures'"
                               ).fetchone()["n"]
    assert charged == sum(len(f["caption"]) for f in shown)
    again = _tool(agent, "list_figures", paper=secret["ref"]).json()["figures"]
    assert len(again) == 5 and sum(1 for f in again if f["caption"]) == 0  # labels and pages stay
