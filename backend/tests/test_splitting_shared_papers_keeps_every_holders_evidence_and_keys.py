"""Guard (Postgres, ADR 3 §2 migration): 020 splits every paper row held by several projects into one
row per project. The first holder keeps the row; every other holder gets a clone with the metadata as
last seen, the aliases, every file version (same sha256) with a copy of its analysis, and its link,
bibliography keys, claim evidence (on the clone's file version), chats and audit rows move along. Each
split is recorded in ``paper_split_clones`` for the data step of 022."""
# ruff: noqa: F811

from __future__ import annotations

import psycopg
import pytest
from paper_split_support import MIGRATION, before_020, new_project, one, shared_paper  # noqa: F401

from sqa_papers import db


def _holder(conn, project: str, paper: str, file: str, key: str, user: str) -> str:
    """Link, managed key, one claim citing s:1, a chat over the paper and an audit row; returns the claim."""
    conn.execute(
        "INSERT INTO project_papers (project_id, paper_id, source) VALUES (%s, %s, 'search')",
        (project, paper),
    )
    conn.execute(
        "INSERT INTO project_bib_keys (project_id, key, paper_id, source) VALUES (%s, %s, %s, 'managed')",
        (project, key, paper),
    )
    anchor = one(conn, "INSERT INTO anchors (project_id, quote) VALUES (%s, 'q') RETURNING id", project)
    claim = str(
        one(
            conn,
            "INSERT INTO claims (project_id, anchor_id, kind) VALUES (%s, %s, 'citation') RETURNING id",
            project,
            anchor["id"],
        )["id"]
    )
    conn.execute(
        "INSERT INTO claim_evidence (claim_id, paper_id, item_key, file_id) VALUES (%s, %s, 's:1', %s)",
        (claim, paper, file),
    )
    conn.execute(
        "INSERT INTO chats (owner_id, project_id, paper_ids) VALUES (%s, %s, %s)", (user, project, [paper])
    )
    conn.execute(
        "INSERT INTO audit_log (user_id, tool, paper_id, project_id) VALUES (%s, 'read', %s, %s)",
        (user, paper, project),
    )
    return claim


def test_every_holder_keeps_its_row_evidence_keys_and_analysis(before_020):
    conn = before_020
    user = str(
        one(
            conn, "INSERT INTO users (username, password_hash, role) VALUES ('u', 'x', 'member') RETURNING id"
        )["id"]
    )
    a, b = new_project(conn, user, "Alpha"), new_project(conn, user, "Beta")
    paper, file = shared_paper(conn)
    claims = {
        a: _holder(conn, a, paper, file, "alpha2020", user),
        b: _holder(conn, b, paper, file, "beta2020", user),
    }
    conn.commit()

    conn.execute((db.MIGRATIONS_DIR / MIGRATION).read_text(encoding="utf-8"))
    conn.commit()

    rows = {
        r["project_id"]: r
        for r in conn.execute(
            "SELECT pp.project_id::text, p.id::text, p.ref, p.title, p.doi, p.project_id::text AS owner, "
            "p.current_file_id::text AS file FROM project_papers pp JOIN papers p ON p.id = pp.paper_id"
        )
    }
    # both links were made in one transaction (same added_at): either holder may keep the original row
    assert set(rows) == {a, b} and paper in {rows[a]["id"], rows[b]["id"]} and rows[a]["id"] != rows[b]["id"]
    for project, row in rows.items():
        assert row["owner"] == project and row["ref"] == "doi:10.5555/x" and row["title"] == "Shared title"
        key = one(conn, "SELECT paper_id::text FROM project_bib_keys WHERE project_id = %s", project)
        assert key["paper_id"] == row["id"]
        ev = one(
            conn,
            "SELECT paper_id::text, file_id::text FROM claim_evidence WHERE claim_id = %s",
            claims[project],
        )
        assert ev == {"paper_id": row["id"], "file_id": row["file"]}
        assert one(conn, "SELECT paper_ids::text[] AS p FROM chats WHERE project_id = %s", project)["p"] == [
            row["id"]
        ]
        assert (
            one(conn, "SELECT paper_id::text FROM audit_log WHERE project_id = %s", project)["paper_id"]
            == row["id"]
        )
        f = one(conn, "SELECT sha256, version FROM paper_files WHERE id = %s", row["file"])
        assert f == {"sha256": "ab" * 32, "version": 1}
        items = conn.execute(
            "SELECT i.key, p.key AS parent, i.paper_id::text FROM items i LEFT JOIN items p "
            "ON p.id = i.parent_id WHERE i.file_id = %s ORDER BY i.key",
            (row["file"],),
        ).fetchall()
        assert [(i["key"], i["parent"], i["paper_id"]) for i in items] == [
            ("s:1", "sec:1", row["id"]),
            ("sec:1", None, row["id"]),
        ]
        chunk = one(
            conn,
            "SELECT array(SELECT k.key FROM unnest(c.item_ids) u(id) JOIN items k ON k.id = u.id)"
            " AS keys FROM chunks c WHERE c.file_id = %s",
            row["file"],
        )
        assert chunk["keys"] == ["s:1"]
        aliases = {
            r["alias"]
            for r in conn.execute("SELECT alias FROM paper_aliases WHERE paper_id = %s", (row["id"],))
        }
        assert aliases == {"doi:10.5555/x", "title:shared title"}
    assert one(conn, "SELECT count(*) AS n FROM item_links")["n"] == 2

    other = b if rows[a]["id"] == paper else a  # the holder that got the clone
    split = conn.execute("SELECT clone_id::text, original_id::text, project_id::text FROM paper_split_clones")
    assert split.fetchall() == [{"clone_id": rows[other]["id"], "original_id": paper, "project_id": other}]
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "INSERT INTO project_papers (project_id, paper_id, source) VALUES (%s, %s, 'search')",
            (other, paper),
        )
    conn.rollback()
