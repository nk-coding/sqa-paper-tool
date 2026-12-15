"""The worker groups background jobs by the llm-proxy model they call: after a job of one model the
due jobs of the same model go before jobs of another model (jobs without a model keep their place),
at most ``MAX_STREAK`` in a row so no model starves. A queue of embedding and vision jobs that
arrived interleaved then runs as embed, embed, vision, vision (one model switch, not three); every
job logs its model calls. Kinds are the test's own, so jobs elsewhere in the database don't count."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

import logging

import pytest
from db_fixtures import override, temp_db  # noqa: F401

from sqa_papers import jobs, llm_trace, worker

KINDS = {"t_embed": "embed", "t_vision": "vision", "t_plain": None}


@pytest.fixture
def ran(temp_db, monkeypatch):
    order: list[str] = []
    for kind, role in KINDS.items():
        model = {"embed": "embed-m", "vision": "vision-m"}.get(role or "")

        def run(payload, kind=kind, model=model):
            order.append(payload["name"])
            if model:
                llm_trace.record(KINDS[kind], model)

        jobs.handler(kind, model=role)(run)
    monkeypatch.setattr(worker, "_GROUP", worker._ModelGroup())
    with override(embed_model="embed-m", llm_vision_model="vision-m"):
        yield order


def _queue(*names: str) -> None:
    for name in names:
        jobs.enqueue(f"t_{name.rstrip('0123456789')}", {"name": name})


def _drain() -> None:
    while worker.run_one(list(KINDS)):
        pass


def test_jobs_of_the_current_model_run_before_jobs_of_another(ran, caplog):
    _queue("embed1", "vision1", "plain1", "embed2", "vision2")
    with caplog.at_level(logging.INFO, logger="sqa_papers.worker"):
        _drain()
    assert ran == ["embed1", "plain1", "embed2", "vision1", "vision2"]
    logged = [r.getMessage() for r in caplog.records]
    assert any("(t_vision) done after" in m and "; 1 model calls" in m for m in logged)


def test_a_long_run_of_one_model_lets_the_other_model_in_after_max_streak(ran, monkeypatch):
    monkeypatch.setattr(worker, "MAX_STREAK", 2)
    _queue("embed1", "vision1", "embed2", "embed3", "embed4")
    _drain()
    assert ran == ["embed1", "embed2", "vision1", "embed3", "embed4"]
