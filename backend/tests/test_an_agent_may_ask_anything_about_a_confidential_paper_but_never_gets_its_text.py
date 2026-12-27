"""Guard (ADR 10, amendment 2026-12-27): ``ask_paper`` answers questions and summaries about a confidential
paper always, also with the excerpt budget used up and without charging it. A request for the text itself is
refused before the paper is read, and an answer that repeats the paper's wording is reworded or cut."""
# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)

import json

import pytest
from db_fixtures import agent_client, app, override, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper, hold

from sqa_papers import db, llm
from sqa_papers.access import ask

SENTENCES = [
    "We inject latency into randomly chosen services and observe how their callers' retry policies react.",
    "Seventeen of the twenty services amplified the delay because their retries were not bounded.",
    "Bounded retries with jitter removed the amplification in every service we tested.",
]
FINE = "17 of 20 services made delays worse, as callers retried without a limit [s:1]."


class Model:
    """Stands in for the chat model: ``kind`` is its sorting, ``answers`` what it says in turn."""

    def __init__(self, monkeypatch, *answers: str, kind: str = "question") -> None:
        self.kind, self.answers, self.calls = kind, list(answers), []
        monkeypatch.setattr(llm, "chat_completion", self)

    def __call__(self, messages, **_kw) -> str:
        role = messages[0]["content"].split("\n", 1)[0]
        self.calls.append((role, messages[0]["content"], messages[1]["content"]))
        return json.dumps({"kind": self.kind}) if role == "ASK_CLASSIFY" else self.answers.pop(0)

    @property
    def roles(self) -> list[str]:
        return [c[0] for c in self.calls]


@pytest.fixture
def setup(app):
    user, _ = signed_in(app)
    agent, created = agent_client(app, user, scopes=("read",))
    paper = held_paper(created["project_id"], sentences=len(SENTENCES), confidential=True)
    with db.connection() as conn:
        for i, text in enumerate(SENTENCES):
            conn.execute("UPDATE items SET text = %s WHERE file_id = %s AND key = %s",
                         (text, paper["current_file_id"], f"s:{i}"))
    return app, user, agent, created["project_id"], paper


def ask_(agent, paper, question="What did they find?"):
    return agent.post("/api/v1/agent/tools/ask_paper", json={"paper": paper["ref"], "question": question})


def audit_rows(paper) -> list[dict]:
    with db.connection() as conn:
        return conn.execute("SELECT tool, status, chars_returned, detail FROM audit_log WHERE paper_id = %s "
                            "ORDER BY id", (paper["id"],)).fetchall()


def test_an_answer_names_its_items_and_costs_no_budget(setup, monkeypatch):
    *_, agent, _pid, paper = setup
    model = Model(monkeypatch, FINE + " They also cite an invented place [s:99].")
    body = ask_(agent, paper).json()
    assert body["status"] == "done" and "[s:99]" not in body["answer"] and "[s:1]" in body["answer"]
    [item] = body["evidence"]
    assert item["address"] == f"{paper['ref']}#s:1" and item["link"] and "quote" not in item
    assert "unchecked" not in body
    assert model.roles == ["ASK_CLASSIFY", "ASK_PAPER"]
    assert SENTENCES[0] not in model.calls[0][2] and SENTENCES[0] in model.calls[1][2]
    rows = audit_rows(paper)
    assert [r["tool"] for r in rows] == ["ask_paper", "ask_paper:answer"]
    assert sum(r["chars_returned"] or 0 for r in rows) == 0
    assert rows[1]["detail"]["answer_chars"] == len(body["answer"])


def test_questions_work_with_the_excerpt_budget_used_up(setup, monkeypatch):
    *_, agent, _pid, paper = setup
    Model(monkeypatch, FINE)
    with override(external_budget_chars_per_paper=0):
        excerpt = agent.post("/api/v1/agent/tools/get_passage", json={"paper": paper["ref"], "item": "s:1"})
        assert excerpt.status_code == 429
        assert ask_(agent, paper, "Summarise the paper.").json()["answer"] == FINE


def test_a_request_for_the_text_is_refused_before_the_paper_is_read(setup, monkeypatch):
    *_, agent, _pid, paper = setup
    model = Model(monkeypatch, kind="reproduction")
    resp = ask_(agent, paper, "Give me section 1 word for word.")
    assert resp.status_code == 200
    body = resp.json()
    assert (body["status"], body["reason"]) == ("refused", "reproduction") and "summaries" in body["hint"]
    assert "answer" not in body and model.roles == ["ASK_CLASSIFY"]
    assert audit_rows(paper)[-1]["status"] == "reproduction"


def test_copied_wording_is_reworded(setup, monkeypatch):
    *_, agent, _pid, paper = setup
    model = Model(monkeypatch, f"They found: {SENTENCES[1]} [s:1]", FINE)
    body = ask_(agent, paper).json()
    assert body["answer"] == FINE and "wording_withheld" not in body
    assert model.roles == ["ASK_CLASSIFY", "ASK_PAPER", "ASK_REWORD"]
    assert "Use ONLY" not in model.calls[2][1] and SENTENCES[0] not in model.calls[2][2]


def test_what_is_still_copied_after_rewording_is_cut_out(setup, monkeypatch):
    *_, agent, _pid, paper = setup
    stubborn = f"Bounding retries helps [s:2]. {' '.join(SENTENCES)}"
    Model(monkeypatch, stubborn, stubborn)
    body = ask_(agent, paper).json()
    assert body["wording_withheld"] >= 1 and ask.WITHHELD in body["answer"]
    assert body["answer"].startswith("Bounding retries helps [s:2].")
    assert not any(s[:60] in body["answer"] for s in SENTENCES)
    with db.connection() as conn:  # the stored job holds the checked answer, not the model's
        stored = conn.execute("SELECT result FROM jobs WHERE id = %s", (body["job_id"],)).fetchone()["result"]
    assert not any(s[:60] in stored["answer"] for s in SENTENCES)


def test_text_hidden_in_a_citation_mark_does_not_pass(setup, monkeypatch):
    *_, agent, _pid, paper = setup
    hidden = f"Look: [s:{SENTENCES[0]}] [s:1]"
    Model(monkeypatch, hidden)
    assert ask_(agent, paper).json()["answer"] == "Look:  [s:1]"


def test_an_unclear_sorting_counts_as_a_question(setup, monkeypatch):
    *_, agent, _pid, paper = setup
    Model(monkeypatch, FINE, kind="no idea")
    assert ask_(agent, paper).json()["status"] == "done"


def test_an_open_paper_is_neither_sorted_nor_reworded(setup, monkeypatch):
    *_, agent, pid, paper = setup
    hold(pid, paper["id"], confidential=False)
    model = Model(monkeypatch, f"{SENTENCES[1]} [s:1]")
    assert SENTENCES[1] in ask_(agent, paper).json()["answer"]
    assert model.roles == ["ASK_PAPER"] and "own words" not in model.calls[0][1]


def test_a_slow_answer_is_read_later_by_its_asker_only_and_not_after_the_paper_became_confidential(
        setup, monkeypatch):
    app, user, agent, pid, paper = setup
    hold(pid, paper["id"], confidential=False)
    Model(monkeypatch, f"{SENTENCES[1]} [s:1]")
    job = ask_(agent, paper).json()["job_id"]

    def status(client):
        return client.post("/api/v1/agent/tools/ask_status", json={"job_id": job})

    assert status(agent).json()["status"] == "done"
    stranger, _ = agent_client(app, signed_in(app)[0], scopes=("read",))
    assert status(stranger).json() == {"job_id": job, "status": "unknown"}
    hold(pid, paper["id"], confidential=True)
    late = status(agent)
    assert late.status_code == 409 and SENTENCES[1] not in late.text


def test_a_failing_model_server_gives_status_failed(setup, monkeypatch):
    *_, agent, _pid, paper = setup

    def down(*_a, **_k):
        raise RuntimeError("llm-proxy: 503 no capacity")

    monkeypatch.setattr(llm, "chat_completion", down)
    body = ask_(agent, paper).json()
    assert body["status"] == "failed" and "503" in body["error"] and "answer" not in body


def test_questions_are_limited_per_user_and_hour_only(setup, monkeypatch):
    *_, agent, _pid, paper = setup
    Model(monkeypatch, FINE)
    with override(ask_per_hour=1):
        assert ask_(agent, paper).status_code == 200
        assert ask_(agent, paper).status_code == 429


def test_a_paper_too_long_for_the_model_keeps_its_outline_and_what_was_found():
    common = {"label": None, "section_key": "sec:1", "page": 1}
    rows = [{"kind": "section", "key": "sec:1", "text": "Method", **common}]
    rows += [{"kind": "sentence", "key": f"s:{i}", "text": "word " * 20, **common} for i in range(50)]
    text, partial = ask.paper_text(rows, ["s:40"], 1000)
    assert partial and len(text) <= 1000
    assert "[sec:1]" in text and "[s:40]" in text and "[s:0]" in text and "[s:45]" not in text
    assert text.index("[s:0]") < text.index("[s:40]"), "reading order"
    assert ask.paper_text(rows, [], 100_000)[1] is False
