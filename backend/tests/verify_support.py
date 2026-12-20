"""Helpers for the ``test_verify_*`` guards: a project with a manuscript, a member, an agent token and
analysed papers (sentences ``Attention sentence <n> xxx…``)."""

from __future__ import annotations

from db_fixtures import agent_client, signed_in
from reorg_agents_support import held_paper
from writing_fakes import add_file, make_project

from sqa_papers import db
from sqa_papers.writing import refs

TEXT = ("\\documentclass{article}\n\\begin{document}\n"
        "Attention sentence 2 is what prior work reported \\cite{k2}.\n"
        "We build a new tool.\n\\end{document}\n")


def setup_project(app, fakes, *, confidential: bool = False, text: str = TEXT,
                  review_rule: str = "relaxed") -> dict:
    """One person writes (through the token), verifies and signs off here: the project's review rule is
    ``relaxed`` unless a four-eyes guard asks for another (ADR 3 §5)."""
    member, owner = signed_in(app)
    pid = make_project(owner)
    token, created = agent_client(app, member, scopes=("projects:read", "projects:write", "read"),
                                  project_id=pid)
    paper, secret = held_paper(pid), held_paper(pid, confidential=True)
    with db.connection() as conn:
        refs.add(conn, pid, user_id=str(owner["id"]), paper_id=str(paper["id"]), key="k2")
        conn.execute("UPDATE projects SET review_rule = %s WHERE id = %s", (review_rule, pid))
    fid = add_file(fakes, pid, "main.tex", text)
    return {"member": member, "owner": owner, "token": token, "token_id": created["token"]["id"],
            "pid": pid, "fid": fid, "paper": paper, "secret": secret}


def tool(client, name, **args):
    return client.post(f"/api/v1/agent/tools/{name}", json=args)


SENTENCE = "Attention sentence 2 is what prior work reported \\cite{k2}."


def put_review(client, pid: str, cid: str, state: str = "verified", note: str | None = None):
    """``PUT …/claims/{cid}/review`` naming the fingerprint the client sees now (ADR 3 §6)."""
    listed = client.get(f"/api/projects/{pid}/claims")
    claims = listed.json() if listed.is_success else []
    seen = next((c["fingerprint"] for c in claims if c["id"] == cid), None)
    body = {"state": state, "fingerprint": seen} | ({"note": note} if note is not None else {})
    return client.put(f"/api/projects/{pid}/claims/{cid}/review", json=body)


def put_signoff(client, groups_url: str, gid: str, note: str = ""):
    """``PUT …/validation-groups/{gid}/signoff`` naming the group fingerprint the client sees now."""
    listed = client.get(groups_url).json()["groups"]
    seen = next(g["fingerprint"] for g in listed if g["id"] == gid)
    return client.put(f"{groups_url}/{gid}/signoff", json={"note": note, "fingerprint": seen})


def mark_body(fid: str, quote: str, note: str = "") -> dict:
    """``POST …/statements`` body marking the only occurrence of ``quote`` in the file."""
    from sqa_papers.writing import project as P

    with db.connection() as conn:
        start = P.read_text(conn, fid).index(quote)
    return {"file_id": fid, "start": start, "end": start + len(quote), "note": note}
