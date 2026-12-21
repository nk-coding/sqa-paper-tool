"""Guard (``projects.copying``; docs/develop/claim-verification.md, "Project copies"): copied paper evidence
keeps its key, quote, locator and state. Evidence a re-analysis lost (``lost:<old key>``) is lost in the
copy too, pinned to what it cited; a project holding such a row used to fail to copy at all, because the
row arrived as ``current`` under a lost key (constraint ``claim_evidence_lost_key``)."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from groups_support import two_claims
from reanalysis_support import analysis, reanalyse, vary
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db


def _evidence(pid: str) -> list[dict]:
    """What the project's evidence rows cite, by paper ref and file version (ids differ in a copy)."""
    with db.connection() as conn:
        return conn.execute(
            "SELECT a.quote AS claim, p.ref, f.version, e.item_key, e.quote, e.locator, e.state, e.note "
            "FROM claim_evidence e JOIN claims c ON c.id = e.claim_id JOIN anchors a ON a.id = c.anchor_id "
            "JOIN papers p ON p.id = e.paper_id LEFT JOIN paper_files f ON f.id = e.file_id "
            "WHERE c.project_id = %s ORDER BY a.quote, p.ref, e.item_key", (str(pid),)).fetchall()


def _copy(client: TestClient, pid: str) -> str:
    made = client.post(f"/api/projects/{pid}/copy", json={"title": "Copy"})
    assert made.status_code == 201, made.text
    return made.json()["id"]


def _shown(client: TestClient, pid: str) -> dict[str, list[tuple]]:
    claims = client.get(f"/api/projects/{pid}/claims").json()
    return {c["anchor"]["quote"]: sorted((e["address"], e["state"], e["text"]) for e in c["evidence"])
            for c in claims}


@pytest.mark.parametrize("fakes", ["real"], indirect=True)  # a copy needs the real files and anchors
def test_a_project_with_lost_evidence_is_copied_with_that_evidence_still_lost(app, fakes, monkeypatch):
    s = two_claims(app, fakes)
    file_id = s["paper"]["current_file_id"]
    old = vary(file_id)
    reanalyse(monkeypatch, file_id, analysis([t for n, t in enumerate(old) if n != 2]))
    before, shown = _evidence(s["pid"]), _shown(s["member"], s["pid"])
    (lost,) = [r for r in before if r["state"] == "lost"]
    assert (lost["item_key"], lost["quote"], lost["locator"]["page"]) == ("lost:s:2", old[2], 1)
    current = [r for r in before if r["state"] == "current"]
    assert current and all(r["quote"] and r["locator"] for r in current)

    copy = _copy(s["member"], s["pid"])

    assert _evidence(copy) == before
    assert _shown(s["member"], copy) == shown
    assert _evidence(s["pid"]) == before  # the original is untouched
