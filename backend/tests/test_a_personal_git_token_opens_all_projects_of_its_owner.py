"""Guard (ADR 13, ``auth.git_tokens``): a personal git token is one person's login to the git
repositories of all their projects, with their current role in each. Its pushes are the person's own,
and a project it does not reach answers 404, so git keeps the saved login that still works for the
others."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from urllib.parse import quote, urlsplit

from db_fixtures import temp_db  # noqa: F401
from git_stubs import git, git_server, live_text, make_project, make_user, personal_token  # noqa: F401

from sqa_papers import db
from sqa_papers.auth import git_tokens
from sqa_papers.gitrepo import history, pushers
from sqa_papers.gitrepo import repo as repo_mod


def _url(base: str, project: dict, secret: str = "", user: str = "oauth2") -> str:
    parts = urlsplit(base)
    auth = f"{user}:{secret}@" if secret else ""
    return f"{parts.scheme}://{auth}{parts.netloc}/git/{project['slug']}.git"


def _set(sql: str, *args) -> None:
    with db.connection() as conn:
        conn.execute(sql, args)


def test_one_saved_login_serves_every_project_and_survives_one_it_does_not_reach(git_server, tmp_path):
    base, _ = git_server
    me = make_user()
    first, second = (make_project(me, {"main.tex": f"{n}\n"}) for n in ("one", "two"))
    foreign = make_project(make_user(), {"main.tex": "not yours\n"})
    parts = urlsplit(base)
    saved = tmp_path / ".git-credentials"  # HOME is the working directory (git_stubs.git)
    login = f"{parts.scheme}://OAUTH_USER:{personal_token(me)['secret']}@{quote(parts.netloc, safe='')}\n"
    saved.write_text(login)
    helper = ("-c", f"credential.helper=store --file={saved}")

    git(tmp_path, *helper, "clone", _url(base, first), "first")
    refused = git(tmp_path, *helper, "clone", _url(base, foreign), "foreign", check=False)
    assert refused.returncode != 0 and "not found" in refused.stderr
    assert saved.read_text().strip(), "git dropped the saved login"
    unknown = git(tmp_path, *helper, "clone", _url(base, {"slug": "no-such"}), "unknown", check=False)
    assert unknown.stderr.replace("no-such", "X") == refused.stderr.replace(foreign["slug"], "X").replace(
        "'foreign'", "'unknown'"), "a foreign project must look like one that does not exist"
    git(tmp_path, *helper, "clone", _url(base, second), "second")
    assert (tmp_path / "second" / "main.tex").read_text() == "two\n"


def test_a_push_with_it_is_the_persons_own(git_server, tmp_path):
    base, _ = git_server
    me = make_user()
    project = make_project(me, {"main.tex": "one\n"})
    git(tmp_path, "clone", _url(base, project, personal_token(me)["secret"]), "work")
    work = tmp_path / "work"
    (work / "main.tex").write_text("one\ntwo\n")
    git(work, "commit", "-qam", "mine")
    git(work, "push", "origin", "main")
    assert live_text(project, "main.tex") == "one\ntwo\n"
    with db.connection() as conn:
        repo = repo_mod.ensure(project["id"])
        commits = pushers.mark(history.log(repo), pushers.pushed_commits(conn, repo, project["id"]))
        audited = conn.execute("SELECT count(*) AS n FROM audit_log WHERE project_id = %s AND user_id = %s"
                               " AND token_id IS NOT NULL AND tool = 'git-receive-pack'",
                               (project["id"], me["id"])).fetchone()["n"]
    assert next(c for c in commits if c["message"].startswith("mine"))["pushed_by"] == {
        "name": me["username"], "via": "user"}
    assert audited == 1


def test_the_current_role_decides(git_server, tmp_path):
    base, _ = git_server
    owner, me = make_user(), make_user()
    project = make_project(owner, {"main.tex": "one\n"}, **{str(me["id"]): "viewer"})
    url = _url(base, project, personal_token(me)["secret"])
    git(tmp_path, "clone", url, "work")
    work = tmp_path / "work"
    (work / "main.tex").write_text("one\ntwo\n")
    git(work, "commit", "-qam", "more")
    assert git(work, "push", "origin", "main", check=False).returncode != 0
    role = "UPDATE project_members SET role = %s WHERE project_id = %s AND user_id = %s"
    _set(role, "editor", project["id"], me["id"])
    git(work, "push", "origin", "main")
    _set("DELETE FROM project_members WHERE project_id = %s AND user_id = %s", project["id"], me["id"])
    assert "not found" in git(work, "fetch", check=False).stderr


def test_a_revoked_expired_or_disabled_login_is_asked_for_again(temp_db):
    me = make_user()
    revoked, expired, valid = (personal_token(me) for _ in range(3))
    assert git_tokens.owner_of(valid["secret"])[0].username == me["username"]
    assert git_tokens.revoke(str(me["id"]), revoked["token"]["id"])
    _set("UPDATE api_tokens SET expires_at = now() - interval '1 second' WHERE id = %s",
         expired["token"]["id"])
    assert git_tokens.owner_of(revoked["secret"]) is None
    assert git_tokens.owner_of(expired["secret"]) is None
    assert git_tokens.owner_of(valid["secret"][:-1] + ("A" if valid["secret"][-1] != "A" else "B")) is None
    _set("UPDATE users SET disabled = true WHERE id = %s", me["id"])
    assert git_tokens.owner_of(valid["secret"]) is None
