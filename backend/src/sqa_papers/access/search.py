"""Hybrid search returning *sentences* (the smallest citable unit).

Arms, fused with reciprocal rank fusion (k=60) keyed by sentence key:

1. keyword over sentence/caption items (tsvector, OR of the query's lexemes so one missing or
   differently hyphenated word does not drop a hit; ``ts_rank`` still prefers more matches);
2. keyword over chunks (section-aware passages), expanded to their best sentences;
3. dense over chunk embeddings when ``EMBED_MODEL`` is set (pgvector cosine; the query vector comes
   from ``llm.embed_query``'s cache when the query was embedded before or prefetched).

When ``RERANK_MODEL`` is set the fused top candidates are reordered by the reranker.
Every arm failing soft keeps search working with whatever is configured.
"""

from __future__ import annotations

import logging

from .. import llm
from ..llm_mock import overlap

log = logging.getLogger(__name__)

RRF_K = 60
_SENT_COLS = "key, kind, text, locator, section_key, ordinal"
# Any-term tsquery: plainto_tsquery's AND/phrase operators turned into OR.
_ANY_TERM_Q = (
    "to_tsquery('simple', replace(replace(plainto_tsquery('english', %s)::text, '<->', '|'), '&', '|'))"
)


def rrf(rankings: list[list[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Reciprocal rank fusion of ranked key lists → [(key, score)] best first."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking):
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


def _keyword_sentences(conn, file_id: str, query: str, limit: int) -> list[dict]:
    return conn.execute(
        f"SELECT {_SENT_COLS}, ts_rank(to_tsvector('english', coalesce(text, '')), q) AS rank "
        f"FROM items, {_ANY_TERM_Q} q WHERE file_id = %s "
        "AND kind IN ('sentence', 'caption') AND to_tsvector('english', coalesce(text, '')) @@ q "
        "ORDER BY rank DESC LIMIT %s",
        (query, file_id, limit),
    ).fetchall()


def _chunk_sentences(conn, file_id: str, chunk_rows: list[dict], query: str) -> list[dict]:
    """Best two sentences (word overlap with the query) of each chunk, in chunk rank order."""
    out: list[dict] = []
    for chunk in chunk_rows:
        sents = conn.execute(
            f"SELECT {_SENT_COLS} FROM items WHERE file_id = %s AND id = ANY(%s) "
            "AND kind IN ('sentence', 'caption') ORDER BY ordinal",
            (file_id, chunk["item_ids"] or []),
        ).fetchall()
        sents.sort(key=lambda s: -overlap(query, s["text"] or ""))
        out.extend(sents[:2])
    return out


def _keyword_chunks(conn, file_id: str, query: str, limit: int) -> list[dict]:
    rows = conn.execute(
        f"SELECT id, item_ids FROM chunks, {_ANY_TERM_Q} q "
        "WHERE file_id = %s AND tsv @@ q ORDER BY ts_rank(tsv, q) DESC LIMIT %s",
        (query, file_id, limit),
    ).fetchall()
    return _chunk_sentences(conn, file_id, rows, query)


QUICK_EMBED_SECONDS = 15   # an agent's search_paper: a busy model server costs at most this, then the
QUICK_RERANK_SECONDS = 20  # keyword arms answer alone (no dense arm / no reranking)


def _dense_chunks(conn, file_id: str, query: str, limit: int, timeout: float = 60) -> list[dict]:
    vector = llm.embed_query(query, timeout=timeout)
    if not vector:
        return []
    try:
        with conn.transaction():
            rows = conn.execute(
                "SELECT id, item_ids FROM chunks WHERE file_id = %s AND embedding IS NOT NULL "
                "ORDER BY embedding <=> %s::vector LIMIT %s",
                (file_id, str(vector), limit),
            ).fetchall()
    except Exception:  # noqa: BLE001 - dimension mismatch etc.: fall back to keyword arms
        log.warning("dense arm failed", exc_info=True)
        return []
    return _chunk_sentences(conn, file_id, rows, query)


def search_file(conn, file_id: str, query: str, k: int = 8, *, quick: bool = False) -> list[dict]:
    """Top ``k`` sentences of one file for ``query`` with fused (and maybe reranked) scores. ``quick``
    (an agent waiting on the call): the model calls give up after ``QUICK_*_SECONDS`` instead of 60 s
    each, and the search answers with what it has."""
    pool = max(k * 4, 30)
    arms = [
        _keyword_sentences(conn, file_id, query, pool),
        _keyword_chunks(conn, file_id, query, pool // 3),
        _dense_chunks(conn, file_id, query, pool // 3, QUICK_EMBED_SECONDS if quick else 60),
    ]
    rows: dict[str, dict] = {}
    for arm in arms:
        for row in arm:
            rows.setdefault(row["key"], row)
    fused = rrf([[r["key"] for r in arm] for arm in arms if arm])[:pool]
    hits = [{**rows[key], "score": round(score, 5)} for key, score in fused]
    scores = llm.rerank(query, [h["text"] or "" for h in hits[:30]],
                        timeout=QUICK_RERANK_SECONDS if quick else 60)
    if scores:
        head = sorted(zip(scores, hits[:30], strict=False), key=lambda p: -p[0])
        hits = [{**h, "score": round(s, 4)} for s, h in head] + hits[30:]
    return hits[:k]


def search_papers(conn, paper_ids: list[str], query: str, k: int = 10) -> list[dict]:
    """Cross-paper keyword search over chunks → best sentence per hit chunk, tagged with paper."""
    if not paper_ids:
        return []
    rows = conn.execute(
        "SELECT c.id, c.item_ids, c.file_id, c.paper_id FROM chunks c "
        "JOIN papers p ON p.id = c.paper_id AND p.current_file_id = c.file_id, "
        f"{_ANY_TERM_Q} q WHERE c.paper_id = ANY(%s) AND c.tsv @@ q "
        "ORDER BY ts_rank(c.tsv, q) DESC LIMIT %s",
        (query, paper_ids, k * 2),
    ).fetchall()
    out: list[dict] = []
    for chunk in rows:
        best = _chunk_sentences(conn, str(chunk["file_id"]), [chunk], query)[:1]
        out.extend({**s, "paper_id": chunk["paper_id"]} for s in best)
    seen: set[tuple] = set()
    unique = []
    for hit in out:
        ident = (str(hit["paper_id"]), hit["key"])
        if ident not in seen:
            seen.add(ident)
            unique.append(hit)
    return unique[:k]
