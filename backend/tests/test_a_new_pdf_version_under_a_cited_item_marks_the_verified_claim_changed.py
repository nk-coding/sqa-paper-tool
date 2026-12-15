"""Guard (ADR 3 §6, review H6): a paper evidence key names the evidence file by its sha256
(``<paper id>#<item key>=<sha256>``), as source spans already do. When the same address is linked
again after a new PDF version became current, the evidence moves to the new file and a verified claim
citing it shows ``changed``: nobody verified what the new file says."""
# ruff: noqa: F811

import uuid

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import SENTENCE, put_review, setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import review


def _new_version(paper: dict) -> str:
    """A second analysed file of the paper with the same item keys (other text), made current."""
    with db.connection() as conn:
        new = conn.execute(
            "INSERT INTO paper_files (paper_id, sha256, size, page_count, version, status) "
            "VALUES (%s, %s, 1, 1, 2, 'ready') RETURNING id, sha256",
            (paper["id"], uuid.uuid4().hex * 2)).fetchone()
        conn.execute(
            "INSERT INTO items (file_id, paper_id, kind, key, ordinal, label, text, locator, section_key) "
            "SELECT %s, paper_id, kind, key, ordinal, label, 'Swapped: ' || text, locator, section_key "
            "FROM items WHERE file_id = %s", (new["id"], paper["current_file_id"]))
        conn.execute("UPDATE papers SET current_file_id = %s WHERE id = %s", (new["id"], paper["id"]))
    return new["sha256"]


def _claim(s, cid: str) -> dict:
    return next(c for c in s["member"].get(f"/api/projects/{s['pid']}/claims").json() if c["id"] == cid)


def test_relinking_the_same_address_to_a_new_pdf_version_turns_the_review_changed(app, fakes):
    s = setup_project(app, fakes)
    address = f"{s['paper']['ref']}#s:2"
    linked = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE, evidence=[address])
    cid = linked.json()["claim"]
    with db.connection() as conn:
        [key] = review.evidence_keys(conn, [cid])[cid]
        old_sha = conn.execute("SELECT sha256 FROM paper_files WHERE id = %s",
                               (s["paper"]["current_file_id"],)).fetchone()["sha256"]
    assert key == f"{s['paper']['id']}#s:2={old_sha}"
    assert put_review(s["member"], s["pid"], cid).status_code == 200
    before = _claim(s, cid)["fingerprint"]

    new_sha = _new_version(s["paper"])
    assert _claim(s, cid)["review"]["status"] == "verified"  # the link still names the reviewed file
    relinked = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE, evidence=[address])
    assert relinked.status_code == 200 and relinked.json()["claim"] == cid
    after = _claim(s, cid)
    assert after["fingerprint"] != before and after["review"]["status"] == "changed"
    with db.connection() as conn:
        assert review.evidence_keys(conn, [cid])[cid] == [f"{s['paper']['id']}#s:2={new_sha}"]
