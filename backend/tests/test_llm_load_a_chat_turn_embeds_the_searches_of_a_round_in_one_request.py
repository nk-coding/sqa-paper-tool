"""Every request to another model may make the GPU server swap models (docs/develop/llm-calls.md).
A chat turn therefore embeds all paper-search queries of one model round in one request before the
round's tools run (chat → embed → rerank, rerank → chat instead of chat → embed → rerank → embed →
rerank → chat), a query already embedded is served from the cache, and the turn logs its model calls
and switches. The sequences come from the real code path, recorded through ``llm_trace``."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

import logging

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from llm_load_support import CHAT, EMBED, RERANK, project_with_papers, run_turn, three_models

from sqa_papers import db, llm_trace
from sqa_papers.access import search


def test_a_chat_turn_embeds_the_paper_searches_of_one_round_in_one_request(app, monkeypatch, caplog):
    _client, owner = signed_in(app)
    pid, _papers = project_with_papers(owner)
    with three_models(monkeypatch), llm_trace.listen() as seen, caplog.at_level(logging.INFO):
        events = run_turn(owner, pid)
    assert events[-1]["type"] == "done" and events[-1]["status"] == "done", events[-1]
    # round 1 searched two papers: one embedding request for both queries, then both reranks
    assert seen[:5] == [("chat", CHAT, 1), ("embed", EMBED, 2), ("rerank", RERANK, 30),
                        ("rerank", RERANK, 30), ("chat", CHAT, 1)]
    embeds = [n for role, _m, n in seen if role == "embed"]
    assert sum(embeds) == 5 and len(embeds) <= 4  # 5 distinct queries; one per request before
    assert any("model switches" in r.getMessage() and "chat turn" in r.getMessage() for r in caplog.records)


def test_a_query_is_embedded_once_however_often_it_is_searched(app, monkeypatch):
    _client, owner = signed_in(app)
    _pid, papers = project_with_papers(owner)
    with three_models(monkeypatch), llm_trace.listen() as seen, db.connection() as conn:
        for paper in papers + papers:
            search.search_file(conn, str(paper["current_file_id"]), "attention sentence 4")
    assert [role for role, _m, _n in seen] == ["embed", "rerank", "rerank", "rerank", "rerank"]


def test_switches_count_consecutive_requests_to_different_models():
    assert llm_trace.switches(["c", "e", "r", "r", "c", "c"]) == 3
    tally = llm_trace.Tally()
    for model in ("c", "e", "e", "c"):
        tally.add(model)
    assert (tally.calls, tally.switches, tally.models) == (4, 2, {"c": 2, "e": 2})
