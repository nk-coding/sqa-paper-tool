"""Guard: a report's export looks papers up only within the report's project. Report sources are
written by the client, so a paper id from another project must not bring that paper's title, authors
or DOI (it may be confidential there) into the bib or LaTeX export."""
# ruff: noqa: F811

import io
import zipfile

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper, project_of

from sqa_papers import db


def _paper(project_id: str, title: str, **kw) -> dict:
    paper = held_paper(project_id, **kw)
    with db.connection() as conn:
        conn.execute("UPDATE papers SET title = %s WHERE id = %s", (title, paper["id"]))
    return paper


def _source(no: int, paper: dict) -> dict:
    return {"no": no, "paper_id": str(paper["id"]), "ref": paper["ref"], "key": "s:1",
            "address": f"{paper['ref']}#s:1", "quote": "Attention sentence 1"}


def _zip_text(content: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        return "".join(z.read(name).decode("utf-8", "replace") for name in z.namelist())


def test_a_foreign_paper_in_report_sources_stays_out_of_the_export(app):
    owner, _ = signed_in(app)
    stranger, _ = signed_in(app)
    pid = project_of(owner, "Mine")
    foreign = _paper(project_of(stranger, "Theirs"), "Secret Foreign Study", confidential=True)
    own = _paper(pid, "Our Own Paper")
    rep = owner.post(f"/api/projects/{pid}/reports", json={
        "title": "Draft", "markdown": "Claim [Source 1] and [Source 2].",
        "sources": [_source(1, own), _source(2, foreign)]})
    assert rep.status_code == 201, rep.text
    url = f"/api/projects/{pid}/reports/{rep.json()['id']}/export"
    bib = owner.get(url, params={"format": "bib"})
    latex = owner.get(url, params={"format": "latex"})
    assert bib.status_code == 200 and latex.status_code == 200
    assert "Our Own Paper" in bib.text and "Secret Foreign Study" not in bib.text
    assert "Secret Foreign Study" not in _zip_text(latex.content)
