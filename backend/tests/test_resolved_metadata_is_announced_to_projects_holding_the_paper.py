"""Guard: when the worker resolves the metadata of a paper registered by identifier, every project
holding it gets a ``papers`` event (open related-work lists refetch and show the title)."""
# ruff: noqa: F811  (fixtures are imported and used as arguments)

import uuid

from db_fixtures import override, temp_db  # noqa: F401
from writing_fakes import make_project

from sqa_papers import db, metadata, project_papers
from sqa_papers.auth import users
from sqa_papers.projects import events


def test_resolved_metadata_is_announced_to_projects_holding_the_paper(temp_db, monkeypatch):
    owner = users.create_user(f"m{uuid.uuid4().hex[:8]}", "password123")
    holder, other, bystander = (make_project(owner) for _ in range(3))
    arxiv = f"2412.{uuid.uuid4().int % 90000 + 10000}"
    with db.connection() as conn:
        paper_id = str(project_papers.add(conn, holder, f"arXiv:{arxiv}", user_id=str(owner["id"])).row["id"])
        project_papers.add(conn, other, f"arXiv:{arxiv}", user_id=str(owner["id"]))

    published: list[tuple[str, str]] = []
    monkeypatch.setattr(events, "publish", lambda conn, pid, type, data: published.append((str(pid), type)))
    monkeypatch.setattr(metadata, "lookup", lambda ident: {"title": "Resolved Title", "source": "arxiv"})
    with override(metadata_lookups=True):
        assert metadata.resolve_metadata({"paper_id": paper_id})["found"] is True

    with db.connection() as conn:
        assert project_papers.get_for(conn, holder, paper_id)["title"] == "Resolved Title"
    assert sorted(published) == sorted([(holder, "papers"), (other, "papers")])
    assert bystander not in {pid for pid, _ in published}
