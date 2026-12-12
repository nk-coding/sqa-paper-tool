"""Guards: a catastrophic (ReDoS) pattern fails fast with 422 instead of tying up a worker; queries
and filters are length-capped."""
# ruff: noqa: F811

import time

from db_fixtures import app, temp_db  # noqa: F401
from project_search_support import project_with, search
from test_projects_support import live_text  # noqa: F401


def test_catastrophic_backtracking_is_cut_off(app, live_text):
    client, pid, _ = project_with(app, {"main.tex": "a" * 60 + "!\n"})
    started = time.monotonic()
    resp = search(client, pid, "(a|aa)+$", regex="true")
    assert resp.status_code == 422 and resp.json()["code"] == "pattern_too_slow"
    assert time.monotonic() - started < 5
    body = {"q": "(a|aa)+b", "regex": True, "replacement": ""}
    replaced = client.post(f"/api/projects/{pid}/replace", json=body)
    assert replaced.status_code == 422


def test_overlong_queries_and_filters_are_refused(app, live_text):
    client, pid, _ = project_with(app, {"main.tex": "text\n"})
    assert search(client, pid, "a" * 1001).status_code == 422
    assert search(client, pid, "text", include="*," * 300).status_code == 422
    assert search(client, pid, "").status_code == 422
