"""Guard: ``.sqa/claims.json`` carries a claim's validation group by name (ADR 2 §8, §12). The export
names the group only for grouped claims; a pushed name joins that group (created if missing, names
case-insensitive), ``null`` ungroups, and a claim without the key keeps its group. Sign-offs never
come from a file."""
# ruff: noqa: F811

import json
import uuid

from db_fixtures import ready_paper, temp_db  # noqa: F401
from reorg_agents_support import hold
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.auth import users
from sqa_papers.writing import claims, groups, sidecar
from sqa_papers.writing.project import Who

TEXT = "Transformers replaced recurrence \\cite{vaswani}.\nAttention sentence 3 is central.\n"


def _setup(fakes):
    owner = users.create_user(f"g{uuid.uuid4().hex[:8]}", "password123")
    who = Who(project_id=make_project(owner), role="owner", user_id=str(owner["id"]))
    fid = add_file(fakes, who.project_id, "main.tex", TEXT)
    paper = ready_paper()
    hold(who.project_id, paper["id"])
    with db.connection() as conn:
        a = claims.create(conn, who, file_id=fid, start=0, end=TEXT.index("\n"),
                          evidence_refs=[{"paper": f"{paper['ref']}#s:1"}])
        b = claims.create(conn, who, file_id=fid, start=TEXT.index("Attention"), end=len(TEXT) - 1,
                          evidence_refs=[{"paper": f"{paper['ref']}#s:3"}])
        rq1 = groups.create(conn, who, "RQ1")
        groups.assign(conn, who, [a["id"]], rq1["id"])
    return who, str(a["id"]), str(b["id"]), str(rq1["id"])


def _groups_of(who) -> dict[str, str | None]:
    with db.connection() as conn:
        rows = conn.execute("SELECT c.id, g.name FROM claims c LEFT JOIN validation_groups g "
                            "ON g.id = c.group_id WHERE c.project_id = %s", (who.project_id,)).fetchall()
    return {str(r["id"]): r["name"] for r in rows}


def test_the_group_goes_out_by_name_and_comes_back_by_name(temp_db, fakes):
    who, a, b, _rq1 = _setup(fakes)
    with db.connection() as conn:
        doc = json.loads(sidecar.export_claims(conn, who.project_id))
    by_id = {c["id"]: c for c in doc["claims"]}
    assert by_id[a]["group"] == "RQ1" and "group" not in by_id[b]

    by_id[a]["group"] = None
    by_id[b]["group"] = "threats to validity"
    with db.connection() as conn:
        sidecar.import_claims(conn, who.project_id, json.dumps(doc).encode())
    assert _groups_of(who) == {a: None, b: "threats to validity"}

    del by_id[b]["group"]
    by_id[a]["group"] = "rq1"  # an existing group, any case
    with db.connection() as conn:
        sidecar.import_claims(conn, who.project_id, json.dumps(doc).encode())
        made = conn.execute("SELECT name, created_via, signoff_state FROM validation_groups "
                            "WHERE project_id = %s ORDER BY position", (who.project_id,)).fetchall()
    assert _groups_of(who) == {a: "RQ1", b: "threats to validity"}
    assert [(r["name"], r["created_via"], r["signoff_state"]) for r in made] == [
        ("RQ1", "user", "none"), ("threats to validity", "git", "none")]
