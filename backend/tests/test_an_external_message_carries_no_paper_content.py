"""Guard (ADR 6 §7): an external message carries the review item's own text (a claim's sentence of the
manuscript, a review note, a comment) and never paper content: no evidence quote or item text, no
evidence note, and nothing the recipient could not read in the app (an agent's suggestion stays
withheld until a member accepts it)."""
# ruff: noqa: F811

from db_fixtures import add_member, app, signed_in, temp_db  # noqa: F401
from notify_support import channels_on, directory_mail, sent, sweep, watch
from verify_support import SENTENCE, put_review, setup_project, tool
from writing_fakes import fakes  # noqa: F401

PAPER_TEXT = "x" * 12  # the held paper's sentences are "Attention sentence <n> xxxxxxxx…"
NOTE = "Agent: the paper says 'Attention sentence 2 xxxxxxxxxxxx'"


def _everything(messages) -> str:
    return "\n".join(m.subject + m.text + m.html + m.markdown for m in messages)


def test_an_external_message_carries_no_paper_content(app, fakes, monkeypatch):
    channels_on(monkeypatch)
    s = setup_project(app, fakes)
    ben_client, ben = signed_in(app)
    add_member(s["member"], s["pid"], ben["id"], "editor")
    t = {"base": f"/api/projects/{s['pid']}"}
    watch(ben_client, t, "all")
    address = directory_mail(ben)

    linked = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE,
                  evidence=[f"{s['paper']['ref']}#s:2"], note=NOTE)
    assert linked.status_code == 200, linked.text
    claim_id = linked.json()["claim"]
    reviewed = put_review(s["member"], s["pid"], claim_id, "verified", note="Checked the table")
    assert reviewed.status_code == 200
    suggested = s["token"].post(f"{t['base']}/suggestions", json={
        "file_id": s["fid"], "start": 0, "end": 9, "replacement": "Attention sentence 2 " + PAPER_TEXT,
        "rationale": NOTE})
    assert suggested.status_code == 201, suggested.text

    sweep(minutes=11)
    messages = sent(address)
    assert len(messages) == 1
    text = _everything(messages)
    assert "prior work reported" in text and "Checked the table" in text  # the review items' own text
    assert PAPER_TEXT not in text and "Agent: the paper says" not in text
    assert "(über Agent)" in text  # German by default; the agent acts as its user
