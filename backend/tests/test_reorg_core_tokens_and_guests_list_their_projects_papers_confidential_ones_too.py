"""Guard (Postgres, REORG §1/§3, decision 2026-12-11 in docs/PLAN.md §10): agent tokens see the papers
of *their* project, confidential ones included but never whole (``whole_paper_allowed``); share-link
guests list them all too (ADR 10: the flag protects the PDF and full text, not existence); the paper
reader and related-work search are for members only."""
# ruff: noqa: F811

from db_fixtures import add_member, app, ready_paper, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from reorg_core_support import guest_viewer, hold, member_viewer, member_with_project, token_viewer
from test_projects_support import share_link

from sqa_papers import db
from sqa_papers.access import visibility
from sqa_papers.access.resolve import find_papers


def test_a_token_sees_only_its_own_projects_papers_and_confidential_ones_never_whole(app):
    _, user, project = member_with_project(app)
    _, _, elsewhere = member_with_project(app, "Not the token's project")
    open_, secret, foreign = ready_paper(), ready_paper(), ready_paper()
    hold(project["id"], open_["id"])
    hold(project["id"], secret["id"], confidential=True)
    hold(elsewhere["id"], foreign["id"])
    token = token_viewer(user, project["id"])
    with db.connection() as conn:
        assert set(visibility.visible_paper_ids(conn, token)) == {str(open_["id"]), str(secret["id"])}
        assert visibility.can_see_paper(conn, token, secret["id"])
        assert not visibility.can_see_paper(conn, token, foreign["id"])
        assert [p["id"] for p in find_papers(conn, token, secret["ref"])] == [secret["id"]]
        assert visibility.whole_paper_allowed(conn, token, open_["id"])
        assert not visibility.whole_paper_allowed(conn, token, secret["id"])
        assert not visibility.whole_paper_allowed(conn, token, foreign["id"])
        assert not visibility.whole_paper_allowed(conn, guest_viewer(project["id"]), open_["id"])
        # the member (internal chat, reader) still sees the confidential one
        assert visibility.can_see_paper(conn, member_viewer(user, project["id"]), secret["id"])
        assert not visibility.can_see_paper(conn, token_viewer(user, None), open_["id"])  # unbound token


def test_a_token_loses_its_papers_when_its_user_leaves_the_project(app):
    owner, _, project = member_with_project(app)
    _, member_row, _ = member_with_project(app)
    paper = ready_paper()
    hold(project["id"], paper["id"])
    add_member(owner, project["id"], member_row["id"], "editor")
    token = token_viewer(member_row, project["id"])
    with db.connection() as conn:
        assert visibility.can_see_paper(conn, token, paper["id"])
    owner.delete(f"/api/projects/{project['id']}/members/{member_row['id']}")
    with db.connection() as conn:
        assert not visibility.can_see_paper(conn, token, paper["id"])


def test_a_guest_lists_every_paper_but_never_reads_one(app):
    owner, _, project = member_with_project(app)
    open_, secret = ready_paper(), ready_paper()
    hold(project["id"], open_["id"])
    hold(project["id"], secret["id"], confidential=True)
    link = share_link(owner, project["id"], "viewer")
    guest = TestClient(app, headers={"X-Share-Token": link["token"]})
    base = f"/api/projects/{project['id']}"

    assert {p["id"] for p in guest.get(f"{base}/papers").json()} == {str(open_["id"]), str(secret["id"])}
    assert guest.get(f"{base}/papers/{secret['id']}").status_code == 200
    for paper in (open_, secret):
        assert guest.get(f"{base}/papers/{paper['id']}/structure").status_code == 403
        assert guest.get(f"{base}/papers/{paper['id']}/pdf").status_code == 403
    assert guest.get(f"{base}/related/search", params={"q": "attention"}).status_code == 403
    assert guest.post(f"{base}/papers", json={"identifier": "10.5555/x"}).status_code == 403
    with db.connection() as conn:
        assert set(visibility.visible_paper_ids(conn, guest_viewer(project["id"]))) == \
            {str(open_["id"]), str(secret["id"])}
