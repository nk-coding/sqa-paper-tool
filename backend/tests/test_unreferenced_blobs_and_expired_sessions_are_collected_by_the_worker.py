"""Guard (ADR 3 §12 Storage, review M7c/L6): the worker's hourly housekeeping deletes expired sessions,
blobs no row references once they are older than the grace period (never a referenced or a young
one, and a blob stored again is young again), and git repositories of deleted projects; every
``*sha256`` column of the migrations is either a blob reference GC knows or listed as not a blob."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

import os
import re
import time
import uuid

from db_fixtures import temp_db  # noqa: F401

from sqa_papers import blobs, db, housekeeping, worker
from sqa_papers.gitrepo import repo as repo_mod

OLD = time.time() - 3 * 24 * 3600


def _age(path) -> None:
    os.utime(path, (OLD, OLD))


def _user() -> str:
    from sqa_papers.auth import users

    return str(users.create_user(f"gc{uuid.uuid4().hex[:8]}", "password123", display_name="")["id"])


def _project_with_binary(conn, sha: str) -> str:
    user = _user()
    pid = conn.execute("INSERT INTO projects (slug, title, owner_id) VALUES (%s, 'gc', %s) RETURNING id",
                       (f"gc-{uuid.uuid4().hex[:8]}", user)).fetchone()["id"]
    conn.execute("INSERT INTO project_files (project_id, path, kind, sha256, size) VALUES (%s, 'a.bin',"
                 " 'binary', %s, 1)", (pid, sha))
    return str(pid)


def test_only_old_unreferenced_blobs_are_collected(temp_db):
    kept = blobs.put(b"referenced " + uuid.uuid4().bytes)
    orphan = blobs.put(b"orphan " + uuid.uuid4().bytes)
    young = blobs.put(b"young orphan " + uuid.uuid4().bytes)
    again = blobs.put(b"stored again " + uuid.uuid4().bytes)
    with db.connection() as conn:
        _project_with_binary(conn, kept)
    for sha in (kept, orphan, again):
        _age(blobs.path_for(sha))
    stale_tmp = blobs.path_for(orphan).with_suffix(".abc.tmp")
    stale_tmp.write_bytes(b"x")
    _age(stale_tmp)
    blobs.put(blobs.read(again))  # a writer stores the same bytes again: the blob is young again

    housekeeping.collect_blobs()

    assert blobs.exists(kept), "a referenced blob stays"
    assert not blobs.exists(orphan), "an old unreferenced blob goes"
    assert blobs.exists(young), "a young blob stays (its row may not be committed yet)"
    assert blobs.exists(again), "a blob stored again within the grace period stays"
    assert not stale_tmp.exists()


def test_expired_sessions_and_repositories_of_deleted_projects_go(temp_db):
    user = _user()
    with db.connection() as conn:
        conn.execute("INSERT INTO sessions (id_hash, user_id, expires_at)"
                     " VALUES (%s, %s, now() - interval '1 day')", (uuid.uuid4().hex, user))
        live = _project_with_binary(conn, blobs.put(b"live " + uuid.uuid4().bytes))
    gone = str(uuid.uuid4())
    live_repo, gone_repo = repo_mod.ensure(live), repo_mod.ensure(gone)
    _age(gone_repo)
    housekeeping._last_run = None
    assert housekeeping.run_due() is True
    assert housekeeping.run_due() is False, "at most once per interval"
    with db.connection() as conn:
        left = conn.execute("SELECT count(*) AS n FROM sessions WHERE expires_at < now()").fetchone()["n"]
    assert left == 0
    assert live_repo.exists() and not gone_repo.exists()


def test_the_worker_loop_runs_housekeeping():
    source = open(worker.__file__, encoding="utf-8").read()
    assert "housekeeping.run_due()" in source


def _hash_columns() -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for path in db.migration_files():
        sql = path.read_text(encoding="utf-8")
        for m in re.finditer(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+)\s*\((.*?)\n\);", sql, re.S):
            found |= {(m.group(1), c) for c in re.findall(r"^\s*(\w*sha256)\s", m.group(2), re.M)}
        for m in re.finditer(r"ALTER TABLE (\w+)((?:\s+ADD COLUMN[^;]*)+);", sql, re.S):
            found |= {(m.group(1), c) for c in re.findall(r"ADD COLUMN (?:IF NOT EXISTS )?(\w*sha256)\b",
                                                         m.group(2))}
    return found


def test_every_hash_column_is_known_to_blob_garbage_collection():
    known = set(housekeeping.BLOB_REFERENCES) | set(housekeeping.NOT_BLOB_COLUMNS)
    columns = _hash_columns()
    assert ("project_files", "sha256") in columns and ("project_builds", "positions_sha256") in columns
    unknown = columns - known
    assert not unknown, f"add these to housekeeping.BLOB_REFERENCES or NOT_BLOB_COLUMNS: {sorted(unknown)}"
