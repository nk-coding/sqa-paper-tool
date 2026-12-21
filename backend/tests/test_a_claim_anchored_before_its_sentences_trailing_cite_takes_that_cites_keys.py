"""Guard (docs/guide/verifying-claims.md, "Where links come from"): a claim on a sentence's words without its
trailing ``~\\cite{k}`` ("… are shallow~\\cite{k}." selected up to "shallow", as people and agents often
quote it) is a citation claim of ``k``, as the claim form proposes; ``link_evidence`` and reattaching
do the same. Cites inside the passage still win, and a claim asked to be free stays free."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import mark_body, setup_project, tool
from writing_fakes import fakes  # noqa: F401

LEAD = "Their assertions are often shallow"
OTHER = "Coverage rose by a third"
TEXT = ("\\documentclass{article}\n\\begin{document}\n" + LEAD + "~\\cite{k2}.\n"
        + OTHER + " in \\cite{k9} and later work.\n\\end{document}\n")


def _claim(s, cid: str) -> dict:
    return next(c for c in s["member"].get(f"/api/projects/{s['pid']}/claims").json() if c["id"] == cid)


def test_a_claim_without_its_trailing_cite_cites_what_its_sentence_cites(app, fakes):
    s = setup_project(app, fakes, text=TEXT)
    url = f"/api/projects/{s['pid']}/claims"
    made = s["member"].post(url, json=mark_body(s["fid"], LEAD))
    assert made.status_code == 201, made.text
    assert (made.json()["kind"], made.json()["cite_keys"]) == ("citation", ["k2"])

    evidence = [f"{s['paper']['ref']}#s:2"]
    linked = tool(s["token"], "link_evidence", path="main.tex", quote=OTHER, evidence=evidence)
    assert linked.status_code == 200, linked.text
    claim = _claim(s, linked.json()["claim"])
    assert (claim["kind"], claim["cite_keys"]) == ("citation", ["k9"])

    free = s["member"].post(url, json={**mark_body(s["fid"], "assertions are often"), "kind": "free"})
    assert (free.json()["kind"], free.json()["cite_keys"]) == ("free", [])

    moved = s["member"].put(f"{url}/{made.json()['id']}/anchor", json=mark_body(s["fid"], OTHER))
    assert moved.status_code == 200, moved.text
    assert _claim(s, made.json()["id"])["cite_keys"] == ["k9"]
