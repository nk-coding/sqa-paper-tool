"""Guard: an agent token's calls of one user serialise on a per-user lock only where a budget is read
and charged (confidential papers and sources), and only from that point on: a search on an open paper
never takes the lock, and a search's model calls (embedding, reranking) run before it. One slow
``search_paper`` no longer holds up every other call of the user. A search an agent waits for gives
the model server ``QUICK_*_SECONDS`` and then answers from the keyword arms."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import llm
from sqa_papers.access import budget, search


def _record(monkeypatch) -> list[str]:
    events: list[str] = []
    real_lock = budget.lock_user
    monkeypatch.setattr(budget, "lock_user", lambda conn, viewer: (events.append("lock"),
                                                                   real_lock(conn, viewer)))
    monkeypatch.setattr(llm, "rerank", lambda query, docs, timeout=60: events.append(f"rerank:{timeout}"))
    return events


def test_a_search_on_an_open_paper_takes_no_lock_and_waits_briefly_for_the_reranker(app, fakes, monkeypatch):
    s = setup_project(app, fakes)
    events = _record(monkeypatch)
    out = tool(s["token"], "search_paper", paper=s["paper"]["ref"], query="attention")
    assert out.status_code == 200, out.text
    assert events == [f"rerank:{search.QUICK_RERANK_SECONDS}"]


def test_a_search_on_a_confidential_paper_locks_after_its_model_calls(app, fakes, monkeypatch):
    s = setup_project(app, fakes)
    events = _record(monkeypatch)
    out = tool(s["token"], "search_paper", paper=s["secret"]["ref"], query="attention")
    assert out.status_code == 200, out.text
    assert events and events[0].startswith("rerank:") and "lock" in events
