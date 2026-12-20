"""Guard (ADR 2 §10, agent parity): a project-token agent does with sources what a member does. It
uploads code, writes notes, cites a project file (``add_source`` or a ``file:<path>#L…`` address), reads
them by selector, and links, replaces and removes source evidence with the existing evidence tools
(``src:`` addresses, any version); it removes sources. A cited project file is snapshotted again when the
checker runs, so a later edit moves (or changes) the evidence. Source evidence alone covers a passage
marked as needing evidence, like paper evidence. Every call is audited."""
# ruff: noqa: F811

import base64

from db_fixtures import app, temp_db  # noqa: F401
from sources_support import CODE, SENTENCE, setup
from writing_fakes import add_file, fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import link_check


def tool(client, tool_name, /, **args):
    return client.post(f"/api/v1/agent/tools/{tool_name}", json=args)


def _ok(resp) -> dict:
    assert resp.status_code == 200, resp.text
    return resp.json()


def _b64(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


def test_an_agent_uploads_reads_links_and_replaces_source_evidence(app, fakes):
    s = setup(app, fakes)
    agent = s["token"]
    made = _ok(tool(agent, "upload_source", filename="eval.py", content_base64=_b64(CODE)))["source"]
    assert made["key"] == "eval-py" and made["created_via"] == "token" and made["head"]["seq"] == 1
    note = _ok(tool(agent, "write_source_note", text="Decided: report F1.\n\nOnly test split.\n",
                    title="Decision"))["source"]
    listed = _ok(tool(agent, "list_sources"))
    assert {x["key"] for x in listed["sources"]} == {"eval-py", note["key"]} and "code" in listed["kinds"]

    read = _ok(tool(agent, "read_source", source="eval-py", selector="L2-L3"))
    assert [line["no"] for line in read["lines"]] == [2, 3] and read["address"].endswith("#L2-L3")

    linked = _ok(tool(agent, "link_evidence", path="main.tex", quote=SENTENCE,
                      evidence=["src:eval-py#L2-L3", f"src:{note['key']}#p:1"]))
    assert sorted(a.split("@")[0] for a in linked["evidence"]) == ["src:decision", "src:eval-py"]
    replaced = _ok(tool(agent, "replace_claim_evidence", claim=linked["claim"],
                        evidence=[read["address"], f"{s['paper']['ref']}#s:2"]))
    assert len(replaced["evidence"]) == 2 and not any("decision" in a for a in replaced["evidence"])
    removed = _ok(tool(agent, "remove_claim_evidence", claim=linked["claim"], address="src:eval-py#L2-L3"))
    assert removed["evidence"] == [f"{s['paper']['ref']}#s:2"]

    detail = _ok(tool(agent, "get_source", source="eval-py"))["source"]
    assert detail["versions"][0]["seq"] == 1 and detail["evidence"] == []
    gone = _ok(tool(agent, "remove_source", source=note["key"]))
    assert gone["removed"] is True
    with db.connection() as conn:
        audited = conn.execute("SELECT tool, source_id FROM audit_log WHERE token_id = %s "
                               "AND tool = 'read_source'", (s["token_id"],)).fetchall()
    assert [str(r["source_id"]) for r in audited] == [made["id"]]


def test_an_agent_cites_a_project_file_and_its_edits_follow_on_the_next_check(app, fakes):
    s = setup(app, fakes)
    fid = add_file(fakes, s["pid"], "code/eval.py", CODE)
    linked = _ok(tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE,
                      evidence=["file:code/eval.py#L4"]))
    (address,) = linked["evidence"]
    assert address.startswith("src:eval-py@") and address.endswith("#L4")
    again = _ok(tool(s["token"], "add_source", project_file="code/eval.py"))["source"]
    assert again["key"] == "eval-py" and again["path"] == "code/eval.py" and again["confidential_locked"]

    fakes.docs.texts[fid] = "# moved down\n" + CODE
    link_check.check_project(s["pid"], [linked["claim"]], background=False)
    moved = _ok(tool(s["token"], "list_project_claims"))["claims"]
    (item,) = [e for c in moved if c["id"] == linked["claim"] for e in c["evidence"]]
    assert item["selector"] == "L5" and item["version_seq"] == 2 and item["path"] == "code/eval.py"


def test_bad_addresses_and_kinds_are_refused_with_reasons(app, fakes):
    s = setup(app, fakes)
    _ok(tool(s["token"], "upload_source", filename="eval.py", content_base64=_b64(CODE)))
    for evidence, code in ((["src:eval-py#L40"], 422), (["src:eval-py#row:2"], 422),
                           (["src:nope#L1"], 404), (["file:missing.py#L1"], 404)):
        resp = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE, evidence=evidence)
        assert resp.status_code == code, (evidence, resp.text)
    binary = tool(s["token"], "upload_source", filename="blob.bin",
                  content_base64=base64.b64encode(b"\x00\x01").decode())
    assert binary.status_code == 422


def test_source_evidence_alone_settles_a_needs_evidence_mark(app, fakes):
    s = setup(app, fakes)
    claimed = "Recent studies show that transformers dominate machine translation benchmarks."
    _ok(tool(s["token"], "edit_project_file", path="main.tex", find="We build a new tool.",
                  replace=claimed + " We build a new tool."))
    _ok(tool(s["token"], "mark_needs_evidence", path="main.tex", quote=claimed))

    def flagged():
        items = _ok(tool(s["token"], "list_claim_reviews", filter="unsupported"))["items"]
        return [i["sentence"] for i in items if i["type"] == "statement"]

    assert flagged() == [claimed]
    _ok(tool(s["token"], "write_source_note", text="We decided to compare against transformers.",
             title="Decision"))
    _ok(tool(s["token"], "link_evidence", path="main.tex", quote=claimed, evidence=["src:decision#L1"]))
    assert flagged() == []
