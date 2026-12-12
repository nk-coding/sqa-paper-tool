"""Guard: ``cite_item`` does in one call what a drag from the literature into the editor does — the
paper gets its key, ``\\cite{key}`` lands at the place (appended to a cite right before it, never nested),
the sentence becomes a claim with the item as evidence (an existing claim takes the evidence) — only
for editors with ``projects:write``, confidential papers included (decision 2026-12-11: tokens may use
them as evidence), and a quotation is charged like an excerpt. The pure insertion rules are mirrored by
the editor (frontend ``citeDrop.ts``)."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import citing

TEXT = ("\\documentclass{article}\n\\begin{document}\nTransformers are fast. They scale well.\n"
        "\\end{document}\n")


def _tool(client, name, **args):
    return client.post(f"/api/v1/agent/tools/{name}", json=args)


def test_a_cite_goes_after_a_word_with_a_tie_and_into_a_cite_right_before_it():
    assert citing.cite_edit("fast. ", 4, "k")["insert"] == "~\\cite{k}"
    assert citing.cite_edit("fast. ", 6, "k")["insert"] == "\\cite{k}"
    merged = citing.cite_edit("fast~\\citep[p.~3]{a}  more", 21, "b")
    assert (merged["from"], merged["insert"]) == (19, ",b")
    inside = citing.cite_edit("see \\cite{a, } now", 13, "b")
    assert (inside["from"], inside["insert"]) == (13, "b")
    again = citing.cite_edit("see \\cite{a,b}", 14, "b")
    assert again["insert"] == "" and (again["cite_start"], again["cite_end"]) == (4, 14)
    assert citing.cite_edit("\\nocite{a} ", 11, "b")["insert"] == "\\cite{b}"


def test_a_quotation_is_escaped_capped_and_follows_csquotes():
    assert citing.latex_escape("50% of $x_1$ & {y}") == "50\\% of \\$x\\_1\\$ \\& \\{y\\}"
    plain = citing.quote_edit("Hi", 2, "k", "a  b", csquotes=False)["insert"]
    assert plain == " ``a b''~\\cite{k}"
    assert citing.quote_edit("", 0, "k", "a", csquotes=True)["insert"] == "\\enquote{a}~\\cite{k}"
    long = citing.quote_text("word " * 200)
    assert long.endswith("~\\ldots{}") and len(long) <= citing.MAX_QUOTE_CHARS + 10
    assert citing.loads_csquotes("\\usepackage[autostyle]{babel,csquotes}")
    assert not citing.loads_csquotes("% \\usepackage{csquotes}\n")


def test_cite_item_cites_links_a_claim_and_reuses_it_for_a_second_item(app, fakes):
    user, owner = signed_in(app)
    pid = make_project(owner)
    writer, _ = agent_client(app, user, scopes=("projects:read", "projects:write"), project_id=pid)
    fid = add_file(fakes, pid, "main.tex", TEXT)
    paper, other = held_paper(pid), held_paper(pid)

    resp = _tool(writer, "cite_item", path="main.tex", after="Transformers are fast", paper=paper["ref"],
                 item_key="s:1")
    assert resp.status_code == 200, resp.text
    out = resp.json()
    key = out["key"]
    assert f"Transformers are fast~\\cite{{{key}}}. They" in fakes.docs.texts[fid]
    claims = _tool(writer, "list_project_claims").json()["claims"]
    assert [c["id"] for c in claims] == [out["claim_id"]]
    assert claims[0]["anchor"]["quote"] == f"Transformers are fast~\\cite{{{key}}}."
    assert claims[0]["kind"] == "citation" and claims[0]["cite_keys"] == [key]

    resp = _tool(writer, "cite_item", path="main.tex", after=f"\\cite{{{key}}}", paper=other["ref"],
                 item_key="s:2")
    assert resp.status_code == 200, resp.text
    second = resp.json()
    assert f"\\cite{{{key},{second['key']}}}." in fakes.docs.texts[fid]
    assert second["claim_id"] == out["claim_id"]
    claims = _tool(writer, "list_project_claims").json()["claims"]
    assert sorted(e["address"] for e in claims[0]["evidence"]) == sorted(
        [f"{paper['ref']}#s:1", f"{other['ref']}#s:2"])


def test_cite_item_refuses_readers_cites_confidential_papers_and_charges_quotes(app, fakes):
    user, owner = signed_in(app)
    pid = make_project(owner)
    reader, _ = agent_client(app, user, scopes=("projects:read",), project_id=pid)
    writer, created = agent_client(app, user, scopes=("projects:read", "projects:write"), project_id=pid)
    fid = add_file(fakes, pid, "main.tex", TEXT)
    secret, public = held_paper(pid, confidential=True), held_paper(pid)

    assert _tool(reader, "cite_item", path="main.tex", offset=5, paper=public["ref"],
                 item_key="s:1").status_code == 403
    resp = _tool(writer, "cite_item", path="main.tex", after="Transformers are fast", paper=secret["ref"],
                 item_key="s:1")
    assert resp.status_code == 200, resp.text
    assert f"Transformers are fast~\\cite{{{resp.json()['key']}}}." in fakes.docs.texts[fid]

    resp = _tool(writer, "cite_item", path="main.tex", after="They scale well.", paper=public["ref"],
                 item_key="s:3", quote=True)
    assert resp.status_code == 200, resp.text
    assert "They scale well. ``Attention sentence 3 " in fakes.docs.texts[fid]
    with db.connection() as conn:
        row = conn.execute("SELECT chars_returned FROM audit_log WHERE token_id = %s AND tool = 'cite_item' "
                           "AND status = 'ok' AND paper_id = %s",
                           (created["token"]["id"], public["id"])).fetchone()
    assert row["chars_returned"] == 200
