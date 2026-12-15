"""Guard (docs/develop/ingest.md, "Re-analysing a file"): re-analysis is an operator's repair, started by
an admin (``POST /api/admin/papers/{id}/reanalyse``) or ``sqa-papers reanalyse``; project members and
agent tokens cannot start it (not a project capability, so not in the agent-parity table). It queues one
job per file, runs the pipeline even when another project holds the same bytes (that twin's analysis may
be the thin one being repaired), keeps the paper readable while it runs, and a failed run keeps the old
analysis. Answers carry ids and counts, never a title or text."""
# ruff: noqa: F811

import argparse

import pytest
from db_fixtures import app, clone_paper, ready_paper, signed_in, temp_db  # noqa: F401
from reanalysis_support import analysis, items_of, sentences
from reorg_agents_support import hold
from writing_fakes import make_project

from sqa_papers import cli, db
from sqa_papers.ingest import handlers, pipeline


def _job(job_id: int) -> dict:
    with db.connection() as conn:
        return conn.execute("SELECT * FROM jobs WHERE id = %s", (job_id,)).fetchone()


def test_admins_queue_one_reanalysis_per_file_and_members_cannot(app):
    member, _ = signed_in(app)
    admin, _ = signed_in(app, role="admin")
    paper = ready_paper()
    url = f"/api/admin/papers/{paper['id']}/reanalyse"
    assert member.post(url).status_code == 403

    first = admin.post(url)
    assert first.status_code == 202, first.text
    body = first.json()
    assert body["queued"] is True and body["file_id"] == str(paper["current_file_id"])
    assert _job(body["job_id"])["payload"] == {"file_id": str(paper["current_file_id"]), "reanalysis": True}
    again = admin.post(url).json()
    assert again["job_id"] == body["job_id"] and again["queued"] is False

    status = admin.get(f"/api/admin/papers/reanalyses/{body['job_id']}")
    assert status.status_code == 200 and status.json()["status"] == "queued"
    assert "title" not in status.text and paper["title"] not in status.text
    assert member.get(f"/api/admin/papers/reanalyses/{body['job_id']}").status_code == 403
    assert admin.post("/api/admin/papers/00000000-0000-0000-0000-000000000000/reanalyse").status_code == 404


def test_a_failed_reanalysis_keeps_the_paper_ready_with_its_old_items(app, monkeypatch):
    paper = ready_paper()
    file_id = paper["current_file_id"]
    before = items_of(file_id)

    def broken(_path):
        raise RuntimeError("GROBID unreachable")

    monkeypatch.setattr(pipeline, "analyse", broken)
    with pytest.raises(RuntimeError):
        handlers.ingest_file({"file_id": str(file_id), "reanalysis": True})
    with db.connection() as conn:
        p = conn.execute("SELECT state FROM papers WHERE id = %s", (paper["id"],)).fetchone()
        f = conn.execute("SELECT status, error FROM paper_files WHERE id = %s", (file_id,)).fetchone()
    assert p["state"] == "ready" and f["status"] == "ready" and "GROBID unreachable" in f["error"]
    assert items_of(file_id) == before


def test_a_reanalysis_runs_the_pipeline_even_when_another_project_holds_the_same_bytes(app, monkeypatch):
    _, owner = signed_in(app)
    paper = ready_paper()
    hold(make_project(owner), paper["id"])
    clone_paper(paper["id"], make_project(owner))  # a byte-identical, analysed twin elsewhere
    texts = ["A new first sentence."] + sentences(paper["current_file_id"])
    monkeypatch.setattr(pipeline, "analyse", lambda _path: analysis(texts))
    result = handlers.ingest_file({"file_id": str(paper["current_file_id"]), "reanalysis": True})
    assert "reused_from" not in result
    assert sentences(paper["current_file_id"]) == texts


def test_the_command_line_names_one_paper_or_lists_the_projects_holding_a_ref(app, capsys):
    _, owner = signed_in(app)
    paper = ready_paper()
    hold(make_project(owner), paper["id"])
    assert cli.cmd_reanalyse(argparse.Namespace(paper=paper["ref"], wait=False)) == 0
    assert "queued: job" in capsys.readouterr().out
    clone_paper(paper["id"], make_project(owner))
    assert cli.cmd_reanalyse(argparse.Namespace(paper=paper["ref"], wait=False)) == 1
    assert "2 projects hold" in capsys.readouterr().err
    assert cli.cmd_reanalyse(argparse.Namespace(paper=str(paper["id"]), wait=False)) == 0
