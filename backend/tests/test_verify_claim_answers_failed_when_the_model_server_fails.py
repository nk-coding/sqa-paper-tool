"""Guard: ``verify_claim`` always answers in one of its documented shapes. When the judge's model call
fails (an outage of the model server), the answer is ``{job_id, status: "failed", error, hint}`` instead
of a bare ``{paper, paper_id}`` or an error page."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, temp_db  # noqa: F401
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import llm


def test_a_failing_model_server_gives_status_failed(app, fakes, monkeypatch):
    s = setup_project(app, fakes)
    verifier, _ = agent_client(app, s["member"], scopes=("read", "verify"), project_id=s["pid"])

    def down(*_a, **_k):
        raise RuntimeError("llm-proxy: 503 no capacity")

    monkeypatch.setattr(llm, "chat_completion", down)
    out = tool(verifier, "verify_claim", paper=s["secret"]["ref"], claim="attention sentence 2 holds")
    assert out.status_code == 200, out.text
    body = out.json()
    assert body["status"] == "failed" and body["job_id"] and "503" in body["error"]
    status = tool(verifier, "verify_status", job_id=body["job_id"]).json()
    assert status["status"] == "failed"
