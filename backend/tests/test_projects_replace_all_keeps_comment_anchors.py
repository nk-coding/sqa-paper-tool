"""Guards: replace applies minimal edits per file (comment anchors survive and follow the text),
uses the in-editor replacement rules, and refuses with 409 when the files changed since the search."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from project_search_support import project_with, search, text_of
from test_projects_support import live_text  # noqa: F401

TEXT = "Attention first.\nLarge models use attention heads.\nThe end.\n"
QUOTE = "Large models use attention heads."


def _replace(client, pid, **body):
    return client.post(f"/api/projects/{pid}/replace", json=body)


def test_replace_all_keeps_a_comment_anchor_on_the_changed_sentence(app, live_text):
    client, pid, files = project_with(app, {"main.tex": TEXT, "other.tex": "attention\n"})
    fid = files["main.tex"]["id"]
    start = TEXT.index(QUOTE)
    thread = client.post(f"/api/projects/{pid}/threads",
                         json={"file_id": fid, "start": start, "end": start + len(QUOTE), "body": "Cite?"})
    assert thread.status_code == 201, thread.text
    counts = {f["file_id"]: f["count"] for f in search(client, pid, "attention").json()["files"]}
    resp = _replace(client, pid, q="attention", replacement="focus", expected_counts=counts)
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] == 3
    assert text_of(fid) == "focus first.\nLarge models use focus heads.\nThe end.\n"
    [listed] = client.get(f"/api/projects/{pid}/threads").json()
    assert listed["anchor"]["state"] == "ok" and listed["anchor"]["quote"] == "Large models use focus heads."


def test_regex_replacements_expand_groups_and_one_match_can_be_replaced(app, live_text):
    client, pid, files = project_with(app, {"main.tex": TEXT})
    fid = files["main.tex"]["id"]
    resp = _replace(client, pid, q=r"(\w+) heads", regex=True, replacement=r"$1-$$-$&\n", files=[fid])
    assert resp.status_code == 200, resp.text
    assert "use attention-$-attention heads\n." in text_of(fid)
    second = search(client, pid, "attention", case="true").json()["files"][0]["matches"][1]
    one = _replace(client, pid, q="attention", case=True, replacement="A", files=[fid],
                   match_from=second["from"])
    assert one.status_code == 200 and one.json()["total"] == 1
    assert text_of(fid).count("attention") == 1


def test_a_replace_after_the_files_changed_is_refused(app, live_text):
    client, pid, files = project_with(app, {"main.tex": TEXT})
    fid = files["main.tex"]["id"]
    resp = _replace(client, pid, q="attention", replacement="focus", expected_counts={fid: 5})
    assert resp.status_code == 409
    assert text_of(fid) == TEXT
    gone = _replace(client, pid, q="attention", replacement="x", files=[fid], match_from=3)
    assert gone.status_code == 409
