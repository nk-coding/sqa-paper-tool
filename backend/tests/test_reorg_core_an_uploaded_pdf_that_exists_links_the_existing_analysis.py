"""Guard (Postgres, REORG §1/§4): uploading a PDF the store already has (same sha256) links the
existing paper and analysis instead of analysing it again — unless that PDF is confidential to
another project; a PDF for a wanted project paper is queued for ingest."""
# ruff: noqa: F811

import uuid

from db_fixtures import app, temp_db, tiny_pdf  # noqa: F401
from reorg_core_support import member_with_project

from sqa_papers import db


def _ingest_jobs(paper_id: str) -> int:
    with db.connection() as conn:
        return conn.execute("SELECT count(*) AS n FROM jobs WHERE kind = 'ingest_file' "
                            "AND payload->>'paper_id' = %s", (str(paper_id),)).fetchone()["n"]


def _upload(client, project_id, pdf: bytes, **data):
    return client.post(f"/api/projects/{project_id}/papers/upload", data=data,
                       files={"file": ("p.pdf", pdf, "application/pdf")})


def test_the_same_public_pdf_in_another_project_reuses_the_analysis(app):
    """A PDF with a public identifier starts non-confidential, so another project may reuse it; one
    without starts confidential (decision 2026-12-11) and is analysed again elsewhere."""
    alice, _, a = member_with_project(app)
    bob, _, b = member_with_project(app)
    pdf = tiny_pdf(f"Shared paper arXiv:2503.{uuid.uuid4().int % 100000:05d}v1 [cs.CL]")
    first = _upload(alice, a["id"], pdf)
    assert first.status_code == 201, first.text
    paper_id = first.json()["id"]
    assert first.json()["created"] is True and _ingest_jobs(paper_id) == 1

    second = _upload(bob, b["id"], pdf)
    assert second.status_code == 201, second.text
    assert second.json()["id"] == paper_id and second.json()["reused"] is True
    assert second.json()["duplicate"] is True and _ingest_jobs(paper_id) == 1

    draft = tiny_pdf(f"Unpublished draft {uuid.uuid4().hex}")
    own = _upload(alice, a["id"], draft).json()
    assert own["confidential"] is True
    theirs = _upload(bob, b["id"], draft).json()
    assert theirs["id"] != own["id"] and theirs["reused"] is False


def test_a_pdf_confidential_elsewhere_is_analysed_again_for_the_new_project(app):
    alice, _, a = member_with_project(app)
    bob, _, b = member_with_project(app)
    pdf = tiny_pdf(f"Private draft {uuid.uuid4().hex}")
    mine = _upload(alice, a["id"], pdf).json()
    alice.patch(f"/api/projects/{a['id']}/papers/{mine['id']}", json={"confidential": True})

    theirs = _upload(bob, b["id"], pdf).json()
    assert theirs["id"] != mine["id"] and theirs["reused"] is False and _ingest_jobs(theirs["id"]) == 1


def test_a_wanted_paper_gets_its_pdf_and_is_queued(app):
    owner, _, project = member_with_project(app)
    arxiv = f"2501.{uuid.uuid4().int % 100000:05d}"
    paper = owner.post(f"/api/projects/{project['id']}/papers", json={"identifier": f"arXiv:{arxiv}"}).json()
    assert paper["state"] == "registered" and paper["wanted"] is True
    wanted = owner.get(f"/api/projects/{project['id']}/papers", params={"state": "wanted"}).json()
    assert [p["id"] for p in wanted] == [paper["id"]]

    up = _upload(owner, project["id"], tiny_pdf(f"A test paper   arXiv:{arxiv}v1  [cs.CL]"),
                 paper_id=paper["id"])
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
