"""Guard (Postgres, docs/develop/ingest.md, "Identical files share their analysis"): a paper whose PDF was
analysed before, in another project, gets its title, authors and year like any other upload. They are read
off its own PDF, never taken from the other project's row, and never replace what its own project entered.
An unreachable GROBID is retried before anything is copied; on the last attempt the paper goes without."""
# ruff: noqa: F811

import uuid

import httpx
import pytest
from db_fixtures import app, temp_db, tiny_pdf  # noqa: F401
from reanalysis_support import analysis
from reorg_core_support import member_with_project

from sqa_papers import db, jobs
from sqa_papers.ingest import grobid, handlers, pipeline
from sqa_papers.ingest.model import Header

TEI = """<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc>
<titleStmt><title level="a" type="main">Printed Title</title></titleStmt>
<publicationStmt><date type="published" when="2023-08-02">2 Aug 2023</date></publicationStmt>
<sourceDesc><biblStruct><analytic><author><persName><forename type="first">Ada</forename>
<surname>Lovelace</surname></persName></author></analytic><monogr/></biblStruct></sourceDesc>
</fileDesc></teiHeader></TEI>"""


def _upload(client, project_id, pdf: bytes) -> dict:
    up = client.post(f"/api/projects/{project_id}/papers/upload",
                     files={"file": ("p.pdf", pdf, "application/pdf")})
    assert up.status_code == 201, up.text
    return up.json()


@pytest.fixture()
def second_upload(app, monkeypatch):
    """Bob's upload of a PDF that Alice's project has analysed and renamed; ``(client, project, paper)``."""
    alice, _, a = member_with_project(app)
    bob, _, b = member_with_project(app)
    pdf = tiny_pdf(f"Shared {uuid.uuid4().hex}")
    first = _upload(alice, a["id"], pdf)
    done = analysis(["One sentence."])
    done.header = Header(title="Printed Title")
    monkeypatch.setattr(pipeline, "analyse", lambda _path, **_kw: done)
    handlers.ingest_file({"file_id": first["file_id"]})
    with db.connection() as conn:
        conn.execute("UPDATE papers SET title = 'Alice''s private title' WHERE id = %s", (first["id"],))
    monkeypatch.setattr(pipeline, "analyse", lambda *_a, **_k: pytest.fail("the analysis is reused"))
    return bob, b, _upload(bob, b["id"], pdf)


def _grobid(monkeypatch, outcome) -> list[str]:
    """GROBID answers the TEI, or fails with ``outcome``; returns the addresses asked."""
    asked: list[str] = []

    def post(url, **_kw):
        asked.append(url)
        if isinstance(outcome, Exception):
            raise outcome
        return httpx.Response(200, text=outcome)

    monkeypatch.setattr(grobid.httpx, "post", post)
    return asked


def _paper(second) -> dict:
    client, project, paper = second
    return client.get(f"/api/projects/{project['id']}/papers/{paper['id']}").json()


def test_title_authors_and_year_come_from_the_papers_own_pdf(second_upload, monkeypatch):
    asked = _grobid(monkeypatch, TEI)
    assert handlers.ingest_file({"file_id": second_upload[2]["file_id"]})["reused_from"]
    paper = _paper(second_upload)
    assert (paper["state"], paper["title"], paper["year"]) == ("ready", "Printed Title", 2023)
    assert [a["name"] for a in paper["authors"]] == ["Ada Lovelace"]
    assert paper["metadata"]["sources"]["title"] == "grobid"
    assert len(asked) == 1 and asked[0].endswith("/api/processHeaderDocument")


def test_what_the_project_entered_stays(second_upload, monkeypatch):
    _grobid(monkeypatch, TEI)
    with db.connection() as conn:
        conn.execute("UPDATE papers SET title = 'Entered by Bob' WHERE id = %s", (second_upload[2]["id"],))
    handlers.ingest_file({"file_id": second_upload[2]["file_id"]})
    assert (_paper(second_upload)["title"], _paper(second_upload)["year"]) == ("Entered by Bob", 2023)


def test_a_paper_that_lacks_nothing_does_not_ask_grobid(second_upload, monkeypatch):
    asked = _grobid(monkeypatch, TEI)
    with db.connection() as conn:
        conn.execute("UPDATE papers SET title = 'T', authors = '[{\"name\": \"A\"}]', year = 2020, "
                     "venue = 'V', abstract = 'Abstract.' WHERE id = %s", (second_upload[2]["id"],))
    handlers.ingest_file({"file_id": second_upload[2]["file_id"]})
    assert asked == [] and _paper(second_upload)["state"] == "ready"


def test_an_unreachable_grobid_is_retried_and_only_the_last_attempt_goes_without(second_upload, monkeypatch):
    _grobid(monkeypatch, httpx.ConnectError("refused"))
    monkeypatch.setattr(grobid, "wait_until_alive", lambda _url, _seconds: False)
    file_id = second_upload[2]["file_id"]
    with jobs.attempt(1), pytest.raises(grobid.GrobidUnavailable):
        handlers.ingest_file({"file_id": file_id})
    assert _paper(second_upload)["state"] == "processing"
    with jobs.attempt(jobs.MAX_ATTEMPTS):
        assert handlers.ingest_file({"file_id": file_id})["reused_from"]
    paper = _paper(second_upload)
    assert paper["state"] == "ready" and not paper["title"]
