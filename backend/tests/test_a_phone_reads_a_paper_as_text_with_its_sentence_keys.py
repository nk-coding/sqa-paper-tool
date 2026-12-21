"""Guard (ADR 7 §3, the phone's Literature reader): ``GET /papers/{id}/text`` gives members the paper as
reflowed text, in reading order: headings with their level, paragraphs carrying their sentences' keys
(so cited evidence can be marked), figures with captions; no references. Agent tokens and share-link
guests never get it (tokens read papers through the agent tools, capped for confidential papers)."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, ready_paper, temp_db  # noqa: F401
from psycopg.types.json import Jsonb
from reorg_agents_support import hold, project_of, signed_in

from sqa_papers import db


def _add(paper: dict, kind: str, key: str, ordinal: int, text: str, label: str | None = None) -> None:
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO items (file_id, paper_id, kind, key, ordinal, label, text, locator, section_key) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'sec:1')",
            (paper["current_file_id"], paper["id"], kind, key, ordinal, label, text,
             Jsonb({"page": 2, "rects": []})),
        )


def test_members_read_headings_paragraphs_and_figures_in_order(app):
    client, _user = signed_in(app)
    project = project_of(client)
    paper = ready_paper(sentences=0)
    _add(paper, "paragraph", "p:1", 1, "Attention is all. It helps.")
    _add(paper, "sentence", "s:1", 2, "Attention is all.")
    _add(paper, "sentence", "s:2", 3, "It helps.")
    _add(paper, "figure", "fig:1", 4, "", "Figure 1")
    _add(paper, "section", "sec:2.1", 5, "Details", "2.1 Details")
    _add(paper, "sentence", "s:3", 6, "Loose sentence.")
    _add(paper, "section", "sec:references", 7, "References", "References")
    hold(project, paper["id"])

    res = client.get(f"/api/projects/{project}/papers/{paper['id']}/text")
    assert res.status_code == 200, res.text
    blocks = res.json()["blocks"]
    assert [(b["kind"], b["key"]) for b in blocks] == [
        ("section", "sec:1"), ("paragraph", "p:1"), ("figure", "fig:1"), ("section", "sec:2.1"),
        ("paragraph", None),
    ]
    assert blocks[0]["level"] == 1 and blocks[3]["level"] == 2 and blocks[3]["label"] == "2.1 Details"
    # Each sentence carries its citation markers (ADR 12 §1; none in this paper).
    assert blocks[1]["sentences"] == [{"key": "s:1", "text": "Attention is all.", "citations": []},
                                      {"key": "s:2", "text": "It helps.", "citations": []}]
    assert blocks[4]["sentences"] == [{"key": "s:3", "text": "Loose sentence.", "citations": []}]
    assert blocks[2]["label"] == "Figure 1" and blocks[2]["page"] == 2


def test_agent_tokens_do_not_get_the_whole_text(app):
    client, _user = signed_in(app)
    project = project_of(client)
    paper = ready_paper(sentences=2)
    hold(project, paper["id"], confidential=True)
    agent, _token = agent_client(app, client, project_id=project)
    assert agent.get(f"/api/projects/{project}/papers/{paper['id']}/text").status_code in (401, 403)
