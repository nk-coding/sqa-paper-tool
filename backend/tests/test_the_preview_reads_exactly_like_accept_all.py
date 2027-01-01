"""Guard: the sources of the preview PDF (``writing.suggestion_preview``) are, file by file, what "Accept
all" turns the live text into, and it leaves out exactly the suggestions "Accept all" would not apply.
Compared on random edits (replacements, insertions, deletions, touching and overlapping ones); making
the preview changes neither the text nor a suggestion."""
# ruff: noqa: F811

import random

import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from test_projects_support import live_text, owner_with_project, real_ydocs_available  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import suggestion_preview

WORDS = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho".split()


def _file(client, pid: str, path: str, text: str) -> str:
    made = client.post(f"/api/projects/{pid}/files", json={"path": path, "content": text})
    assert made.status_code in (200, 201), made.text
    return made.json()["id"]


def _suggest(client, pid: str, fid: str, start: int, end: int, replacement: str):
    return client.post(f"/api/projects/{pid}/suggestions",
                       json={"file_id": fid, "start": start, "end": end, "replacement": replacement})


def _text(client, pid: str, fid: str) -> str:
    return client.get(f"/api/projects/{pid}/files/{fid}/raw").content.decode("utf-8")


def _applied(pid: str) -> suggestion_preview.Applied:
    with db.connection() as conn:
        return suggestion_preview.applied(conn, pid)


def _compare(client, pid: str, files: dict[str, str]) -> None:
    """``files``: file id → what was suggested there (for the message). One "Accept all" decides them all."""
    before = {fid: _text(client, pid, fid) for fid in files}
    got = _applied(pid)
    assert {fid: _text(client, pid, fid) for fid in files} == before, "the preview changed the live text"
    done = client.post(f"/api/projects/{pid}/suggestions/decide-all", json={"decision": "accept"}).json()
    for fid, plan in files.items():
        assert got.texts.get(fid, before[fid]) == _text(client, pid, fid), plan
    assert {c["id"] for c in got.changes} == set(done["ids"]["accepted"])
    for c in got.changes:
        assert got.texts[c["file_id"]][c["new_start"]:c["new_end"]] == c["replacement"]


@pytest.mark.skipif(not real_ydocs_available(), reason="needs the sticky positions")
def test_random_suggestions_read_like_accept_all(app, live_text):
    client, _, project = owner_with_project(app)
    pid, files = project["id"], {}
    for seed in range(25):
        rng = random.Random(seed)
        text = " ".join(rng.choice(WORDS) + str(i) for i in range(30)) + "\n"
        fid = _file(client, pid, f"r{seed}.tex", text)
        plan = []
        for n in range(rng.randint(2, 7)):
            start = rng.randrange(len(text) - 30)
            end = start + rng.choice((0, 0, 4, 9, 25))
            new = rng.choice(("", f"<{n}>", f"<new {n} text>"))
            if _suggest(client, pid, fid, start, end, new).status_code == 201:
                plan.append((start, end, new))
        files[fid] = f"seed {seed}: {plan}"
    _compare(client, pid, files)


@pytest.mark.skipif(not real_ydocs_available(), reason="needs the sticky positions")
@pytest.mark.parametrize("edits", [
    [(6, 10, "B"), (10, 10, "+")], [(10, 10, "+"), (6, 10, "B")], [(6, 6, "+"), (6, 10, "B")],
    [(6, 10, "B"), (6, 6, "+")], [(6, 6, "1"), (6, 6, "2")], [(6, 10, ""), (10, 16, "")],
    [(6, 10, "B"), (10, 16, "C")], [(6, 10, ""), (10, 10, "+")], [(6, 10, ""), (6, 6, "+")],
])
def test_touching_suggestions_read_like_accept_all(app, live_text, edits):
    client, _, project = owner_with_project(app)
    fid = _file(client, project["id"], "touch.tex", "alpha beta gamma delta\n")
    for start, end, new in edits:
        assert _suggest(client, project["id"], fid, start, end, new).status_code == 201
    _compare(client, project["id"], {fid: str(edits)})


def test_an_older_suggestion_wins_over_an_overlapping_one(app, live_text):
    client, _, project = owner_with_project(app)
    pid = project["id"]
    fid = _file(client, pid, "o.tex", "alpha beta gamma delta\n")
    assert _suggest(client, pid, fid, 0, 10, "first").status_code == 201
    second = _suggest(client, pid, fid, 6, 16, "second").json()
    got = _applied(pid)
    assert got.texts[fid] == "first gamma delta\n"
    assert got.skipped == [{"id": second["id"], "path": "o.tex", "reason": "overlap"}]
