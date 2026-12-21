"""Structure and item reads over the ``items`` table (stream B writes it, see 003_items.sql).

All functions take an open connection and the paper's *current* file id; callers check
visibility (``resolve.get_paper``) and readiness (``resolve.require_ready``) first.
"""

from __future__ import annotations

import difflib
import re
from pathlib import Path

from .. import blobs
from ..config import settings
from .common import not_found

LISTABLE = {"figure": "fig", "table": "tab", "equation": "eq", "reference": "ref"}
_ITEM_COLS = "id, kind, key, label, text, locator, data, section_key, ordinal, parent_id"
_SPACE = re.compile(r"\s+")
_PUNCT = re.compile(r"[\u2010-\u2015\-‐‑]\s*|[\"'“”„‚‘’`]")


def outline(conn, file_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT key, label, locator->'page' AS page, parent_id, id FROM items "
        "WHERE file_id = %s AND kind = 'section' ORDER BY ordinal",
        (file_id,),
    ).fetchall()
    keys = {r["id"]: r["key"] for r in rows}
    return [
        {"key": r["key"], "label": r["label"], "page": r["page"], "parent": keys.get(r["parent_id"]),
         "level": section_level(r["key"])}
        for r in rows
    ]


def section_level(key: str) -> int:
    """``sec:2`` → 1, ``sec:2.1`` → 2; unnumbered sections are level 1."""
    number = key.split(":", 1)[-1]
    return number.count(".") + 1 if number.replace(".", "").isdigit() else 1


def counts(conn, file_id: str) -> dict:
    rows = conn.execute(
        "SELECT kind, count(*) AS n FROM items WHERE file_id = %s GROUP BY kind", (file_id,)
    ).fetchall()
    return {r["kind"]: r["n"] for r in rows}


def _captions(conn, file_id: str, item_ids: list[int]) -> dict[int, str]:
    """Caption text per figure/table id, via ``caption_of`` links (fallback: ``cap:<key>`` items)."""
    if not item_ids:
        return {}
    rows = conn.execute(
        "SELECT l.dst_id, c.text FROM item_links l JOIN items c ON c.id = l.src_id "
        "WHERE l.kind = 'caption_of' AND l.dst_id = ANY(%s)",
        (item_ids,),
    ).fetchall()
    return {r["dst_id"]: r["text"] or "" for r in rows}


def list_items(conn, file_id: str, kind: str) -> list[dict]:
    """Figures/tables/equations/references with labels, captions and pages (no bodies)."""
    if kind not in LISTABLE:
        raise not_found(f"Item kind {kind!r}")
    rows = conn.execute(
        f"SELECT {_ITEM_COLS} FROM items WHERE file_id = %s AND kind = %s ORDER BY ordinal",
        (file_id, kind),
    ).fetchall()
    caps = _captions(conn, file_id, [r["id"] for r in rows]) if kind in ("figure", "table") else {}
    out = []
    for r in rows:
        entry = {"key": r["key"], "label": r["label"], "page": (r["locator"] or {}).get("page"),
                 "locator": r["locator"]}
        if kind in ("figure", "table"):
            entry["caption"] = caps.get(r["id"]) or (r["data"] or {}).get("caption") or ""
        elif kind == "equation":
            entry["latex"] = (r["data"] or {}).get("latex") or r["text"]
        else:
            entry["reference"] = r["data"] or {"raw": r["text"]}
        out.append(entry)
    return out


def citations_of(conn, sentence_ids: list[int]) -> dict[int, list[dict]]:
    """The citation markers of sentences (ADR 12 §1), by sentence id: ``{start, end, marker, ref_key}``
    in reading order; a marker naming several references gives one entry per reference."""
    if not sentence_ids:
        return {}
    rows = conn.execute(
        "SELECT c.sentence_id, c.start_offset, c.end_offset, c.marker, r.key AS ref_key "
        "FROM item_citations c JOIN items r ON r.id = c.ref_id WHERE c.sentence_id = ANY(%s) "
        "ORDER BY c.sentence_id, c.start_offset, r.ordinal", (sentence_ids,)).fetchall()
    out: dict[int, list[dict]] = {}
    for r in rows:
        out.setdefault(r["sentence_id"], []).append({"start": r["start_offset"], "end": r["end_offset"],
                                                     "marker": r["marker"], "ref_key": r["ref_key"]})
    return out


_READING_KINDS = ["section", "paragraph", "sentence", "figure", "table", "equation"]


def reading_text(conn, file_id: str) -> list[dict]:
    """The paper as text to read on a phone (ADR 7 §3, the Literature reader's Text view): headings,
    paragraphs with their sentences (keys kept, so cited evidence can be marked), figures and tables
    with their captions and display equations, in the analysis's order. References are left out (the
    outline lists them); the page of each block lets the reader place floats."""
    rows = conn.execute(
        "SELECT id, kind, key, label, text, locator->'page' AS page, data FROM items "
        "WHERE file_id = %s AND kind = ANY(%s) AND key <> 'sec:references' ORDER BY ordinal",
        (file_id, _READING_KINDS),
    ).fetchall()
    caps = _captions(conn, file_id, [r["id"] for r in rows if r["kind"] in ("figure", "table")])
    cites = citations_of(conn, [r["id"] for r in rows if r["kind"] == "sentence"])
    blocks: list[dict] = []
    for r in rows:
        if r["kind"] == "sentence":
            if not blocks or blocks[-1]["kind"] != "paragraph":
                blocks.append({"kind": "paragraph", "key": None, "page": r["page"], "sentences": []})
            blocks[-1]["sentences"].append({"key": r["key"], "text": r["text"] or "",
                                            "citations": cites.get(r["id"], [])})
            continue
        block = {"kind": r["kind"], "key": r["key"], "label": r["label"], "page": r["page"]}
        if r["kind"] == "section":
            block |= {"text": r["text"] or r["label"] or "", "level": section_level(r["key"])}
        elif r["kind"] == "paragraph":
            block["sentences"] = []
        elif r["kind"] == "equation":
            block["text"] = (r["data"] or {}).get("latex") or r["text"] or ""
        else:
            block["caption"] = caps.get(r["id"]) or (r["data"] or {}).get("caption") or ""
        blocks.append(block)
    return blocks


def get_item(conn, file_id: str, key: str) -> dict:
    row = conn.execute(
        f"SELECT {_ITEM_COLS} FROM items WHERE file_id = %s AND key = %s", (file_id, key)
    ).fetchone()
    if not row:
        raise not_found(f"Item {key!r}")
    if row["kind"] in ("figure", "table"):
        row["caption"] = _captions(conn, file_id, [row["id"]]).get(row["id"]) or ""
    if row["kind"] == "sentence":
        row["citations"] = citations_of(conn, [row["id"]]).get(row["id"], [])
    return row


def sentences_of_section(conn, file_id: str, section_key: str) -> list[dict]:
    return conn.execute(
        "SELECT key, text, locator, section_key FROM items WHERE file_id = %s AND kind = 'sentence' "
        "AND (section_key = %s OR section_key LIKE %s) ORDER BY ordinal",
        (file_id, section_key, section_key + ".%"),
    ).fetchall()


def sentence_window(conn, file_id: str, key: str, around: int) -> list[dict]:
    """The sentence ``key`` with ``around`` neighbours on each side (reading order)."""
    row = conn.execute(
        "SELECT ordinal FROM items WHERE file_id = %s AND key = %s AND kind = 'sentence'",
        (file_id, key),
    ).fetchone()
    if not row:
        raise not_found(f"Sentence {key!r}")
    return conn.execute(
        "SELECT key, text, locator, section_key FROM items WHERE file_id = %s AND kind = 'sentence' "
        "AND ordinal BETWEEN %s AND %s ORDER BY ordinal",
        (file_id, row["ordinal"] - around, row["ordinal"] + around),
    ).fetchall()


def normalise(text: str) -> str:
    """Loose form for matching quotes: hyphens/quotes dropped, whitespace folded, lower-case."""
    text = (text or "").replace("\u00ad", "").replace("ﬁ", "fi").replace("ﬂ", "fl")
    return _SPACE.sub(" ", _PUNCT.sub("", text)).strip().lower()


def best_match(statement: str, candidates: list[dict]) -> tuple[float, list[dict]]:
    """Best run of 1–3 consecutive candidate sentences for ``statement`` (ratio 0..1)."""
    target = normalise(statement)
    best: tuple[float, list[dict]] = (0.0, [])
    for i in range(len(candidates)):
        for width in (1, 2, 3):
            run = candidates[i : i + width]
            if len(run) < width:
                break
            text = normalise(" ".join(c["text"] or "" for c in run))
            ratio = difflib.SequenceMatcher(None, target, text, autojunk=False).ratio()
            if target and target in text:
                ratio = max(ratio, 0.95)
            if ratio > best[0]:
                best = (ratio, run)
    return best


def find_statement(conn, file_id: str, statement: str, threshold: float = 0.6) -> dict | None:
    """Locate a (possibly loosely quoted) statement among the paper's sentences."""
    rows = conn.execute(
        "SELECT key, text, locator, section_key, ordinal FROM items WHERE file_id = %s "
        "AND kind = 'sentence' AND to_tsvector('english', coalesce(text, '')) @@ "
        "plainto_tsquery('english', %s) ORDER BY ordinal",
        (file_id, statement),
    ).fetchall()
    if not rows:
        return None
    ordinals = sorted({r["ordinal"] for r in rows})
    context = conn.execute(
        "SELECT key, text, locator, section_key, ordinal FROM items WHERE file_id = %s "
        "AND kind = 'sentence' AND ordinal = ANY(%s) ORDER BY ordinal",
        (file_id, sorted({o + d for o in ordinals for d in (-1, 0, 1, 2)})),
    ).fetchall()
    score, run = best_match(statement, context)
    if score < threshold:
        return None
    return {"score": round(score, 3), "sentences": run}


def union_rect(locator: dict | None) -> list[float] | None:
    rects = (locator or {}).get("rects") or []
    if not rects:
        return None
    return [min(r[0] for r in rects), min(r[1] for r in rects),
            max(r[2] for r in rects), max(r[3] for r in rects)]


def pdf_path(conn, file_id: str) -> Path:
    row = conn.execute("SELECT sha256 FROM paper_files WHERE id = %s", (file_id,)).fetchone()
    if not row:
        raise not_found("File")
    return blobs.path_for(row["sha256"])


def crop_png(conn, file_id: str, item: dict, max_px: int | None = None) -> bytes:
    """PNG crop of an item's bbox, rendered on demand and cached under ``DATA_DIR/crops``.

    ``max_px`` limits the longer edge (MCP images are downscaled to keep context small)."""
    locator = item.get("locator") or {}
    rect = union_rect(locator)
    if rect is None or not locator.get("page"):
        raise not_found(f"Image of {item.get('key')!r}")
    width, height = rect[2] - rect[0], rect[3] - rect[1]
    dpi = 150
    if max_px:
        dpi = max(36, min(150, int(max_px * 72 / max(width, height, 1.0))))
    cache = settings.crops_dir / str(file_id) / f"{item['key'].replace(':', '_')}-{dpi}.png"
    if cache.is_file():
        return cache.read_bytes()
    from ..ingest.textlayer import render_crop

    png = render_crop(pdf_path(conn, file_id), int(locator["page"]), rect, dpi=dpi)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(png)
    return png


def table_markdown(data: dict | None) -> str:
    """Table cells (``{"rows": [[…]]}``) as a Markdown table."""
    rows = (data or {}).get("rows") or []
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    norm = [[str(c if c is not None else "").replace("|", "\\|").replace("\n", " ") for c in r]
            + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(norm[0]) + " |", "|" + " --- |" * width]
    lines += ["| " + " | ".join(r) + " |" for r in norm[1:]]
    return "\n".join(lines)
