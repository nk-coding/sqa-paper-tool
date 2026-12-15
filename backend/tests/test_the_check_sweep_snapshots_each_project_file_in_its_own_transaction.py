"""Guard for the check sweep's snapshot of project-file sources (``project_files.snapshot_project``): each
source is snapshotted in its own short transaction. A new version moves its evidence and marks the
project's claims changed (``UPDATE projects``), and every live-editor update writes the same project row,
so one transaction across every source held that row while it read and stored all files; with no lock
timeout the editors and the worker waited on each other (the claim_check wedge of 2026-12-15)."""
# ruff: noqa: F811

import psycopg
from db_fixtures import app, override, temp_db  # noqa: F401
from sources_support import CODE, claim_on_sentence, setup
from writing_fakes import add_file, fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.config import settings
from sqa_papers.sources import project_files
from sqa_papers.writing import _ext


def _project_row_free(pid: str) -> bool:
    with psycopg.connect(settings.database_url) as other:
        other.execute("SET lock_timeout = '200ms'")
        try:
            other.execute("UPDATE projects SET updated_at = updated_at WHERE id = %s", (pid,))
        except psycopg.errors.LockNotAvailable:
            return False
        return True


def test_a_second_source_is_snapshotted_after_the_first_released_the_project_row(app, fakes, monkeypatch):
    s = setup(app, fakes)
    files = {path: add_file(fakes, s["pid"], path, CODE) for path in ("code/a.py", "code/b.py")}
    claim_on_sentence(s, [f"file:{path}#L2" for path in files])
    with db.connection() as conn:
        for fid in files.values():
            _ext.ydocs().replace_text(conn, fid, "# a new first line\n" + CODE, fakes.actor("system"))

    free: list[bool] = []
    original = project_files.snapshot

    def watched(conn, source, **kwargs):
        free.append(_project_row_free(s["pid"]))
        return original(conn, source, **kwargs)

    monkeypatch.setattr(project_files, "snapshot", watched)
    assert project_files.snapshot_project(s["pid"]) == 2
    assert free == [True, True]
