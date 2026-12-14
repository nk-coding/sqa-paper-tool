"""Guard (ADR 2 §2, §3, §10) for reading and following data sources: uploads become ``data`` by their
extension (CSV/TSV, JSON, logs), a read answers a window with its structure (a table's header and rows,
a JSON node pretty-printed with its children and their pointers, a log's lines), and the agent tool
gives the same; for a confidential source a token gets capped lines and no structure. JSON evidence
follows its pointer: reordered keys change nothing, a changed value marks the claim ``changed``, a
pointer that is gone is ``lost``. Log evidence follows its lines like code. Selectors of another format
are refused, and project files of these formats are data sources too."""
# ruff: noqa: F811

import json

from db_fixtures import app, override, temp_db  # noqa: F401
from sources_support import claim, claim_on_sentence, setup, tool, upload, verify
from writing_fakes import add_file, fakes  # noqa: F401

CSV = "model,precision,f1\n" + "".join(f"m{n},0.{n:02d},0.{n + 1:02d}\n" for n in range(1, 31))
DOC = {"rq1": {"precision": 0.873, "recall": 0.81}, "rq2": {"runs": [1, 2, 3]}}
LOG = "".join(f"epoch {n} loss {1 / n:.3f}\n" for n in range(1, 11))


def _content(s, key: str, **params):
    got = s["member"].get(f"/api/projects/{s['pid']}/sources/{key}/content", params=params)
    assert got.status_code == 200, got.text
    return got.json()


def test_a_table_reads_as_a_window_of_rows_with_its_header(app, fakes):
    s = setup(app, fakes)
    made = upload(s["member"], s["pid"], CSV, name="results.csv").json()
    assert made["kind"] == "data" and made["format"] == "csv"
    page = _content(s, "results-csv", offset=10, limit=5)
    data = page["data"]
    assert data["type"] == "table" and data["header"] == ["model", "precision", "f1"]
    assert data["rows_total"] == 30 and data["more"] is True
    assert [r["no"] for r in data["rows"]] == [11, 12, 13, 14, 15]
    assert data["rows"][0]["cells"] == ["m11", "0.11", "0.12"]
    cell = _content(s, "results-csv", selector="cell:4:f1")
    assert cell["text"] == "f1\n0.05" and cell["locator"] == {"kind": "rows", "start": 4, "end": 4,
                                                              "cols": [3], "names": ["f1"]}
    assert cell["data"]["selection"] == {"start": 4, "end": 4, "cols": [3]}
    assert cell["address"].endswith("#cell:4:f1") and cell["label"] == "row 4, column f1"
    wrong = s["member"].get(f"/api/projects/{s['pid']}/sources/results-csv/content",
                            params={"selector": "key:/rq1"})
    assert wrong.status_code == 422 and "row:3-7" in wrong.text
    outside = s["member"].get(f"/api/projects/{s['pid']}/sources/results-csv/content",
                              params={"selector": "row:31"})
    assert outside.status_code == 422

    read = tool(s["token"], "read_source", source="results-csv", selector="row:2-3").json()
    assert [line["no"] for line in read["lines"]] == [0, 2, 3] and read["data"]["type"] == "table"
    s["member"].patch(f"/api/projects/{s['pid']}/sources/results-csv", json={"confidential": True})
    with override(external_max_sentences=3, external_max_chars=10_000):
        capped = tool(s["token"], "read_source", source="results-csv").json()
    assert capped["truncated"] and len(capped["lines"]) == 3 and "data" not in capped


def test_json_reads_by_pointer_and_follows_it(app, fakes):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], json.dumps(DOC), name="metrics.json")
    node = _content(s, "metrics-json", selector="key:/rq1")
    assert json.loads(node["text"]) == DOC["rq1"] and node["locator"] == {"kind": "pointer", "path": "/rq1"}
    assert node["data"]["value_type"] == "object" and node["data"]["children_total"] == 2
    assert node["data"]["children"][0] == {"key": "precision", "pointer": "/rq1/precision", "type": "number",
                                           "size": None, "preview": "0.873"}
    root = _content(s, "metrics-json")
    assert [c["pointer"] for c in root["data"]["children"]] == ["/rq1", "/rq2"]

    cid = claim_on_sentence(s, ["src:metrics-json#key:/rq1/precision"])
    verify(s, cid)
    reordered = {"rq2": DOC["rq2"], "rq1": {"recall": 0.81, "precision": 0.873}}
    upload(s["member"], s["pid"], json.dumps(reordered, indent=4), name="metrics.json", key="metrics-json")
    assert claim(s["member"], s, cid)["review"]["status"] == "verified"
    changed = {"rq1": {"precision": 0.9}}
    upload(s["member"], s["pid"], json.dumps(changed), name="metrics.json", key="metrics-json")
    (item,) = claim(s["member"], s, cid)["evidence"]
    assert item["state"] == "current" and item["text"] == "0.9"
    assert claim(s["member"], s, cid)["review"]["status"] == "changed"
    upload(s["member"], s["pid"], json.dumps({"rq2": {}}), name="metrics.json", key="metrics-json")
    assert claim(s["member"], s, cid)["evidence"][0]["state"] == "lost"


def test_logs_read_as_lines_and_follow_like_code(app, fakes):
    s = setup(app, fakes)
    made = upload(s["member"], s["pid"], LOG, name="train.log").json()
    assert (made["kind"], made["format"]) == ("data", "log")
    page = _content(s, "train-log", offset=2, limit=3)
    assert page["data"]["type"] == "lines" and page["data"]["lines_total"] == 10
    assert page["text"] == "epoch 3 loss 0.333\nepoch 4 loss 0.250\nepoch 5 loss 0.200"
    cid = claim_on_sentence(s, ["src:train-log#L10"])
    verify(s, cid)
    upload(s["member"], s["pid"], "starting\n" + LOG, name="train.log", key="train-log")
    (item,) = claim(s["member"], s, cid)["evidence"]
    assert item["selector"] == "L11" and claim(s["member"], s, cid)["review"]["status"] == "verified"


def test_project_files_of_data_formats_are_data_sources(app, fakes):
    s = setup(app, fakes)
    add_file(fakes, s["pid"], "results/table.tsv", "model\tf1\nours\t0.70\n")
    added = tool(s["token"], "add_source", project_file="results/table.tsv")
    assert added.status_code == 200, added.text
    assert (added.json()["source"]["kind"], added.json()["source"]["format"]) == ("data", "tsv")
    cid = claim_on_sentence(s, ["file:results/table.tsv#cell:1:f1"])
    (item,) = claim(s["member"], s, cid)["evidence"]
    assert item["text"] == "f1\n0.70" and item["kind"] == "data"
