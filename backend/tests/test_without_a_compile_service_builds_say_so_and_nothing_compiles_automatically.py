"""Guard: with ``COMPILER_URL`` empty (Helm ``compiler.enabled: false``) a compile on request becomes
an ``error`` build whose diagnostics say compiling is not available here, a word count answers 503
with the same reason, and the automatic builder skips every project (docs/develop/compile.md)."""
# ruff: noqa: F811

from __future__ import annotations

from db_fixtures import app, override, temp_db  # noqa: F401
from test_projects_support import live_text, owner_with_project  # noqa: F401

from sqa_papers.builds import auto, client


def test_a_compile_without_a_compile_service_explains_why(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    with override(compiler_url=""):
        build = owner.post(f"/api/projects/{pid}/compile").json()
        words = owner.get(f"/api/projects/{pid}/wordcount")
        assert auto.wants_builds({"manuscript": True, "settings": {}}) is False
    assert build["status"] == "error"
    assert any(d["message"] == client.NOT_CONFIGURED for d in build["diagnostics"]), build["diagnostics"]
    assert words.status_code == 503 and "not available on this server" in words.text
    assert auto.wants_builds({"manuscript": True, "settings": {}}) is True
