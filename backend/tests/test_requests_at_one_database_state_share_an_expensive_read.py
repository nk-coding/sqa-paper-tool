"""Guard (``sqa_papers/shared_reads.py``): the claims page asks for claims, Verify queue and validation
groups at once, and all three need the whole claims list. It is built once per database state: the next
committed write makes a new one, a transaction that has written never shares, and no caller can change
what another one gets.
"""
# ruff: noqa: F811

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from sources_support import claim_on_sentence, setup
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db, shared_reads
from sqa_papers.writing import claims


class Counted:
    """A read of the number of users that counts how often it runs."""

    def __init__(self, conn_wait: threading.Event | None = None):
        self.runs, self.wait = 0, conn_wait

    def __call__(self, conn) -> list[int]:
        def compute() -> list[int]:
            self.runs += 1
            if self.wait:
                self.wait.wait(2)
            return [conn.execute("SELECT count(*) AS n FROM probe").fetchone()["n"]]

        return shared_reads.read(conn, ("probe", id(self)), compute)


@pytest.fixture
def probe(app):
    with db.connection() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS probe (n int)")
        conn.execute("DELETE FROM probe")


def test_requests_at_the_same_time_compute_once_and_get_their_own_copy(probe):
    count = Counted(threading.Event())

    def ask(_):
        with db.connection() as conn:
            got = count(conn)
        got.append("mine")
        return got

    with ThreadPoolExecutor(4) as pool:
        found = pool.map(ask, range(4))
        count.wait.set()
        assert list(found) == [[0, "mine"]] * 4
    assert count.runs == 1


def test_a_committed_write_is_seen_by_the_next_read(probe):
    count = Counted()
    with db.connection() as conn:
        assert count(conn) == [0]
    with db.connection() as conn:
        conn.execute("INSERT INTO probe VALUES (1)")
    with db.connection() as conn:
        assert count(conn) == [1]
        assert count(conn) == [1]
    assert count.runs == 2


def test_a_transaction_that_has_written_sees_its_own_rows_and_leaves_none_behind(probe):
    count = Counted()
    with db.connection() as reader, db.connection() as writer:
        writer.execute("INSERT INTO probe VALUES (1)")
        assert count(reader) == [0]
        assert count(writer) == [1]
        assert count(reader) == [0]
        writer.rollback()
    with db.connection() as conn:
        assert count(conn) == [0]


@pytest.mark.parametrize("fakes", ["real"], indirect=True)  # the in-memory anchors write on every read
def test_the_claims_page_builds_the_claims_list_once(app, fakes, monkeypatch):
    s = setup(app, fakes)
    claim_on_sentence(s, [])
    base = f"/api/projects/{s['pid']}"
    for path in ("claims", "verify", "validation-groups"):  # a first read may refresh a stored anchor
        assert s["member"].get(f"{base}/{path}").status_code == 200
    with db.connection() as conn:
        conn.execute("UPDATE users SET display_name = display_name")
    built = []
    real = claims._list
    monkeypatch.setattr(claims, "_list", lambda *a: built.append(a) or real(*a))
    listed = s["member"].get(f"{base}/claims").json()
    queue = s["member"].get(f"{base}/verify").json()
    groups = s["member"].get(f"{base}/validation-groups").json()
    assert len(built) == 1
    assert [c["id"] for c in listed] == [i["id"] for i in queue["items"]] and listed
    assert groups["ungrouped"]["total"] == len(listed)
