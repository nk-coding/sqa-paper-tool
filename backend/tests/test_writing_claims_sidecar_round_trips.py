"""Guard: ``.sqa/claims.json`` round-trips — export, wipe, import gives the same claims (ids,
anchors, cite keys, evidence) and the same file again; claims missing from a pushed file are kept
unless the file lists them under ``deleted``; status never comes from the file."""
# ruff: noqa: F811

import json
import uuid

from db_fixtures import ready_paper, temp_db  # noqa: F401
from reorg_agents_support import hold
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.auth import users
from sqa_papers.writing import claims, sidecar
from sqa_papers.writing.project import Who

TEXT = (
    "Transformers replaced recurrence \\cite{vaswani}. They scale well.\nAttention sentence 3 is central.\n"
)


def _project(fakes):
    owner = users.create_user(f"s{uuid.uuid4().hex[:8]}", "password123")
    pid = make_project(owner)
    fid = add_file(fakes, pid, "main.tex", TEXT)
    return Who(project_id=pid, role="owner", user_id=str(owner["id"])), fid


def _claims(fakes, who, fid, paper):
    hold(who.project_id, paper["id"])
    first_end = TEXT.index(".") + 1
    second = TEXT.index("Attention")
    with db.connection() as conn:
        a = claims.create(
            conn,
            who,
            file_id=fid,
            start=0,
            end=first_end,
            evidence_refs=[{"paper": f"{paper['ref']}#s:1", "note": "main"}],
        )
        b = claims.create(
            conn,
            who,
            file_id=fid,
            start=second,
            end=len(TEXT) - 1,
            note="free one",
            evidence_refs=[{"paper": paper["ref"], "item_key": "s:3"}],
        )
    return a, b


def test_export_then_import_reproduces_the_claims(temp_db, fakes):
    who, fid = _project(fakes)
    paper = ready_paper()
    a, b = _claims(fakes, who, fid, paper)
    assert (a["kind"], a["cite_keys"], b["kind"]) == ("citation", ["vaswani"], "free")
    with db.connection() as conn:
        data = sidecar.export_claims(conn, who.project_id)
        conn.execute("UPDATE claims SET status = 'supported' WHERE id = %s", (a["id"],))
        exported_with_status = sidecar.export_claims(conn, who.project_id)
        conn.execute("DELETE FROM anchors WHERE project_id = %s", (who.project_id,))
        assert sidecar.export_claims(conn, who.project_id) is None
        counts = sidecar.import_claims(conn, who.project_id, exported_with_status)
        again = sidecar.export_claims(conn, who.project_id)
    assert counts == {"created": 2, "updated": 0, "skipped": 0, "deleted": 0}
    assert again == data  # status 'supported' was not taken from the file
    doc = json.loads(data)
    assert [c["id"] for c in doc["claims"]] == sorted([str(a["id"]), str(b["id"])])
    by_id = {c["id"]: c for c in doc["claims"]}
    # evidence notes are internal: the sidecar carries the address only
    assert by_id[str(a["id"])]["evidence"] == [{"address": f"{paper['ref']}#s:1", "note": ""}]
    assert by_id[str(a["id"])]["anchor"]["quote"] == "Transformers replaced recurrence \\cite{vaswani}."
    assert by_id[str(b["id"])]["anchor"]["path"] == "main.tex"


def test_missing_claims_are_kept_and_listed_deletions_applied(temp_db, fakes):
    who, fid = _project(fakes)
    paper = ready_paper()
    a, b = _claims(fakes, who, fid, paper)
    with db.connection() as conn:
        doc = json.loads(sidecar.export_claims(conn, who.project_id))
        only_a = [c for c in doc["claims"] if c["id"] == str(a["id"])]
        only_a[0]["note"] = "edited in git"
        only_a[0]["evidence"] = [{"address": f"{paper['ref']}#s:2"}, {"address": f"{paper['ref']}#s:999"}]
        new = {**only_a[0], "id": "", "anchor": {"path": "main.tex", "quote": "They scale well."}}
        push = {"version": 1, "claims": [only_a[0], new], "deleted": []}
        counts = sidecar.import_claims(conn, who.project_id, json.dumps(push).encode())
        ids = {str(c["id"]): c for c in claims.list_claims(conn, who.project_id)}
        assert counts == {"created": 1, "updated": 1, "skipped": 0, "deleted": 0}
        assert str(b["id"]) in ids  # missing from the file: kept
        assert ids[str(a["id"])]["note"] == "edited in git"
        assert [e["item_key"] for e in ids[str(a["id"])]["evidence"]] == ["s:2"]  # s:999 does not exist
        push = {"version": 1, "claims": [], "deleted": [str(b["id"])]}
        assert sidecar.import_claims(conn, who.project_id, json.dumps(push).encode())["deleted"] == 1
        assert str(b["id"]) not in {str(c["id"]) for c in claims.list_claims(conn, who.project_id)}
