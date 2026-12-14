"""Helpers for the ``test_llm_load_*`` guards (no tests here): a scripted chat model that drives a
typical agent turn (searches in two papers, a two-reader ``compare_papers``, a ``verify_claim``, a
cited answer) and the model settings of a server with separate chat, embedding and rerank models.

Every request is recorded through :mod:`sqa_papers.llm_trace`, so the guards see the real sequence
of models the llm-proxy would get."""

from __future__ import annotations

from contextlib import contextmanager

from db_fixtures import override
from reorg_agents_support import held_paper
from writing_fakes import make_project

from sqa_papers import llm, llm_mock

CHAT, EMBED, RERANK = "chat-m", "embed-m", "rank-m"


def _call(name: str, n: int, **args) -> dict:
    return {"name": name, "args": args, "id": f"c{n}-{name}-{len(args)}-{abs(hash(str(args))) % 9999}",
            "type": "tool_call"}


def _main_round(n: int) -> list[dict] | str:
    """The main agent's script: round ``n`` (0-based) → tool calls or the final answer."""
    if n == 0:
        return [_call("search", n, query="attention sentence 3", paper="P1"),
                _call("search", n, query="attention sentence 5", paper="P2")]
    if n == 1:
        return [_call("compare_papers", n, tasks=[{"task": "attention sentence 7", "paper": "P1"},
                                                  {"task": "attention sentence 8", "paper": "P2"}])]
    if n == 2:
        return [_call("verify_claim", n, paper="P1", claim="Attention sentence 2 is reported.")]
    return "Attention sentence 3 is reported [Source 1]."


def _sub_round(n: int, task: str, ref: str) -> list[dict] | str:
    if n == 0:
        return [_call("search", n, query=task, paper=ref)]
    return f"{task} [Source 1]."


def scripted_chat_model(model_name: str = CHAT):
    """``llm_mock.mock_chat_model`` stand-in that follows the scripts above."""
    from langchain_core.language_models.chat_models import BaseChatModel
    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
    from langchain_core.outputs import ChatGeneration, ChatResult

    from sqa_papers.chat import prompts

    class Scripted(BaseChatModel):
        tool_names: list[str] = []

        @property
        def _llm_type(self) -> str:
            return "sqa-scripted"

        def bind_tools(self, tools, **kwargs):  # noqa: ANN001 - LangChain signature
            return self.model_copy(update={"tool_names": [t["function"]["name"] for t in tools]})

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):  # noqa: ANN001
            system = next((str(m.content) for m in messages if isinstance(m, SystemMessage)), "")
            last_human = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
            n = sum(1 for m in messages[last_human:] if isinstance(m, AIMessage))
            if system == prompts.JUDGE_SYSTEM:
                step: list | str = '{"claims": [{"id": 1, "verdict": "supported", "reason": "ok"}]}'
            elif "compare_papers" in self.tool_names:
                step = _main_round(n)
            elif self.tool_names:
                task = str(messages[1].content)
                ref = task.split("Paper: ")[1].split(" — ")[0]
                step = _sub_round(n, task.split("\n")[0].removeprefix("Task: "), ref)
            else:
                step = "Final answer [Source 1]."
            msg = AIMessage(content=step) if isinstance(step, str) else AIMessage(content="", tool_calls=step)
            return ChatResult(generations=[ChatGeneration(message=msg)])

    return Scripted()


@contextmanager
def three_models(monkeypatch, *, rerank: bool = True):
    """Chat, embedding and (optionally) rerank model set; the chat model scripted; caches empty."""
    monkeypatch.setattr(llm_mock, "mock_chat_model", scripted_chat_model)
    monkeypatch.setenv("CHAT_VERIFY", "1")
    monkeypatch.delenv("LLM_SUBAGENT_MODEL", raising=False)
    llm._QUERY_CACHE.clear()
    with override(llm_provider="mock", llm_model=CHAT, llm_fast_model=CHAT, embed_model=EMBED,
                  rerank_model=RERANK if rerank else ""):
        yield


def project_with_papers(owner: dict, count: int = 2) -> tuple[str, list[dict]]:
    """A project holding ``count`` analysed papers (P1, P2, … in the chat's numbering)."""
    pid = make_project(owner)
    return pid, [held_paper(pid) for _ in range(count)]


def run_turn(owner: dict, pid: str, message: str = "What do the papers say about attention?") -> list[dict]:
    from sqa_papers.chat import engine, store

    chat = store.create_chat(str(owner["id"]), pid, "", "en")
    return list(engine.run_turn_events(chat, message))
