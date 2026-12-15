"""Guard (docs/develop/llm-calls.md "Usage recording"): every completed model request writes one
``llm_usage`` row (migration 028) with the provider's token counts, attributed to the project, user
and kind of the work around it (outermost attribution wins); the mock models report deterministic
usage; recording never breaks the call."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

import httpx
import pytest
from db_fixtures import app, override, signed_in, temp_db  # noqa: F401
from langchain_core.messages import AIMessageChunk, HumanMessage
from langchain_core.outputs import ChatGenerationChunk, LLMResult
from test_projects_support import new_project

from sqa_papers import db, llm, llm_usage
from sqa_papers.llm_mock import tokens


def _rows(project_id=None) -> list[dict]:
    llm_usage.flush()
    with db.connection() as conn:
        return conn.execute(
            "SELECT project_id::text, user_id::text, model, role, kind, prompt_tokens, completion_tokens"
            " FROM llm_usage WHERE project_id IS NOT DISTINCT FROM %s::uuid ORDER BY id",
            (project_id,)).fetchall()


@pytest.fixture
def project(app):
    client, user = signed_in(app)
    return new_project(client), user


def test_a_chat_turn_records_each_agent_round_for_its_project_and_user(app):
    client, user = signed_in(app)
    pid = new_project(client)["id"]
    chat = client.post(f"/api/projects/{pid}/chats", json={}).json()
    resp = client.post(f"/api/projects/{pid}/chats/{chat['id']}/messages", json={"message": "What is new?"})
    assert resp.status_code == 200, resp.text
    rows = _rows(pid)
    assert rows, "every agent round is a row"
    assert {(r["kind"], r["role"], r["user_id"]) for r in rows} == {("chat", "chat", str(user["id"]))}
    assert all(r["prompt_tokens"] > 0 and r["completion_tokens"] > 0 for r in rows)


def test_a_blocking_completion_records_the_mock_tokens_for_the_attributed_project(project):
    proj, user = project
    messages = [{"role": "user", "content": "How large is the attention window?"}]
    with llm_usage.attribute(proj["id"], user["id"], "claim_check"):
        answer = llm.chat_completion(messages, model="chat-m")
    [row] = _rows(proj["id"])
    assert row == {"project_id": proj["id"], "user_id": str(user["id"]), "model": "chat-m", "role": "chat",
                   "kind": "claim_check", "prompt_tokens": tokens(messages[0]["content"]),
                   "completion_tokens": tokens(answer)}


def test_the_outer_attribution_wins_and_inner_ones_only_fill_gaps(project):
    proj, user = project
    with llm_usage.attribute(proj["id"], None, "chat"):
        with llm_usage.attribute("00000000-0000-0000-0000-000000000000", user["id"], "tool:verify_claim"):
            llm.chat_completion([{"role": "user", "content": "x"}], model="chat-m")
    [row] = _rows(proj["id"])
    assert (row["kind"], row["user_id"]) == ("chat", str(user["id"]))


def test_a_streamed_langchain_model_records_its_usage_once_per_request(project):
    proj, user = project
    with llm_usage.attribute(proj["id"], user["id"], "chat"):
        chunks = list(llm.make_llm("agent-m").stream([HumanMessage(content="Summarise the papers please")]))
    [row] = _rows(proj["id"])
    assert row["model"] == "agent-m" and row["role"] == "chat"
    assert row["prompt_tokens"] == tokens("Summarise the papers please")
    assert row["completion_tokens"] == tokens("".join(str(c.content) for c in chunks))


def test_embeddings_and_vision_calls_are_recorded_with_their_role(project):
    from images_support import picture

    proj, _ = project
    with override(embed_model="embed-m"), llm_usage.attribute(proj["id"], None, "ingest_file"):
        llm.embed(["one passage", "another passage"])
        llm.vision_completion("Describe it", picture(), model="vision-m")
    rows = _rows(proj["id"])
    assert [(r["role"], r["model"], r["kind"]) for r in rows] == [
        ("embed", "embed-m", "ingest_file"), ("vision", "vision-m", "ingest_file")]
    assert rows[0]["prompt_tokens"] == tokens("one passage") + tokens("another passage")


def test_a_job_is_attributed_to_the_project_owning_its_paper(project):
    proj, _ = project
    with db.connection() as conn:
        paper = conn.execute("INSERT INTO papers (ref, title, project_id) VALUES ('sqa:usage-job', 't', %s)"
                             " RETURNING id", (proj["id"],)).fetchone()
    with llm_usage.for_job("describe_figures", {"paper_id": str(paper["id"])}):
        llm.chat_completion([{"role": "user", "content": "x"}], model="chat-m")
    assert [r["kind"] for r in _rows(proj["id"])] == ["describe_figures"]


def test_a_call_without_attribution_is_recorded_without_project(temp_db):
    before = len(_rows(None))
    llm.chat_completion([{"role": "user", "content": "unattributed"}], model="lonely-m")
    rows = _rows(None)
    assert len(rows) == before + 1 and rows[-1]["kind"] == "chat" and rows[-1]["user_id"] is None


def test_a_failing_insert_never_breaks_the_model_call(project, monkeypatch):
    proj, _ = project

    def broken(rows):
        raise RuntimeError("database gone")

    monkeypatch.setattr(llm_usage, "_insert", broken)
    with llm_usage.attribute(proj["id"], None, "chat"):
        answer = llm.chat_completion([{"role": "user", "content": "still answers"}], model="m")
    assert answer.startswith("(mock)")
    llm_usage.flush()  # the writer met the failure, logged it and dropped the row
    monkeypatch.undo()
    assert _rows(proj["id"]) == []


def test_the_real_client_reads_the_openai_usage_block(project, monkeypatch):
    proj, _ = project
    body = {"choices": [{"message": {"content": "ok"}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 7}}
    monkeypatch.setattr(llm, "post_with_retries", lambda url, **kw: httpx.Response(
        200, json=body, request=httpx.Request("POST", url)))
    with override(llm_provider="openai"), llm_usage.attribute(proj["id"], None, "claim_check"):
        assert llm.chat_completion([{"role": "user", "content": "x"}], model="real-m") == "ok"
    [row] = _rows(proj["id"])
    assert (row["prompt_tokens"], row["completion_tokens"]) == (120, 7)


def test_streamed_requests_ask_for_usage_and_take_it_from_the_final_chunk():
    with override(llm_provider="openai", llm_api_key="none"):
        model = llm.make_llm("real-m")
    assert model._should_stream_usage() is True, "stream_options.include_usage must be requested"
    final = AIMessageChunk(content="ab") + AIMessageChunk(
        content="", usage_metadata={"input_tokens": 50, "output_tokens": 3, "total_tokens": 53})
    assert llm_usage.from_langchain(LLMResult(generations=[[ChatGenerationChunk(message=final)]])) == (50, 3)
    assert llm_usage.from_openai({"usage": {"total_tokens": 9}}) == (9, 0), "rerank reports only a total"
    assert llm_usage.from_openai({"data": []}) == (0, 0)
