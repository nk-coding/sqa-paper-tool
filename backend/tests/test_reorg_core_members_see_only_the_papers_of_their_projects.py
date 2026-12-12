"""Guard (Postgres, REORG §3): a user sees a paper (metadata, structure, PDF, crops) only as a member
of a project that holds it; other projects' papers answer 404 like papers that do not exist."""
# ruff: noqa: F811

from db_fixtures import app, ready_paper, signed_in, temp_db  # noqa: F401
from reorg_core_support import hold, member_viewer, member_with_project

from sqa_papers import db
from sqa_papers.access import visibility
from sqa_papers.access.common import AccessError
from sqa_papers.access.resolve import get_paper


def test_a_member_reads_the_papers_of_the_project_and_nobody_else_does(app):
    owner, owner_row, project = member_with_project(app)
    stranger, stranger_row, other = member_with_project(app, "Someone else's work")
    paper = ready_paper()
    hold(project["id"], paper["id"], confidential=True)
    base = f"/api/projects/{project['id']}/papers"

    listed = owner.get(base).json()
    assert [p["id"] for p in listed] == [str(paper["id"])] and listed[0]["confidential"] is True
    assert "created_by" not in listed[0]
    assert owner.get(f"{base}/{paper['id']}/structure").json()["state"] == "ready"
    assert owner.get(f"{base}/{paper['id']}/items/s:1").status_code == 200

    assert stranger.get(base).status_code == 404  # not a member: the project does not exist for them
    other_base = f"/api/projects/{other['id']}/papers/{paper['id']}"
    assert stranger.get(other_base).status_code == 404
    assert stranger.get(f"{other_base}/structure").status_code == 404
    assert stranger.get(f"{other_base}/pdf").status_code == 404


def test_visibility_follows_membership_not_the_admin_role(app):
    _, member_row, project = member_with_project(app)
    _, admin_row = signed_in(app, role="admin")
    paper = ready_paper()
    hold(project["id"], paper["id"])
    with db.connection() as conn:
        assert visibility.can_see_paper(conn, member_viewer(member_row), paper["id"])
        assert visibility.can_see_paper(conn, member_viewer(member_row, project["id"]), paper["id"])
        assert not visibility.can_see_paper(conn, member_viewer(admin_row), paper["id"])
        assert str(paper["id"]) in visibility.visible_paper_ids(conn, member_viewer(member_row))
        try:
            get_paper(conn, member_viewer(admin_row), paper["ref"])
            raise AssertionError("an admin outside the project resolved its paper")
        except AccessError as exc:
            assert exc.status == 404
