"""Guard (ADR 2 §7): data evidence reads well in every report format. A cited CSV row appears with its
address, kind, file name, version ``v<n>`` and selector, and its excerpt keeps the table's lines (header,
then the row; cells joined by `` | ``); a JSON pointer keeps its pretty-printed lines. Markdown quotes
each line, LaTeX escapes the cells (``|``, ``_``, ``%``, ``<``) and breaks lines with ``\\newline``,
HTML keeps the lines in a pre-wrapped block. A confidential data source is listed by address without
its rows (ADR 10)."""
# ruff: noqa: F811

import json

from db_fixtures import app, temp_db  # noqa: F401
from sources_support import claim_on_sentence, setup, upload
from writing_fakes import fakes  # noqa: F401

CSV = "model,acc_%,note\nbaseline,61.0,-\nours,70.2,<best>\n"


def _report(s, fmt: str) -> str:
    out = s["member"].get(f"/api/projects/{s['pid']}/validation-groups/report", params={"format": fmt})
    assert out.status_code == 200, out.text
    return out.text


def test_rows_and_json_excerpts_keep_their_lines_in_every_format(app, fakes):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CSV, name="results.csv")
    upload(s["member"], s["pid"], json.dumps({"rq1": {"precision": 0.873}}), name="metrics.json")
    secret = upload(s["member"], s["pid"], "a,b\n1,2\n", name="secret.csv").json()
    s["member"].patch(f"/api/projects/{s['pid']}/sources/{secret['key']}", json={"confidential": True})
    claim_on_sentence(s, ["src:results-csv#row:2", "src:metrics-json#key:/rq1",
                          f"src:{secret['key']}#row:1"])

    md = _report(s, "md")
    assert "(data, “results.csv”, version v1, row:2)" in md
    # Every value is literal Markdown (report_formats.md_text): table pipes, "_", "<" and braces come
    # escaped and leading indentation goes (it would start a code block); the lines stay.
    assert "    > model \\| acc\\_% \\| note\n    > ours \\| 70.2 \\| \\<best\\>" in md
    assert '    > \\{\n    > "precision": 0.873\n    > \\}' in md
    assert "1 \\| 2" not in md  # the confidential rows
    assert "(data, “secret.csv”, version v1, row:1, excerpt withheld (confidential))" in md

    tex = _report(s, "tex")
    assert ("model \\textbar{} acc\\_\\% \\textbar{} note \\newline ours \\textbar{} 70.2 \\textbar{} "
            "\\textless{}best\\textgreater{}") in tex
    html = _report(s, "html")
    assert "<blockquote class=code>model | acc_% | note\nours | 70.2 | &lt;best&gt;</blockquote>" in html
