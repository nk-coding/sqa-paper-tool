"""Guard: cloning or fetching over smart HTTP snapshots first, so git always shows the live text;
only members with a ``git``-scoped agent token of that very project (or a share token) get in."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from urllib.parse import urlsplit

from db_fixtures import temp_db  # noqa: F401
from git_stubs import edit_live, git, git_server, git_token, make_project, make_user  # noqa: F401

from sqa_papers import db


def _url(base: str, project: dict, user: str = "", secret: str = "") -> str:
    parts = urlsplit(base)
    auth = f"{user}:{secret}@" if user else ""
    return f"{parts.scheme}://{auth}{parts.netloc}/git/{project['slug']}.git"


def test_a_clone_contains_the_live_text(git_server, tmp_path):
    base, _ = git_server
    owner = make_user()
    project = make_project(owner, {"main.tex": "Hello live\n", "sections/intro.tex": "Intro\n"})
    url = _url(base, project, owner["username"], git_token(owner, project))

    git(tmp_path, "clone", url, "work")
    work = tmp_path / "work"
    assert (work / "main.tex").read_text() == "Hello live\n"
    assert (work / "sections" / "intro.tex").read_text() == "Intro\n"
    assert git(work, "log", "-1", "--format=%an|%cn").stdout.strip() == f"{owner['username']}|SQA Paper Tool"

    edit_live(project, "main.tex", "Hello live, edited\n", owner)
    git(work, "pull", "--ff-only")
    assert (work / "main.tex").read_text() == "Hello live, edited\n"
    with db.connection() as conn:
        row = conn.execute("SELECT git_head, dirty_at FROM projects WHERE id = %s",
                           (project["id"],)).fetchone()
        audit = conn.execute("SELECT count(*) AS n FROM audit_log WHERE project_id = %s AND tool = %s",
                             (project["id"], "git-upload-pack")).fetchone()
    assert row["dirty_at"] is None
    assert row["git_head"] == git(work, "rev-parse", "HEAD").stdout.strip()
    assert audit["n"] >= 2


def test_a_clone_needs_a_member_with_a_git_token(git_server, tmp_path):
    base, _ = git_server
    owner, stranger = make_user(), make_user()
    project = make_project(owner, {"main.tex": "secret draft\n"})
    from sqa_papers.auth import tokens

    no_scope = tokens.create_token(str(owner["id"]), "read-only", ["read"], None,
                                   project_id=str(project["id"]))["secret"]
    elsewhere = make_project(owner, {"main.tex": "other\n"})
    attempts = {
        "anonymous": _url(base, project),
        "wrong secret": _url(base, project, owner["username"], "sqa_pat_aaaaaaaaaaaa_" + "x" * 30),
        "token without git scope": _url(base, project, owner["username"], no_scope),
        "token of a non-member": _url(base, project, stranger["username"], git_token(stranger, project)),
        "token under another name": _url(base, project, stranger["username"], git_token(owner, project)),
        "token of another project": _url(base, project, owner["username"], git_token(owner, elsewhere)),
    }
    for i, (label, url) in enumerate(attempts.items()):
        proc = git(tmp_path, "clone", url, f"w{i}", check=False)
        assert proc.returncode != 0, label
        assert not (tmp_path / f"w{i}" / "main.tex").exists(), label


def test_a_member_with_a_git_token_may_clone_but_unknown_slugs_are_not_found(git_server, tmp_path):
    base, _ = git_server
    owner, viewer = make_user(), make_user()
    project = make_project(owner, {"main.tex": "x\n"}, **{str(viewer["id"]): "viewer"})
    git(tmp_path, "clone", _url(base, project, viewer["username"], git_token(viewer, project)), "w")
    assert (tmp_path / "w" / "main.tex").read_text() == "x\n"
    missing = _url(base, {"slug": "no-such-project"}, viewer["username"], git_token(viewer, project))
    assert git(tmp_path, "clone", missing, "w2", check=False).returncode != 0
