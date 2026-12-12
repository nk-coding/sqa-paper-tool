"""Guard: view links and viewer members may clone and fetch but never push; edit links may push
(share token in the URL path or as HTTP Basic password for user ``share``)."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from urllib.parse import urlsplit

from db_fixtures import temp_db  # noqa: F401
from git_stubs import git, git_server, git_token, live_text, make_project, make_user, share_token  # noqa: F401

from sqa_papers import db


def _commit_and_push(work, text: str):
    (work / "main.tex").write_text(text)
    git(work, "commit", "-qam", "change")
    return git(work, "push", "origin", "main", check=False)


def test_a_view_link_cannot_push(git_server, tmp_path):
    base, _ = git_server
    owner = make_user()
    project = make_project(owner, {"main.tex": "original\n"})
    token = share_token(project, "viewer")
    git(tmp_path, "clone", f"{base}/git/s/{token}/{project['slug']}.git", "w")
    assert (tmp_path / "w" / "main.tex").read_text() == "original\n"

    proc = _commit_and_push(tmp_path / "w", "vandalised\n")
    assert proc.returncode != 0
    assert live_text(project, "main.tex") == "original\n"
    parts = urlsplit(base)
    basic = f"{parts.scheme}://share:{token}@{parts.netloc}/git/{project['slug']}.git"
    git(tmp_path / "w", "remote", "set-url", "origin", basic)
    assert git(tmp_path / "w", "push", "origin", "main", check=False).returncode != 0
    assert live_text(project, "main.tex") == "original\n"


def test_a_viewer_member_cannot_push(git_server, tmp_path):
    base, _ = git_server
    owner, viewer = make_user(), make_user()
    project = make_project(owner, {"main.tex": "original\n"}, **{str(viewer["id"]): "viewer"})
    parts = urlsplit(base)
    secret = git_token(viewer, project)
    url = f"{parts.scheme}://{viewer['username']}:{secret}@{parts.netloc}/git/{project['slug']}.git"
    git(tmp_path, "clone", url, "w")
    assert _commit_and_push(tmp_path / "w", "vandalised\n").returncode != 0
    assert live_text(project, "main.tex") == "original\n"


def test_an_edit_link_can_push_and_is_audited(git_server, tmp_path):
    base, _ = git_server
    owner = make_user()
    project = make_project(owner, {"main.tex": "original\n"})
    token = share_token(project, "editor")
    git(tmp_path, "clone", f"{base}/git/s/{token}/{project['slug']}.git", "w")
    assert _commit_and_push(tmp_path / "w", "edited by guest\n").returncode == 0
    assert live_text(project, "main.tex") == "edited by guest\n"
    with db.connection() as conn:
        row = conn.execute("SELECT detail FROM audit_log WHERE project_id = %s AND tool = 'git-receive-pack'",
                           (project["id"],)).fetchone()
    assert row["detail"]["share_link_id"] and token not in str(row["detail"])


def test_a_wrong_share_token_gets_nothing(git_server, tmp_path):
    base, _ = git_server
    owner = make_user()
    project = make_project(owner, {"main.tex": "secret\n"})
    other = make_project(owner, {"main.tex": "other\n"})
    foreign = share_token(other, "editor")
    for i, url in enumerate((f"{base}/git/s/sqa_share_nope_nope/{project['slug']}.git",
                             f"{base}/git/s/{foreign}/{project['slug']}.git")):
        assert git(tmp_path, "clone", url, f"w{i}", check=False).returncode != 0
