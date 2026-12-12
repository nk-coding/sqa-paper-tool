"""Guard: a snapshot commits only a changed live state, credits the live editors (author +
``Co-authored-by``), mirrors ``.sqa/claims.json``, is scheduled by the idle sweeper and waits
while a pushed commit is not applied yet. Share tokens never reach the access log."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

import logging

import git_stubs
from db_fixtures import temp_db  # noqa: F401
from git_stubs import edit_live, git_server, live_text, make_project, make_user  # noqa: F401
from psycopg.types.json import Jsonb

from sqa_papers import db
from sqa_papers.gitrepo import git, jobs, snapshot, tree
from sqa_papers.gitrepo import repo as repo_mod
from sqa_papers.gitrepo.access import ScrubShareTokens


def _snap(project) -> str | None:
    with db.connection() as conn:
        return snapshot.snapshot(conn, project["id"])


def _state(project) -> dict:
    with db.connection() as conn:
        return conn.execute("SELECT git_head, git_synced_upto, dirty_at FROM projects WHERE id = %s",
                            (project["id"],)).fetchone()


def test_snapshots_commit_only_when_the_live_state_changed(git_server):
    owner, alice, bob = make_user(), make_user(), make_user()
    project = make_project(owner, {"main.tex": "one\n"})
    first = _snap(project)
    assert first and _state(project)["dirty_at"] is None
    assert _snap(project) is None

    edit_live(project, "main.tex", "two\n", alice)
    edit_live(project, "main.tex", "three\n", bob)
    git_stubs.CLAIMS[str(project["id"])] = b'{"claims": []}\n'
    second = _snap(project)
    repo = repo_mod.path(project["id"])
    message = git.text(repo, "log", "-1", "--format=%an%n%B", second)
    assert message.splitlines()[0] == alice["username"]
    assert f"Co-authored-by: {bob['username']} <{bob['username']}@" in message
    assert git_stubs.REAL or repo_mod.file_at(repo, second, ".sqa/claims.json") == b'{"claims": []}\n'
    assert git.text(repo, "rev-parse", f"{second}^") == first
    state = _state(project)
    assert state["git_head"] == second and state["dirty_at"] is None and state["git_synced_upto"] > 0


def test_the_sweeper_schedules_one_snapshot_per_dirty_project(git_server):
    owner = make_user()
    project = make_project(owner, {"main.tex": "dirty\n"})
    assert _state(project)["dirty_at"] is not None
    jobs.sweep(idle=120)
    jobs.sweep(idle=120)
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT j.run_after - p.dirty_at AS delay FROM jobs j"
            " JOIN projects p ON p.id::text = j.payload->>'project_id'"
            " WHERE j.kind = 'git_snapshot' AND p.id = %s", (project["id"],)).fetchall()
    assert len(rows) == 1 and rows[0]["delay"].total_seconds() == 120
    assert jobs.snapshot_job({"project_id": str(project["id"])})["sha"]
    assert _state(project)["dirty_at"] is None


def test_a_snapshot_waits_while_a_push_is_not_applied(git_server):
    owner = make_user()
    project = make_project(owner, {"main.tex": "base\n", "other.tex": "other\n"})
    old = _snap(project)
    repo = repo_mod.path(project["id"])
    pushed_tree = tree.build(repo, {"main.tex": b"pushed\n", "other.tex": b"other\n"})
    pushed = snapshot.commit(repo, pushed_tree, old, "pushed", [])
    with db.connection() as conn:
        job = conn.execute("INSERT INTO jobs (kind, payload) VALUES ('git_apply_push', %s) RETURNING id",
                           (Jsonb({"project_id": str(project["id"]), "old": old, "new": pushed}),)).fetchone()
    edit_live(project, "other.tex", "other, live\n", owner)
    assert _snap(project) is None
    assert repo_mod.main_head(repo) == pushed

    result = jobs.apply_push_job({"project_id": str(project["id"]), "old": old, "new": pushed})
    with db.connection() as conn:
        conn.execute("UPDATE jobs SET status = 'done' WHERE id = %s", (job["id"],))
    assert live_text(project, "main.tex") == "pushed\n"
    assert repo_mod.file_at(repo, repo_mod.main_head(repo), "other.tex") == b"other, live\n"
    assert result["head"] == _state(project)["git_head"] == repo_mod.main_head(repo)
    assert jobs.apply_push_job({"project_id": str(project["id"]), "old": old, "new": pushed}) == {
        "skipped": "already applied"}


def test_share_tokens_never_reach_the_access_log():
    args = ("127.0.0.1", "GET", "/git/s/sqa_share_abc_SECRET/p.git/info/refs", "1.1", 200)
    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                               args, None)
    ScrubShareTokens().filter(record)
    assert "SECRET" not in record.getMessage() and "/git/s/***/p.git" in record.getMessage()
