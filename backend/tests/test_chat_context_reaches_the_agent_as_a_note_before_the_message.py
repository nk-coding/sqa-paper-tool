"""Guard (chat dock): a turn may carry what the user has open — the manuscript file with its selected
lines, or a paper with its selected item. The agent reads it as a note in front of the message (kept
in the chat history), the stored question stays the plain message, a paper outside the chat's scope
is never named, and a malformed selection is refused."""
# ruff: noqa: F811

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from langchain_core.messages import HumanMessage
from reorg_agents_support import held_paper, project_of

from sqa_papers.chat import scope as S
from sqa_papers.chat import store
from sqa_papers.chat.context import MAX_SELECTION_CHARS, context_note

SCOPE = S.Scope("project", [{"id": "p-1", "ref": "arxiv:1706.03762", "title": "Attention"}])


def test_the_note_names_the_file_lines_and_the_selected_text():
    sel = {"start_line": 3, "end_line": 5, "text": "We use X."}
    note = context_note({"file": "sections/intro.tex", "selection": sel}, SCOPE)
    assert "sections/intro.tex, lines 3-5" in note and "We use X." in note
    assert note.endswith("Message:\n")
    one = context_note({"file": "main.tex", "selection": {"start_line": 7, "end_line": 7, "text": ""}}, SCOPE)
    assert "main.tex, cursor at line 7" in one
    big = {"start_line": 1, "end_line": 9, "text": "x" * 9000}
    long = context_note({"file": "a.tex", "selection": big}, SCOPE)
    assert "x" * MAX_SELECTION_CHARS in long and "x" * (MAX_SELECTION_CHARS + 1) not in long


def test_the_note_names_a_paper_of_the_scope_only():
    note = context_note({"paper_id": "p-1", "item_key": "fig:3"}, SCOPE)
    assert "P1 arxiv:1706.03762 — Attention" in note and "arxiv:1706.03762#fig:3" in note
    assert context_note({"paper_id": "elsewhere", "item_key": "fig:3"}, SCOPE) == ""
    assert context_note(None, SCOPE) == "" and context_note({}, SCOPE) == ""


def test_a_turn_with_context_keeps_the_plain_question_and_gives_the_agent_the_note(app):
    owner, _ = signed_in(app)
    pid = project_of(owner, "Dock")
    paper = held_paper(pid)
    chat = owner.post(f"/api/projects/{pid}/chats", json={}).json()
    url = f"/api/projects/{pid}/chats/{chat['id']}/messages"
    context = {
        "file": "main.tex",
        "selection": {"start_line": 2, "end_line": 4, "text": "Transformers are fast."},
        "paper_id": str(paper["id"]),
        "item_key": "s:1",
    }
    resp = owner.post(url, json={"message": "Is this supported?", "context": context})
    assert resp.status_code == 200, resp.text
    detail = owner.get(f"/api/projects/{pid}/chats/{chat['id']}").json()
    assert detail["turns"][0]["user_text"] == "Is this supported?"
    human = [m for m in store.load_messages(chat["id"]) if isinstance(m, HumanMessage)]
    assert human and human[0].content.endswith("Is this supported?")
    assert "main.tex, lines 2-4" in human[0].content and f"{paper['ref']}#s:1" in human[0].content


def test_a_selection_ending_before_it_starts_is_refused(app):
    owner, _ = signed_in(app)
    pid = project_of(owner, "Dock")
    chat = owner.post(f"/api/projects/{pid}/chats", json={}).json()
    bad = {"file": "main.tex", "selection": {"start_line": 5, "end_line": 2, "text": "x"}}
    url = f"/api/projects/{pid}/chats/{chat['id']}/messages"
    resp = owner.post(url, json={"message": "?", "context": bad})
    assert resp.status_code == 422
