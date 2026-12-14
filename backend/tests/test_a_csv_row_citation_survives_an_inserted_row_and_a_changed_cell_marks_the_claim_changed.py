"""Guard (ADR 2 §3, decision 2026-12-14 "follow the latest version") for data sources: evidence on CSV
rows follows a new version. A row inserted above the cited one moves the citation silently (same span
hash, the review stays ``verified``); a changed cell in the cited span makes the claim ``changed`` and
keeps the previous version and selector; a deleted row is ``lost``. Columns follow by header name, also
when cited by number. With a ``row_key`` the rows follow by their key, so re-sorting the table keeps
the citation and a row whose key is gone is lost; the key must identify every row."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from sources_support import claim, claim_on_sentence, setup, tool, upload, verify
from writing_fakes import fakes  # noqa: F401

CSV = "model,precision,f1\nbaseline,0.61,0.58\nbert,0.70,0.68\nours,0.73,0.702\n"


def _evidence(s, cid) -> dict:
    (item,) = [e for e in claim(s["member"], s, cid)["evidence"] if e["type"] == "source"]
    return item


def _put(s, text: str):
    made = upload(s["member"], s["pid"], text, name="results.csv", key="results-csv")
    assert made.status_code == 201, made.text
    return made.json()


def test_an_inserted_row_moves_the_citation_and_a_changed_cell_marks_the_claim_changed(app, fakes):
    s = setup(app, fakes)
    first = upload(s["member"], s["pid"], CSV, name="results.csv").json()
    assert (first["kind"], first["format"], first["key"]) == ("data", "csv", "results-csv")
    cid = claim_on_sentence(s, ["src:results-csv#row:3"])
    item = _evidence(s, cid)
    assert item["text"] == "model | precision | f1\nours | 0.73 | 0.702"
    assert item["locator"] == {"kind": "rows", "start": 3, "end": 3}
    verify(s, cid)
    fingerprint = claim(s["member"], s, cid)["fingerprint"]

    moved = _put(s, CSV.replace("baseline,", "random,0.50,0.49\nbaseline,"))
    item = _evidence(s, cid)
    assert item["address"] == f"src:results-csv@{moved['head']['version']}#row:4"
    assert item["prev_version"] is None
    after = claim(s["member"], s, cid)
    assert after["fingerprint"] == fingerprint and after["review"]["status"] == "verified"

    edited = _put(s, CSV.replace("baseline,", "random,0.50,0.49\nbaseline,").replace("0.702", "0.72"))
    item = _evidence(s, cid)
    assert item["address"] == f"src:results-csv@{edited['head']['version']}#row:4"
    assert (item["prev_version"], item["prev_selector"]) == (moved["head"]["version"], "row:4")
    assert "0.72" in item["text"] and claim(s["member"], s, cid)["review"]["status"] == "changed"


def test_an_edit_in_another_row_leaves_the_claim_alone_and_a_deleted_row_is_lost(app, fakes):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CSV, name="results.csv")
    cid = claim_on_sentence(s, ["src:results-csv#cell:2:f1"])
    verify(s, cid)
    _put(s, CSV.replace("0.61", "0.62"))
    assert claim(s["member"], s, cid)["review"]["status"] == "verified"
    _put(s, CSV.replace("0.61", "0.62").replace("bert,0.70,0.68\n", ""))
    item = _evidence(s, cid)
    assert item["state"] == "lost" and claim(s["member"], s, cid)["review"]["status"] == "changed"


def test_columns_follow_by_header_name_also_when_cited_by_number(app, fakes):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CSV, name="results.csv")
    by_number = claim_on_sentence(s, ["src:results-csv#cell:3:3"])
    by_name = claim_on_sentence(s, ["src:results-csv#col:precision"],
                                sentence="We build a new tool.")
    verify(s, by_number)
    verify(s, by_name)
    swapped = "model,f1,precision\nbaseline,0.58,0.61\nbert,0.68,0.70\nours,0.702,0.73\n"
    _put(s, swapped)
    assert _evidence(s, by_number)["selector"] == "cell:3:2"
    assert _evidence(s, by_name)["selector"] == "col:precision"
    assert claim(s["member"], s, by_number)["review"]["status"] == "verified"
    assert claim(s["member"], s, by_name)["review"]["status"] == "verified"
    _put(s, swapped.replace("precision", "prec"))
    assert _evidence(s, by_name)["state"] == "lost"


def test_with_a_row_key_rows_follow_by_key_through_a_resorted_table(app, fakes):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CSV, name="results.csv")
    refused = tool(s["token"], "set_source_row_key", source="results-csv", row_key=["precision", "nope"])
    assert refused.status_code == 422 and "nope" in refused.text
    repeated = upload(s["member"], s["pid"], "a,b\nx,1\nx,2\n", name="dup.csv").json()
    dup = tool(s["token"], "set_source_row_key", source=repeated["key"], row_key=["a"])
    assert dup.status_code == 422 and "repeats" in dup.text
    keyed = tool(s["token"], "set_source_row_key", source="results-csv", row_key=["model"])
    assert keyed.status_code == 200, keyed.text
    assert keyed.json()["source"]["settings"] == {"row_key": ["model"]}

    cid = claim_on_sentence(s, ["src:results-csv#row:2"])
    verify(s, cid)
    resorted = "model,precision,f1\nours,0.73,0.702\nbert,0.70,0.68\nbaseline,0.61,0.58\n"
    _put(s, resorted)
    assert _evidence(s, cid)["selector"] == "row:2"
    _put(s, resorted.replace("ours,0.73,0.702\nbert", "bert"))
    assert _evidence(s, cid)["selector"] == "row:1"
    assert claim(s["member"], s, cid)["review"]["status"] == "verified"
    _put(s, "model,precision,f1\nbaseline,0.61,0.58\n")
    assert _evidence(s, cid)["state"] == "lost"

    cleared = s["member"].put(f"/api/projects/{s['pid']}/sources/results-csv/settings", json={"row_key": []})
    assert cleared.status_code == 200 and cleared.json()["settings"] == {}
    unique_column = s["member"].put(f"/api/projects/{s['pid']}/sources/{repeated['key']}/settings",
                                    json={"row_key": ["b"]})
    assert unique_column.status_code == 200
    note = s["member"].post(f"/api/projects/{s['pid']}/sources/notes", json={"text": "x", "name": "n"}).json()
    not_a_table = s["member"].put(f"/api/projects/{s['pid']}/sources/{note['key']}/settings",
                                  json={"row_key": ["a"]})
    assert not_a_table.status_code == 409
