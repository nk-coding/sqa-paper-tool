"""Guard (ADR 3 §2 and "Existing verifications"): a database from before 020 holds a paper shared by two
projects, each with verified claims citing it and a signed group over them, all fingerprinted with the
old formula (``<paper id>#<item key>``, the shared row's id). 020 gives one holder a clone and moves its
evidence there; the data step of 022 must still recognise that holder's stored fingerprints (it
evaluates the old formula with the id the clone was split from), so after ``db.run_migrations`` both
projects' claims are ``verified`` and both groups ``signed``. A review that was already stale stays
``changed``, and the split map is gone afterwards."""
# ruff: noqa: F811

from __future__ import annotations

import importlib
from contextlib import contextmanager

import pytest
from paper_split_support import MIGRATION, before_020, new_project, one, shared_paper  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import anchored, claims, groups, review

step = importlib.import_module("sqa_papers.migrations.022_verification_binds_to_what_was_seen")


@pytest.fixture
def quotes_as_stored(monkeypatch):
    """Anchors resolve to their stored quote (no editor documents in the scratch database; the text
    layer is not what this guard is about) and the sentence around a claim is its quote."""

    def as_json(conn, project_id, anchor_ids):
        rows = conn.execute("SELECT id::text, quote FROM anchors WHERE id = ANY(%s::uuid[])",
                            (list(map(str, anchor_ids)),)).fetchall()
        return {r["id"]: {"id": r["id"], "quote": r["quote"], "state": "ok"} for r in rows}

    monkeypatch.setattr(anchored, "as_json", as_json)
    monkeypatch.setattr(review, "sentences", lambda conn, anchors: {})


def _claim(conn, project: str, quote: str, evidence: tuple[str, str, str], fp: str, group: str | None) -> str:
    anchor = one(conn, "INSERT INTO anchors (project_id, quote) VALUES (%s, %s) RETURNING id", project, quote)
    claim = one(conn, "INSERT INTO claims (project_id, anchor_id, kind, review_state, review_fingerprint, "
                "check_fingerprint, group_id) VALUES (%s, %s, 'citation', 'verified', %s, %s, %s) "
                "RETURNING id::text", project, anchor["id"], fp, fp, group)["id"]
    conn.execute("INSERT INTO claim_evidence (claim_id, paper_id, item_key, file_id) VALUES (%s, %s, %s, %s)",
                 (claim, *evidence))
    return claim


def _holder(conn, project: str, paper: str, file: str) -> dict:
    """Link, a group signed over two claims verified under the old formula, and a claim whose review
    was already stale; returns the claim ids by role."""
    conn.execute("INSERT INTO project_papers (project_id, paper_id, source) VALUES (%s, %s, 'search')",
                 (project, paper))
    group = one(conn, "INSERT INTO validation_groups (project_id, name, position, created_via, "
                "signoff_state) VALUES (%s, 'RQ1', 0, 'user', 'signed') RETURNING id::text", project)["id"]
    lines, out = [], {"group": group}
    for role, key in (("a", "s:1"), ("b", "sec:1")):
        quote = f"Prior work {role} reported it \\cite{{k}}. % checked"
        old = step.old_fingerprint(quote, [f"{paper}#{key}"])
        out[role] = _claim(conn, project, quote, (paper, key, file), old, group)
        lines.append((out[role], old, "verified"))
    conn.execute("UPDATE validation_groups SET signoff_fingerprint = %s WHERE id = %s",
                 (step.old_group_fingerprint(lines), group))
    out["stale"] = _claim(conn, project, "Since rewritten.", (paper, "s:1", file), "stale", None)
    return out


def _migrate(conn, monkeypatch) -> list[str]:
    """``db.run_migrations`` on the scratch database, which has applied everything before 020."""

    @contextmanager
    def scratch():
        yield conn

    monkeypatch.setattr(db, "connection", scratch)
    conn.execute("CREATE TABLE schema_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL "
                 "DEFAULT now())")
    conn.execute("INSERT INTO schema_migrations (name) SELECT unnest(%s::text[])",
                 ([p.name for p in db.migration_files() if p.name < MIGRATION],))
    conn.commit()
    applied = db.run_migrations()
    conn.commit()
    return applied


def test_both_holders_of_a_split_paper_keep_verified_claims_and_signed_groups(before_020, quotes_as_stored,
                                                                              monkeypatch):
    conn = before_020
    user = one(conn, "INSERT INTO users (username, password_hash, role) VALUES ('u', 'x', 'member') "
               "RETURNING id::text")["id"]
    a, b = new_project(conn, user, "Alpha"), new_project(conn, user, "Beta")
    paper, file = shared_paper(conn)
    held = {a: _holder(conn, a, paper, file), b: _holder(conn, b, paper, file)}
    conn.commit()

    applied = _migrate(conn, monkeypatch)
    # Data steps run after every SQL file, so they see the final schema.
    sql_done = max(i for i, name in enumerate(applied) if name.endswith(".sql"))
    assert applied.index(MIGRATION) < applied.index("022_verification_binds_to_what_was_seen.sql")
    assert sql_done < applied.index("022_verification_binds_to_what_was_seen.py")

    owners = conn.execute("SELECT DISTINCT p.project_id::text FROM claim_evidence e "
                          "JOIN papers p ON p.id = e.paper_id WHERE p.id <> %s", (paper,)).fetchall()
    assert len(owners) == 1  # one holder's evidence now names a clone
    for project, ids in held.items():
        status = {c["id"]: c["review"]["status"] for c in claims.list_claims(conn, project)}
        assert status == {ids["a"]: "verified", ids["b"]: "verified", ids["stale"]: "changed"}, project
        signed = groups.list_groups(conn, project)["groups"]
        assert [g["signoff"]["status"] for g in signed] == ["signed"], project
        due = conn.execute("SELECT id::text FROM claims WHERE project_id = %s "
                           "AND check_fingerprint IS DISTINCT FROM review_fingerprint", (project,)).fetchall()
        assert due == []  # every check moved with its review: no re-check is due
    assert one(conn, "SELECT to_regclass('paper_split_clones') AS t")["t"] is None
