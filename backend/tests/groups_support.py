"""Helpers for the validation-group guards: the ``verify_support`` project with two linked claims, and
short calls for the group routes."""

from __future__ import annotations

from fastapi.testclient import TestClient
from verify_support import SENTENCE, setup_project, tool

from sqa_papers import db

OTHER = "We build a new tool."


def link(s, quote: str, *addresses: str) -> str:
    out = tool(s["token"], "link_evidence", path="main.tex", quote=quote, evidence=list(addresses))
    assert out.status_code == 200, out.text
    return out.json()["claim"]


def two_claims(app, fakes) -> dict:
    """A project with claims ``a`` (open paper evidence) and ``b`` (open + confidential evidence)."""
    s = setup_project(app, fakes)
    s["a"] = link(s, SENTENCE, f"{s['paper']['ref']}#s:2")
    s["b"] = link(s, OTHER, f"{s['paper']['ref']}#s:3", f"{s['secret']['ref']}#s:4")
    s["groups"] = f"/api/projects/{s['pid']}/validation-groups"
    return s


def make_group(s, name: str, client: TestClient | None = None) -> str:
    made = (client or s["member"]).post(s["groups"], json={"name": name})
    assert made.status_code == 201, made.text
    return made.json()["id"]


def assign(s, group_id: str | None, *claim_ids: str) -> None:
    out = s["member"].post(s["groups"] + "/assign", json={"claims": list(claim_ids), "group_id": group_id})
    assert out.status_code == 200, out.text


def verify(s, *claim_ids: str) -> None:
    for cid in claim_ids:
        done = s["member"].put(f"/api/projects/{s['pid']}/claims/{cid}/review", json={"state": "verified"})
        assert done.status_code == 200, done.text


def group(s, group_id: str, client: TestClient | None = None) -> dict:
    listed = (client or s["member"]).get(s["groups"])
    assert listed.status_code == 200, listed.text
    return next(g for g in listed.json()["groups"] if g["id"] == group_id)


def guest(app, s, role: str = "editor") -> TestClient:
    from sqa_papers.projects import share

    with db.connection() as conn:
        made = share.create_link(conn, s["pid"], role, "guests", None, str(s["owner"]["id"]))
    return TestClient(app, headers={"X-Share-Token": made["token"], "X-Guest-Name": "Gast"})


def call(client: TestClient, tool_name: str, **args):
    """An agent tool call (``verify_support.tool`` takes ``name`` itself; group tools have a ``name``)."""
    return client.post(f"/api/v1/agent/tools/{tool_name}", json=args)
