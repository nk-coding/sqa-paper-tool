"""Helpers for the re-analysis guards: the ``groups_support`` project (claims ``a`` on ``s:2`` and ``b`` on
``s:3`` of an analysed paper with sentences on page 1; :func:`vary` makes them as unlike one another as a
paper's) and a re-analysis whose pipeline answers a hand-made list of items instead of reading a PDF."""

from __future__ import annotations

import random

from sqa_papers import db
from sqa_papers.ingest import handlers, pipeline
from sqa_papers.ingest.model import Analysis, Header, Item


def items_of(file_id) -> list[dict]:
    with db.connection() as conn:
        return conn.execute("SELECT key, kind, text, locator FROM items WHERE file_id = %s ORDER BY id",
                            (str(file_id),)).fetchall()


WORDS = ("model", "attention", "layer", "data", "corpus", "error", "metric", "baseline", "training", "token",
         "graph", "query", "result", "study", "survey", "method", "proof", "bound", "sample", "label",
         "noise", "signal", "image", "text", "parser", "schema", "network", "agent", "policy", "reward")


def vary(file_id) -> list[str]:
    """Give the file's sentences (and the evidence quoting them) texts as different from one another as a
    paper's: ``ready_paper`` numbers otherwise identical sentences."""
    with db.connection() as conn:
        rows = conn.execute("SELECT key FROM items WHERE file_id = %s AND kind = 'sentence' ORDER BY id",
                            (str(file_id),)).fetchall()
        texts = []
        for n, r in enumerate(rows):
            rnd = random.Random(n)
            text = f"Sentence {n} says " + " ".join(rnd.choice(WORDS) for _ in range(24)) + "."
            for table, column in (("items", "key"), ("claim_evidence", "item_key")):
                field = "text" if table == "items" else "quote"
                conn.execute(f"UPDATE {table} SET {field} = %s WHERE file_id = %s AND {column} = %s",
                             (text, str(file_id), r["key"]))
            texts.append(text)
    return texts


def sentences(file_id) -> list[str]:
    """The texts of the file's sentences in reading order."""
    return [r["text"] for r in items_of(file_id) if r["kind"] == "sentence"]


def analysis(texts: list[str], *, references: int = 0, page: int = 1) -> Analysis:
    """A section, the sentences ``texts`` numbered ``s:0…`` in this order, then ``references`` GROBID
    reference entries (what a run with GROBID reachable adds)."""
    items = [Item(key="sec:1", kind="section", text="Introduction", label="1 Introduction", page=page,
                  section_key="sec:1")]
    items += [Item(key=f"s:{n}", kind="sentence", text=t, page=page, rects=[[10, 10 + n, 100, 20 + n]],
                   section_key="sec:1", ordinal=n + 1, parent_key="sec:1") for n, t in enumerate(texts)]
    items += [Item(key=f"ref:{n + 1}", kind="reference", text=f"Reference entry {n + 1}.", page=page + 1,
                   ordinal=n + 1) for n in range(references)]
    return Analysis(items=items, links=[], header=Header(), page_count=page + 1)


def reanalyse(monkeypatch, file_id, result: Analysis) -> dict:
    """Run the ``ingest_file`` job of a re-analysis of ``file_id`` with ``result`` as the pipeline's."""
    monkeypatch.setattr(pipeline, "analyse", lambda _path, **_: result)
    return handlers.ingest_file({"file_id": str(file_id), "reanalysis": True})


def evidence_rows(file_id) -> list[dict]:
    with db.connection() as conn:
        return conn.execute("SELECT * FROM claim_evidence WHERE file_id = %s ORDER BY claim_id, item_key",
                            (str(file_id),)).fetchall()


def resolves_to(file_id, key: str) -> str | None:
    """The text the key names in the file's current analysis (None: no such item)."""
    with db.connection() as conn:
        row = conn.execute("SELECT text FROM items WHERE file_id = %s AND key = %s",
                           (str(file_id), key)).fetchone()
    return row["text"] if row else None
