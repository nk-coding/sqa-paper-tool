"""Guard: positions are used only when the shadow (position) build is laid out like the real build —
same page count, same words in the same order on the same baselines, sideways within a point
(builds/layout.py). Otherwise the build's positions are ``unavailable`` with the reason, the browser
keeps word matching, and the PDF served is still the real one. The compile service is faked."""
# ruff: noqa: F811

from __future__ import annotations

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from pdf_writer import text_pdf
from positions_fakes import REAL, SENTENCE, FakeCompiler, pdf, project_with_thread
from test_projects_support import live_text, owner_with_project  # noqa: F401

from sqa_papers.builds import client, layout, positions


def _positions_of(app, monkeypatch, shadow: bytes) -> tuple[dict, bytes]:
    monkeypatch.setattr(client, "compile", FakeCompiler(shadow=shadow))
    monkeypatch.setattr(positions, "DEBOUNCE", 0)
    owner, _, project = owner_with_project(app)
    project_with_thread(owner, project["id"])
    build = owner.post(f"/api/projects/{project['id']}/compile").json()
    assert positions.run_due() == 1
    return owner.get(build["positions_url"]).json(), owner.get(build["pdf_url"]).content


@pytest.mark.parametrize(("shadow", "reason"), [
    (pdf(["Introduction", SENTENCE], dy=3), "moved"),
    (pdf(["Introduction", SENTENCE], pages=2), "page count"),
    (pdf(["Introduction", SENTENCE.replace("attention", "focus")]), "text differs"),
])
def test_a_different_shadow_layout_gives_unavailable_with_the_reason(app, live_text, monkeypatch, shadow,
                                                                    reason):
    body, served = _positions_of(app, monkeypatch, shadow)
    assert body["status"] == "unavailable" and reason in body["reason"], body
    assert "layout differs" in body["reason"]
    assert body["items"] == {} and body["sentences"] == []
    assert served == REAL


def test_the_same_layout_gives_ready(app, live_text, monkeypatch):
    body, served = _positions_of(app, monkeypatch, REAL)
    assert body["status"] == "ready" and body["items"]
    assert served == REAL


def test_suppressed_protrusion_at_a_line_edge_is_within_the_tolerance():
    real = pdf(["Introduction", SENTENCE])
    assert layout.difference(real, shifted(0.5)) is None
    assert "sideways" in (layout.difference(real, shifted(2.0)) or "")


def shifted(dx: float) -> bytes:
    """The real test PDF with the sentence's line moved ``dx`` points to the right."""
    return text_pdf([[(72, 100, "Introduction"), (72 + dx, 114, SENTENCE)]])
