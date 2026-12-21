"""Guard (Postgres, ADR 3 §2): an uploaded PDF always lands on the uploading project's own row. The
same bytes in another project make another row; only the analysis is reused (copied by sha256, no
second pipeline run). Identifiers inside the PDF are suggestions: they never bind the upload to an
existing row, never count as a public identifier (the upload starts confidential) and placeholders
are dropped. Another project's paper id is refused as an upload target."""
# ruff: noqa: F811

import uuid

from db_fixtures import app, temp_db, tiny_pdf  # noqa: F401
from psycopg.types.json import Jsonb
from reorg_core_support import member_with_project

from sqa_papers import db
from sqa_papers.ingest import handlers
from sqa_papers.ingest.model import Header


def _ingest_jobs(paper_id: str) -> int:
    with db.connection() as conn:
        return conn.execute(
            "SELECT count(*) AS n FROM jobs WHERE kind = 'ingest_file' AND payload->>'paper_id' = %s",
            (str(paper_id),),
        ).fetchone()["n"]


def _upload(client, project_id, pdf: bytes, **data):
    return client.post(
        f"/api/projects/{project_id}/papers/upload",
        data=data,
        files={"file": ("p.pdf", pdf, "application/pdf")},
    )


def _analyse(file_id: str, paper_id: str) -> None:
    """Pretend the pipeline analysed the file: a section, two sentences, a link and a chunk."""
    with db.connection() as conn:
        sec = conn.execute(
            "INSERT INTO items (file_id, paper_id, kind, key, ordinal, text, locator) VALUES "
            "(%s, %s, 'section', 'sec:1', 0, 'Intro', %s) RETURNING id",
            (file_id, paper_id, Jsonb({"page": 1, "rects": []})),
        ).fetchone()["id"]
        ids = [
            conn.execute(
                "INSERT INTO items (file_id, paper_id, kind, key, ordinal, text, parent_id) VALUES "
                "(%s, %s, 'sentence', %s, %s, %s, %s) RETURNING id",
                (file_id, paper_id, f"s:{i}", i + 1, f"Sentence {i}.", sec),
            ).fetchone()["id"]
            for i in range(2)
        ]
        conn.execute(
            "INSERT INTO item_links (src_id, dst_id, kind) VALUES (%s, %s, 'in_section')", (ids[0], sec)
        )
        conn.execute(
            "INSERT INTO chunks (file_id, paper_id, section_key, text, item_ids) VALUES "
            "(%s, %s, 'sec:1', 'Sentence 0. Sentence 1.', %s)",
            (file_id, paper_id, ids),
        )
        conn.execute(
            "UPDATE paper_files SET status = 'ready', processed_at = now() WHERE id = %s", (file_id,)
        )


def _analysis(file_id: str) -> dict:
    with db.connection() as conn:
        items = conn.execute(
            "SELECT i.key, i.paper_id, p.key AS parent FROM items i LEFT JOIN items p "
            "ON p.id = i.parent_id WHERE i.file_id = %s ORDER BY i.key",
            (file_id,),
        ).fetchall()
        links = conn.execute(
            "SELECT count(*) AS n FROM item_links l JOIN items i ON i.id = l.src_id WHERE i.file_id = %s",
            (file_id,),
        ).fetchone()["n"]
        chunk = conn.execute(
            "SELECT array(SELECT k.key FROM unnest(c.item_ids) u(id) JOIN items k ON k.id = u.id)"
            " AS keys FROM chunks c WHERE c.file_id = %s",
            (file_id,),
        ).fetchone()
    return {
        "items": [(r["key"], r["parent"]) for r in items],
        "papers": {str(r["paper_id"]) for r in items},
        "links": links,
        "chunk": chunk and chunk["keys"],
    }


def test_the_same_pdf_in_another_project_is_its_own_row_with_a_copy_of_the_analysis(app, monkeypatch):
    monkeypatch.setattr(handlers.pipeline, "read_header", lambda _path, **_kw: Header())
    alice, _, a = member_with_project(app)
    bob, _, b = member_with_project(app)
    pdf = tiny_pdf(f"Shared paper arXiv:2503.{uuid.uuid4().int % 100000:05d}v1 [cs.CL]")
    first = _upload(alice, a["id"], pdf).json()
    _analyse(first["file_id"], first["id"])

    second = _upload(bob, b["id"], pdf)
    assert second.status_code == 201, second.text
    mine = second.json()
    assert mine["id"] != first["id"] and mine["file_id"] != first["file_id"]
    assert mine["reused"] is False and mine["created"] is True and _ingest_jobs(mine["id"]) == 1
    with db.connection() as conn:
        row = conn.execute(
            "SELECT id, paper_id, sha256 FROM paper_files WHERE id = %s", (mine["file_id"],)
        ).fetchone()
    assert handlers.reuse_analysis(str(row["id"]), row) is not None

    theirs, copied = _analysis(first["file_id"]), _analysis(mine["file_id"])
    assert copied["items"] == theirs["items"] and copied["links"] == theirs["links"] == 1
    assert copied["chunk"] == theirs["chunk"] == ["s:0", "s:1"]
    assert copied["papers"] == {mine["id"]} and theirs["papers"] == {first["id"]}
    got = bob.get(f"/api/projects/{b['id']}/papers/{mine['id']}").json()
    assert got["state"] == "ready" and got["current_file_id"] == mine["file_id"]

    again = _upload(bob, b["id"], pdf).json()  # the same bytes in the same project: the same row
    assert again["id"] == mine["id"] and again["duplicate"] is True


def test_identifiers_in_a_pdf_are_suggestions_and_the_upload_starts_confidential(app):
    alice, _, a = member_with_project(app)
    doi = f"10.5555/cited.{uuid.uuid4().hex[:8]}"
    held = alice.post(f"/api/projects/{a['id']}/papers", json={"identifier": doi}).json()
    draft = tiny_pdf(f"Draft citing doi:{doi} with template DOI 10.1145/nnnnnnn.nnnnnnn")
    up = _upload(alice, a["id"], draft)
    assert up.status_code == 201, up.text
    row = up.json()
    assert row["id"] != held["id"] and row["confidential"] is True
    assert row["doi"] is None and row["ref"].startswith("sqa:")
    assert row["metadata"]["suggested"] == {"doi": doi}
    assert alice.get(f"/api/projects/{a['id']}/papers/{held['id']}").json()["current_file_id"] is None


def test_another_projects_paper_is_no_upload_target(app):
    alice, _, a = member_with_project(app)
    bob, _, b = member_with_project(app)
    theirs = alice.post(f"/api/projects/{a['id']}/papers", json={"identifier": f"10.5555/{uuid.uuid4().hex}"})
    attempt = _upload(bob, b["id"], tiny_pdf("Replacement"), paper_id=theirs.json()["id"])
    assert attempt.status_code in (404, 422)
    assert (
        alice.get(f"/api/projects/{a['id']}/papers/{theirs.json()['id']}").json()["current_file_id"] is None
    )


def test_a_wanted_paper_gets_its_pdf_and_is_queued(app):
    owner, _, project = member_with_project(app)
    arxiv = f"2501.{uuid.uuid4().int % 100000:05d}"
    paper = owner.post(f"/api/projects/{project['id']}/papers", json={"identifier": f"arXiv:{arxiv}"}).json()
    assert paper["state"] == "registered" and paper["wanted"] is True
    wanted = owner.get(f"/api/projects/{project['id']}/papers", params={"state": "wanted"}).json()
    assert [p["id"] for p in wanted] == [paper["id"]]

    up = _upload(
        owner, project["id"], tiny_pdf(f"A test paper   arXiv:{arxiv}v1  [cs.CL]"), paper_id=paper["id"]
    )
    assert up.status_code == 201, up.text
    assert up.json()["id"] == paper["id"] and up.json()["state"] == "pdf_uploaded"
    assert _ingest_jobs(paper["id"]) == 1
    assert owner.get(f"/api/projects/{project['id']}/papers", params={"state": "wanted"}).json() == []


def test_bibtex_import_registers_missing_papers_in_the_project(app):
    owner, _, project = member_with_project(app)
    tag = uuid.uuid4().hex[:6]
    bib = f"""
@article{{vaswani{tag}, title = {{Attention Is All You Need {tag}}}, author = {{Vaswani, Ashish}},
  year = {{2017}}, doi = {{10.5555/attn.{tag}}} }}
@misc{{devlin{tag}, title = {{BERT {tag}}}, author = {{Devlin, Jacob}}, year = {{2018}},
  eprint = {{1810.{uuid.uuid4().int % 100000:05d}}}, archivePrefix = {{arXiv}} }}
"""
    base = f"/api/projects/{project['id']}/papers"
    preview = owner.post(f"{base}/bibtex/preview", json={"text": bib})
    assert preview.status_code == 200 and {r["match"] for r in preview.json()["rows"]} == {"new"}
    done = owner.post(f"{base}/bibtex/import", json={"text": bib})
    assert done.status_code == 200 and done.json()["added"] == 2, done.text
    listed = owner.get(base).json()
    assert {p["bibtex_key"] for p in listed} == {f"vaswani{tag}", f"devlin{tag}"}
    assert {p["source"] for p in listed} == {"bibtex"} and all(p["wanted"] for p in listed)
