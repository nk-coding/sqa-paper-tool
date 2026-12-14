"""Helpers for the source guards (ADR 2): the verify project of ``verify_support`` plus a code upload,
a claim on its sentence and the calls the guards repeat."""

from __future__ import annotations

from fastapi.testclient import TestClient
from verify_support import SENTENCE, setup_project, tool

from sqa_papers import db
from sqa_papers.projects import share
from sqa_papers.writing import claims
from sqa_papers.writing.project import Who

CODE = "".join(f"line {n} of the evaluation script\n" for n in range(1, 7))
__all__ = ["CODE", "SENTENCE", "claim", "claim_on_sentence", "guest", "setup", "tool", "upload", "verify"]


def setup(app, fakes) -> dict:
    return setup_project(app, fakes)


def upload(client: TestClient, pid: str, text: str, name: str = "eval.py", key: str | None = None):
    data = {"key": key} if key else {}
    return client.post(f"/api/projects/{pid}/sources/upload", files={"file": (name, text.encode())},
                       data=data)


def claim_on_sentence(s: dict, evidence: list[str], sentence: str = SENTENCE) -> str:
    """A claim on a sentence of the verify project (default: the cited one) with ``evidence``
    (addresses), made by its owner."""
    start = fakes_text(s).index(sentence)
    with db.connection() as conn:
        made = claims.create(conn, Who(project_id=s["pid"], role="owner", user_id=str(s["owner"]["id"])),
                             file_id=s["fid"], start=start, end=start + len(sentence),
                             evidence_refs=[{"paper": a} for a in evidence])
    return str(made["id"])


def fakes_text(s: dict) -> str:
    with db.connection() as conn:
        from sqa_papers.writing import project as P

        return P.read_text(conn, s["fid"])


def claim(client: TestClient, s: dict, cid: str) -> dict:
    found = client.get(f"/api/projects/{s['pid']}/claims")
    assert found.status_code == 200, found.text
    return next(c for c in found.json() if c["id"] == cid)


def verify(s: dict, cid: str) -> None:
    done = s["member"].put(f"/api/projects/{s['pid']}/claims/{cid}/review", json={"state": "verified"})
    assert done.status_code == 200, done.text


def guest(app, s: dict, role: str = "editor") -> TestClient:
    with db.connection() as conn:
        link = share.create_link(conn, s["pid"], role, "guests", None, str(s["owner"]["id"]))
    return TestClient(app, headers={"X-Share-Token": link["token"], "X-Guest-Name": "Gast"})
