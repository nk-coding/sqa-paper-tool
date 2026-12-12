"""Guard: the Verify mode updates the claims an event names instead of reloading the queue
(docs/develop/claim-verification.md, "Large queues"). ``GET /verify?ids=…`` and the agent tool
``list_claim_reviews(ids=…)`` return only those items, in reading order, while the counts stay those of
the whole queue; a claim that is gone is simply absent. Listing claims resolves only their own
anchors, not every comment's, and a queue's contexts come from one pass over each file."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import claims, comments, verify_queue
from sqa_papers.writing.project import Who

LINES = [f"Line {n} states finding number {n} about wombats." for n in range(12)]
TEXT = "\\documentclass{article}\n\\begin{document}\n" + "\n".join(LINES) + "\n\\end{document}\n"


def _claims(s, fakes, count=6) -> list[str]:
    who = Who(project_id=s["pid"], role="owner", user_id=str(s["owner"]["id"]))
    text = fakes.docs.texts[s["fid"]]
    out = []
    with db.connection() as conn:
        for line in LINES[:count]:
            start = text.index(line)
            made = claims.create(conn, who, file_id=s["fid"], start=start, end=start + len(line))
            out.append(str(made["id"]))
        start = text.index(LINES[-1])
        comments.create_thread(conn, who, body="A comment", file_id=s["fid"], start=start, end=start + 4)
    return out


def test_an_ids_request_returns_just_those_items_with_the_counts_of_the_whole_queue(app, fakes):
    s = setup_project(app, fakes, text=TEXT)
    ids = _claims(s, fakes)
    whole = s["member"].get(f"/api/projects/{s['pid']}/verify").json()
    assert [i["id"] for i in whole["items"]] == ids
    picked = [ids[3], ids[1], "00000000-0000-0000-0000-000000000000"]
    part = s["member"].get(f"/api/projects/{s['pid']}/verify", params={"ids": picked})
    assert part.status_code == 200, part.text
    assert [i["id"] for i in part.json()["items"]] == [ids[1], ids[3]]  # reading order, unknown ones absent
    assert part.json()["counts"] == whole["counts"]
    assert part.json()["items"][0] == whole["items"][1]  # the same item, context included
    reviews = tool(s["token"], "list_claim_reviews", filter="all", ids=[ids[2]]).json()
    assert [i["id"] for i in reviews["items"]] == [ids[2]] and reviews["counts"] == whole["counts"]


def test_an_ids_request_is_bounded(app, fakes):
    s = setup_project(app, fakes, text=TEXT)
    many = [f"00000000-0000-0000-0000-{n:012d}" for n in range(verify_queue.MAX_IDS + 1)]
    assert s["member"].get(f"/api/projects/{s['pid']}/verify", params={"ids": many}).status_code == 422
    assert tool(s["token"], "list_claim_reviews", ids=many).status_code == 422


def test_listing_claims_resolves_only_their_anchors(app, fakes, monkeypatch):
    s = setup_project(app, fakes, text=TEXT)
    ids = _claims(s, fakes, count=2)
    asked: list = []
    real = fakes.anchors.resolve_many

    def spy(conn, project_id, file_id=None, anchor_ids=None, **kw):
        asked.append(anchor_ids)
        return real(conn, project_id, file_id, anchor_ids=anchor_ids, **kw)

    monkeypatch.setattr(fakes.anchors, "resolve_many", spy)
    with db.connection() as conn:
        listed = claims.list_claims(conn, s["pid"], ids=[ids[0]])
        assert [str(c["id"]) for c in listed] == [ids[0]]
        anchor = conn.execute("SELECT anchor_id FROM claims WHERE id = %s", (ids[0],)).fetchone()["anchor_id"]
    assert asked == [[str(anchor)]]


def test_contexts_are_the_lines_around_the_sentence():
    text = "a\nbb\nccc\n\ndd"
    split = verify_queue._Lines(text)
    for start, end in [(0, 1), (2, 4), (5, 8), (9, 9), (10, 12), (0, 12)]:
        first = text.count("\n", 0, start) + 1
        last = text.count("\n", 0, max(start, end - 1)) + 1
        got = verify_queue.context(split, start, end, 1)
        assert (got["line"], got["end_line"]) == (first, last)
        assert [ln["no"] for ln in got["lines"]] == list(range(max(1, first - 1), min(5, last + 1) + 1))
