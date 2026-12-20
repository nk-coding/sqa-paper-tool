"""Guard: the validation report (ADR 2 §7, §8) says per group who signed off and the counts, and per claim
the sentence, file:line, who verified it (display name), the checker's verdict and every evidence item
with address, version, BibTeX key and excerpt. A confidential item is listed with all of that but its
excerpt, which reads "excerpt withheld (confidential)" whoever exports (ADR 10); the checker's rationale
appears unless it quotes a run of words of confidential evidence. LaTeX is escaped, HTML has no scripts,
the zip carries the open excerpts only; share-link guests get no export (they read no paper text)."""
# ruff: noqa: F811

import base64
import io
import json
import zipfile

from db_fixtures import app, temp_db  # noqa: F401
from groups_support import assign, call, guest, make_group, two_claims, verify
from verify_support import put_signoff
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import validation_report

NAME = "Dr. Ada Example"


def _prepared(app, fakes) -> dict:
    s = two_claims(app, fakes)
    with db.connection() as conn:
        conn.execute("UPDATE users SET display_name = %s WHERE id = %s", (NAME, s["owner"]["id"]))
        for c in s["member"].get(f"/api/projects/{s['pid']}/claims").json():
            result = {"verdict": "supports", "rationale": f"RATIONALE-{c['id'][:8]}", "items": []}
            conn.execute("UPDATE claims SET check_result = %s::jsonb, check_fingerprint = %s, "
                         "checked_at = now() WHERE id = %s", (json.dumps(result), c["fingerprint"], c["id"]))
    s["gid"] = make_group(s, "RQ1 & {accuracy}_50%")
    s["member"].patch(f"{s['groups']}/{s['gid']}", json={"description": "Numbers of the evaluation"})
    assign(s, s["gid"], s["a"], s["b"])
    verify(s, s["a"], s["b"])
    signed = put_signoff(s["member"], s["groups"], s["gid"], "checked twice")
    assert signed.status_code == 200, signed.text
    return s


def _export(s, fmt: str, client=None, group: str | None = None):
    params = {"format": fmt, **({"group": group} if group else {})}
    return (client or s["member"]).get(f"{s['groups']}/report", params=params)


def test_the_markdown_report_names_reviewers_and_withholds_confidential_excerpts(app, fakes):
    s = _prepared(app, fakes)
    out = _export(s, "md", group=s["gid"])
    assert out.status_code == 200, out.text
    assert out.headers["content-disposition"].startswith('attachment; filename="validation-report-rq1')
    text = out.text
    assert "## RQ1 \\& \\{accuracy\\}\\_50%" in text and "Numbers of the evaluation" in text  # escaped
    assert text.index("**Sign-off:**") < text.index("Numbers of the evaluation")  # before the description
    assert f"Signed off by {NAME}" in text and "(current)" in text and "checked twice" in text
    assert f"verified by {NAME}" in text and "main.tex:3" in text
    assert f"`{s['paper']['ref']}#s:2`" in text and "Attention sentence 2" in text and "version 1" in text
    assert "key k2" in text  # the project's BibTeX key of the paper
    assert f"`{s['secret']['ref']}#s:4`" in text and "Attention sentence 4" not in text
    assert "excerpt withheld (confidential)" in text
    assert f"RATIONALE-{s['a'][:8]}" in text  # all of a's evidence is open
    assert f"RATIONALE-{s['b'][:8]}" in text  # b cites a confidential paper, but the rationale quotes none


def test_a_rationale_that_quotes_confidential_evidence_stays_out():
    secret = {"confidential": True, "type": "paper",
              "text": "The model reached ninety one percent on the test"}
    quoting = {"rationale": "It says the model reached ninety one percent on the test set."}
    assert validation_report._rationale(quoting, [secret]) is None
    assert validation_report._rationale({"rationale": "Supported by the table."}, [secret])
    assert validation_report._rationale({**quoting, "stale": True}, []) is None


def test_latex_html_and_zip_are_escaped_self_contained_and_carry_the_excerpts(app, fakes):
    s = _prepared(app, fakes)
    tex = _export(s, "tex").text
    body = "\n".join(line for line in tex.splitlines() if not line.startswith("%"))  # \input-able
    assert "\\documentclass" not in body and "\\usepackage" not in body
    assert "RQ1 \\& \\{accuracy\\}\\_50\\%" in tex and "\\begin{longtable}" in tex
    page = _export(s, "html").text
    assert page.startswith("<!DOCTYPE html>") and "<script" not in page.lower() and "<style>" in page
    assert "RQ1 &amp; {accuracy}_50%" in page and "Attention sentence 4" not in page
    blob = _export(s, "zip")
    assert blob.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(blob.content)).namelist()
    assert {"validation-report.md", "validation-report.tex", "validation-report.html"} <= set(names)
    evidence = [n for n in names if n.startswith("evidence/")]
    assert len(evidence) == 2 and not any(s["secret"]["ref"].replace(":", "-") in n for n in evidence)
    assert "excerpt withheld (confidential)" in tex


def test_agents_export_through_the_tool_and_guests_get_no_report(app, fakes):
    s = _prepared(app, fakes)
    md = call(s["token"], "export_validation_report", group="RQ1 & {accuracy}_50%", format="md")
    assert md.status_code == 200, md.text
    content = md.json()["content"]
    assert "Attention sentence 2" in content and "Attention sentence 4" not in content
    packed = call(s["token"], "export_validation_report", format="zip").json()
    assert zipfile.ZipFile(io.BytesIO(base64.b64decode(packed["content_base64"]))).testzip() is None
    assert _export(s, "md", client=s["token"]).status_code == 200
    assert _export(s, "md", client=guest(app, s)).status_code == 403
    assert _export(s, "pdf").status_code == 422
