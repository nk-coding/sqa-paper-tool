"""Guard (docs/develop/agent-api.md "Questions about a paper"): ``ask_paper`` reads a short paper in one
request. In a longer one an agent opens the sections a question needs, within its rounds and calls; a
question about the whole paper has every section read by readers whose notes are merged. The answer lists
the sections read and not read, counted by code, and the checks for copied wording hold on every path."""
# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)

import json
import re

import pytest
from db_fixtures import agent_client, app, override, signed_in, temp_db  # noqa: F401
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from psycopg.types.json import Jsonb
from reorg_agents_support import held_paper

from sqa_papers import db, llm, llm_usage
from sqa_papers.access import ask, ask_document, ask_reading

SECTIONS = {"sec:1": "Introduction", "sec:2": "Method", "sec:2.1": "Subjects", "sec:3": "Results"}
PER_SECTION = 4


def row(kind: str, key: str, text: str, section: str | None, page: int = 1) -> dict:
    return {"kind": kind, "key": key, "label": None, "text": text, "data": None, "section_key": section,
            "page": page}


def sentence(section: str, n: int) -> str:
    topic = section.removeprefix("sec:").replace(".", "")
    return f"Statement number {n} of {SECTIONS[section].lower()} tells about topic{topic}x{n}."


def paper_rows() -> list[dict]:
    rows, n = [], 0
    for key, title in SECTIONS.items():
        rows.append(row("section", key, title, None))
        for _ in range(PER_SECTION):
            rows.append(row("sentence", f"s:{n}", sentence(key, n), key))
            n += 1
    return [*rows, row("reference", "ref:1", "Someone: Something. 2020", None)]


def document() -> ask_document.Document:
    return ask_document.Document("f", "Title", paper_rows())


class Model:
    """Blocking calls answer by role; the reader agent follows ``script`` (tool calls or an answer)."""

    def __init__(self, monkeypatch, *script, scope: str = "part", **roles) -> None:
        self.script, self.scope, self.roles = list(script), scope, roles
        self.calls: list[tuple[str, str]] = []
        self.seen: list[list] = []
        monkeypatch.setattr(llm, "chat_completion", self.blocking)
        monkeypatch.setattr(llm, "make_llm", lambda _m=None, tools=None, **_k: Agent(self, bool(tools)))

    def blocking(self, messages, **_kw) -> str:
        role = messages[0]["content"].split("\n", 1)[0]
        self.calls.append((role, messages[1]["content"]))
        if role == "ASK_CLASSIFY":
            return json.dumps({"kind": "question", "scope": self.scope})
        answer = self.roles[role]
        return answer(messages[1]["content"]) if callable(answer) else answer

    def of(self, role: str) -> list[str]:
        return [text for r, text in self.calls if r == role]


class Agent:
    def __init__(self, model: Model, tools: bool) -> None:
        self.model, self.tools = model, tools

    def stream(self, messages):
        self.model.seen.append(list(messages))
        if not self.tools:
            yield AIMessage(content="Only this much is known [s:0].")
            return
        step = self.model.script.pop(0) if len(self.model.script) > 1 else self.model.script[0]
        if isinstance(step, str):
            yield AIMessage(content=step)
            return
        n = len(self.model.seen)
        yield AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"c{n}-{i}"}
                                                for i, (name, args) in enumerate(step)])


@pytest.fixture
def setup(app):
    """A confidential paper of four sections and an agent; ``ASK_WHOLE_CHARS`` makes it a long one."""
    user, _ = signed_in(app)
    agent, created = agent_client(app, user, scopes=("read",))
    paper = held_paper(created["project_id"], sentences=1, confidential=True)
    with db.connection() as conn:
        conn.execute("DELETE FROM items WHERE file_id = %s", (paper["current_file_id"],))
        for i, r in enumerate(paper_rows()):
            conn.execute("INSERT INTO items (file_id, paper_id, kind, key, ordinal, text, section_key,"
                         " locator) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                         (paper["current_file_id"], paper["id"], r["kind"], r["key"], i, r["text"],
                          r["section_key"], Jsonb({"page": 1, "rects": []})))
    with override(ask_whole_chars=100):
        yield agent, paper


def ask_(agent, paper, question="What happened in the results?") -> dict:
    resp = agent.post("/api/v1/agent/tools/ask_paper", json={"paper": paper["ref"], "question": question})
    assert resp.status_code == 200, resp.text
    return resp.json()


def tool_texts(messages) -> list[str]:
    return [m.content for m in messages if isinstance(m, ToolMessage)]


def test_an_agent_opens_the_section_it_needs_and_the_answer_says_which(setup, monkeypatch):
    agent, paper = setup
    model = Model(monkeypatch, [("read", {"key": "sec:3"})], "The outcome was good [s:12].")
    body = ask_(agent, paper)
    assert body["answer"] == "The outcome was good [s:12]." and "partial" not in body
    assert [e["key"] for e in body["evidence"]] == ["s:12"]
    assert body["sections_read"] == ["sec:3 Results"]
    assert "sec:2 Method" in body["sections_unread"]
    start = next(m.content for m in model.seen[0] if isinstance(m, HumanMessage))
    assert "sec:2.1 Subjects" in start and "OUTLINE" in start
    [read] = tool_texts(model.seen[1])
    assert sentence("sec:3", 12) in read and sentence("sec:1", 0) not in read


def test_the_agent_can_search_and_is_told_what_went_wrong(setup, monkeypatch):
    agent, paper = setup
    calls = [("search", {"query": "topic21x8"}), ("read", {"key": "sec:9"}), ("shell", {})]
    model = Model(monkeypatch, calls, "Found [s:8].")
    assert ask_(agent, paper)["answer"] == "Found [s:8]."
    hit, unknown, no_tool = tool_texts(model.seen[1])
    assert "[s:8]" in hit and "in sec:2.1" in hit
    assert unknown.startswith("Error") and "sec:9" in unknown
    assert no_tool.startswith("Error")


def test_an_agent_that_never_stops_reading_must_answer_and_the_answer_says_so(setup, monkeypatch):
    agent, paper = setup
    model = Model(monkeypatch, [("read", {"key": "sec:1"}), ("read", {"key": "sec:2"})])
    body = ask_(agent, paper)
    assert body["answer"] == "Only this much is known [s:0]." and body["partial"] is True and body["note"]
    texts = tool_texts(model.seen[-1])
    assert len(texts) == ask_reading.MAX_CALLS + 1 and texts[-1].startswith("Not read")
    assert model.seen[-1][-1].content == ask_reading.FINAL
    monkeypatch.setattr(ask_reading, "MAX_ROUNDS", 2)
    model.seen.clear()
    assert ask_(agent, paper)["partial"] is True and len(model.seen) == 3


def test_reading_ends_when_the_context_is_full_and_keeps_all_that_was_read(setup, monkeypatch):
    agent, paper = setup
    monkeypatch.setenv("AGENT_CONTEXT_CHARS", "6000")
    monkeypatch.setattr(ask_reading, "READ_CHARS", 400)
    monkeypatch.setattr(ask_reading, "_start", lambda doc, question: "x" * (5200 - len(ask_reading.EXPLORE)
                                                                          - len(ask.OWN_WORDS)))
    model = Model(monkeypatch, [("read", {"key": k}) for k in ("sec:1", "sec:3", "sec:2")])
    body = ask_(agent, paper)
    first, *rest = tool_texts(model.seen[-1])
    assert sentence("sec:1", 0) in first and rest[-1].startswith("Not read")
    assert body["partial"] is True and "sec:2 Method" in body["sections_unread"]
    assert "sec:1 Introduction" in body["sections_read"] and len(model.seen) == 2


def test_the_readers_calls_count_for_the_project(setup, monkeypatch):
    agent, paper = setup
    monkeypatch.setattr(ask_reading, "PART_CHARS", 300)
    projects = []

    def notes(_text: str) -> str:
        projects.append(llm_usage._CURRENT.get().project_id)
        return "nothing"

    Model(monkeypatch, "unused", scope="paper", ASK_NOTES=notes, ASK_MERGE="Fine [s:0].")
    ask_(agent, paper, "Summarise the paper.")
    assert len(projects) > 1 and len(set(projects)) == 1 and projects[0]


def test_the_offline_model_walks_both_ways(setup):
    agent, paper = setup
    assert ask_(agent, paper)["answer"].startswith("(mock")
    body = ask_(agent, paper, "Summarise the paper.")
    assert body["evidence"] and body["sections_unread"] == []


def test_what_the_agent_copies_is_still_cut(setup, monkeypatch):
    agent, paper = setup
    copied = " ".join(sentence("sec:3", n) for n in range(12, 16))
    Model(monkeypatch, [("read", {"key": "sec:3"})], copied, ASK_REWORD=copied)
    body = ask_(agent, paper)
    assert body["wording_withheld"] and sentence("sec:3", 13) not in body["answer"]


def test_a_question_about_the_whole_paper_has_every_section_read(setup, monkeypatch):
    agent, paper = setup
    monkeypatch.setattr(ask_reading, "PART_CHARS", 300)

    def notes(text: str) -> str:
        return f"- a point [{re.findall(r's:[0-9]+', text)[0]}]"

    model = Model(monkeypatch, "unused", scope="paper", ASK_NOTES=notes,
                  ASK_MERGE="In short, fine [s:0, s:12].")
    body = ask_(agent, paper, "Summarise the paper.")
    assert body["answer"] == "In short, fine [s:0, s:12]." and "partial" not in body
    assert body["sections_unread"] == [] and len(body["sections_read"]) == len(SECTIONS)
    read = "\n".join(model.of("ASK_NOTES"))
    assert len(model.of("ASK_NOTES")) > 1 and all(read.count(f"[s:{n}]") == 1 for n in range(16))
    [merge] = model.of("ASK_MERGE")
    assert sentence("sec:1", 0) in merge, "the passages the notes cite come along"
    assert sentence("sec:1", 1) not in merge and not model.seen


def test_a_part_that_could_not_be_read_is_named(setup, monkeypatch):
    agent, paper = setup
    monkeypatch.setattr(ask_reading, "PART_CHARS", 300)

    def notes(text: str) -> str:
        if "[s:12]" in text:
            raise RuntimeError("503")
        return "nothing"

    Model(monkeypatch, "unused", scope="paper", ASK_NOTES=notes, ASK_MERGE="Mostly fine [s:0].")
    body = ask_(agent, paper, "Summarise the paper.")
    assert body["partial"] is True and "sec:3 Results" in body["sections_unread"]
    assert "sec:1 Introduction" in body["sections_read"]


def test_a_short_paper_is_read_at_once(setup, monkeypatch):
    agent, paper = setup
    model = Model(monkeypatch, "unused", scope="paper", ASK_PAPER="All of it [s:3].")
    with override(ask_whole_chars=40_000):
        body = ask_(agent, paper)
    assert body["answer"] == "All of it [s:3]." and body["sections_unread"] == []
    assert not model.seen and not model.of("ASK_NOTES")


def test_a_section_comes_with_its_subsections_and_goes_on_where_it_was_cut(monkeypatch):
    doc = document()
    assert "Subjects" in doc.read("sec:2") and "[s:12]" not in doc.read("sec:2")
    monkeypatch.setattr(ask_document, "READ_CHARS", 200)
    doc = document()
    first = doc.read("sec:3")
    start = re.search(r'start="(s:\d+)"', first).group(1)
    assert f"[{start}]" not in first and doc.coverage()[0] == []
    while start:
        more = doc.read("sec:3", start)
        assert f"[{start}]" in more
        start = (re.search(r'start="(s:\d+)"', more) or [None, None])[1]
    assert doc.coverage()[0] == ["sec:3 Results"]
    with pytest.raises(LookupError):
        doc.read("sec:3", "s:0")


def test_a_paper_without_sections_is_read_by_page():
    rows = [row("sentence", f"s:{n}", f"Text {n}.", None, page=n // 2 + 1) for n in range(4)]
    doc = ask_document.Document("f", "Title", rows)
    assert "page:2" in doc.outline() and "[s:2]" in doc.read("page:2") and "[s:0]" not in doc.read("page:2")
    assert doc.coverage() == (["page:2"], ["page:1"])


def test_the_parts_hold_every_item_once_and_no_bibliography():
    for size in (50, 300, 700, 100_000):
        parts = document().parts(size)
        keys = [r["key"] for p in parts for r in p]
        assert keys == [r["key"] for r in paper_rows() if r["kind"] != "reference"], size
        assert all(parts)
