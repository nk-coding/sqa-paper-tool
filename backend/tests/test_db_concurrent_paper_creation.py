"""Guard (Postgres): two simultaneous first registrations of one work in one project yield one paper
(rows are per project since ADR 3 §2)."""
# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)

import threading
import uuid

from db_fixtures import app, temp_db  # noqa: F401
from reorg_core_support import member_with_project

from sqa_papers import db, identifiers, papers


def test_two_concurrent_creations_of_the_same_arxiv_paper_return_one_paper(app):
    _client, _user, project = member_with_project(app)
    ident = identifiers.parse(f"arXiv:2502.{uuid.uuid4().int % 100000:05d}")
    barrier = threading.Barrier(2)
    results: list[str] = []
    errors: list[BaseException] = []

    def create() -> None:
        try:
            with db.connection() as conn:
                barrier.wait()
                results.append(papers.create(conn, project_id=project["id"], ident=ident)["id"])
        except BaseException as exc:  # noqa: BLE001 - collected and asserted below
            errors.append(exc)

    threads = [threading.Thread(target=create) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors
    assert len(results) == 2 and results[0] == results[1]
