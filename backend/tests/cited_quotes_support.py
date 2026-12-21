"""Shared set-up of the quote-search guards (ADR 12 §6): a citing paper whose sentence cites a reference
through a marker, a judge that names the first candidate it is shown, and running a search's job."""

from __future__ import annotations

import json
import re
import uuid

from psycopg.types.json import Jsonb

from sqa_papers import db, llm
from sqa_papers.writing import cited_quotes


def cite(paper: dict, reference: dict, *, sentence: str = "s:4", ref_key: str = "ref:1") -> str:
    """Give ``paper`` a reference ``ref_key`` (parsed as ``reference``) that ``sentence`` cites as "[1]";
    the sentence's text without the marker."""
    fid = paper["current_file_id"]
    with db.connection() as conn:
        ref = conn.execute(
            "INSERT INTO items (file_id, paper_id, kind, key, ordinal, text, data, locator, section_key) "
            "VALUES (%s, %s, 'reference', %s, 1000, %s, %s, %s, 'sec:references') RETURNING id",
            (fid, paper["id"], ref_key, reference.get("title") or "", Jsonb(reference),
             Jsonb({"page": 9, "rects": [[50, 60, 500, 70]]}))).fetchone()
        row = conn.execute("SELECT id, text FROM items WHERE file_id = %s AND key = %s",
                           (fid, sentence)).fetchone()
        text = row["text"] + " as shown in [1]."
        conn.execute("UPDATE items SET text = %s WHERE id = %s", (text, row["id"]))
        start = text.index("[1]")
        conn.execute(
            "INSERT INTO item_citations (file_id, sentence_id, ref_id, marker, start_offset, end_offset, "
            "locator) VALUES (%s, %s, %s, '[1]', %s, %s, %s)",
            (fid, row["id"], ref["id"], start, start + 3, Jsonb({"page": 1, "rects": [[10, 10, 20, 20]]})))
    return row["text"]


def analyse(paper_id: str, sentences: int = 12) -> None:
    """The paper gets an analysed PDF (as ingest leaves it) and ingest's hook runs."""
    from sqa_papers.ingest import handlers

    with db.connection() as conn:
        file = conn.execute(
            "INSERT INTO paper_files (paper_id, sha256, size, page_count, version, status) "
            "VALUES (%s, %s, 1, 1, 1, 'ready') RETURNING id", (paper_id, uuid.uuid4().hex * 2)).fetchone()
        for i in range(sentences):
            conn.execute(
                "INSERT INTO items (file_id, paper_id, kind, key, ordinal, text, locator, section_key) "
                "VALUES (%s, %s, 'sentence', %s, %s, %s, %s, 'sec:1')",
                (file["id"], paper_id, f"s:{i}", i + 1, f"Attention sentence {i} of the cited work.",
                 Jsonb({"page": 1, "rects": [[10, 10 + i, 100, 20 + i]]})))
        conn.execute(
            "INSERT INTO chunks (file_id, paper_id, section_key, text, page_from, page_to, item_ids) "
            "SELECT file_id, paper_id, 'sec:1', string_agg(text, ' ' ORDER BY ordinal), 1, 1, "
            "array_agg(id ORDER BY ordinal) FROM items WHERE file_id = %s GROUP BY file_id, paper_id",
            (file["id"],))
        conn.execute("UPDATE papers SET state = 'ready', current_file_id = %s WHERE id = %s",
                     (file["id"], paper_id))
        handlers._analysed(conn, paper_id)


def first_candidate_judge(monkeypatch, seen: list[str] | None = None) -> None:
    """The judge names the first candidate it is shown; ``seen`` collects the statements it judged."""

    def judge(messages, **_kw):
        user = messages[-1]["content"]
        if seen is not None:
            seen.append(user.split("CANDIDATES:", 1)[0])
        keys = re.findall(r"^\[(s:\d+)\]", user, flags=re.M)
        return json.dumps({"label": "supported", "evidence": keys[:1], "rationale": "states it"})

    monkeypatch.setattr(llm, "chat_completion", judge)


def run(search_id: int) -> dict:
    return cited_quotes.run(int(search_id))
