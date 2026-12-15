"""Sentences agents wrote, and the ones among them that state something about the literature without
evidence ("unsupported statements", docs/develop/claim-verification.md).

When an agent token edits a .tex file (``edit_project_file``, ``write_project_file``) or a person
accepts a suggestion of the project chat, every sentence touched by the new text is anchored and
recorded (``written_statements``, state ``pending``). The checker (``link_check.check_project``)
classifies them: ``literature`` (it cites, or the model says it reports what other work did,
found or claimed) or ``other``. A literature statement that no claim with evidence covers is listed
as unsupported until an agent or a person links evidence to it, or a person dismisses it.
"""

from __future__ import annotations

import logging
import re

from diff_match_patch import diff_match_patch

from .. import db, llm, llm_priority
from ..access.common import AccessError, jsonable
from ..config import settings
from . import _ext, anchored, latex, review
from . import project as P
from .project import Who

log = logging.getLogger(__name__)

MAX_PER_WRITE = 200
MAX_PER_CALL = 40
MIN_WORDS = 5
_WE = re.compile(r"^(we|our|in this (paper|work|thesis|section|chapter)|this (paper|work|thesis))\b", re.I)
_LITERATURE = re.compile(
    r"\bet al\b|\b(prior|previous|related|recent|earlier|existing|seminal) (work|studies|approaches|research|"
    r"methods|papers)\b|\b(has|have|had) been (shown|proposed|reported|studied|demonstrated|introduced|"
    r"observed|found)\b|\b(studies|authors|researchers|surveys?) (show|report|found|propose|suggest|argue)",
    re.I)

SYSTEM_PROMPT = """STATEMENT_CLASSIFIER
You get numbered sentences of a scientific manuscript. Decide for each whether it states something
about the literature: what other papers, prior work, or named methods, tools or results of others
did, found or claimed. Such a sentence needs evidence from a paper. Sentences about the authors' own
work, plans, the structure of the manuscript, definitions or common knowledge do not.
Answer with one JSON object and nothing else: {"literature": [<numbers of literature sentences>]}"""


def written_ranges(before: str, after: str) -> list[tuple[int, int]]:
    """Ranges of ``after`` that are new compared with ``before`` (inserted or replaced text). Inserted
    whitespace alone (reflowing a paragraph, one sentence per line) writes nothing."""
    dmp = diff_match_patch()
    dmp.Diff_Timeout = 1.0
    out, pos = [], 0
    for op, chunk in dmp.diff_main(before, after):
        if op == 1 and chunk.strip():
            out.append((pos, pos + len(chunk)))
        if op != -1:
            pos += len(chunk)
    return out


def _sentences(text: str, ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    cites = [c for c in latex.find_cites(text) if c["cmd"] != "nocite"]
    bounds = latex.boundaries(text, cites)
    found: dict[tuple[int, int], None] = {}
    for start, end in ranges:
        at = start
        while at < end and len(found) < MAX_PER_WRITE:  # text ending at a boundary leaves the next one alone
            s, e = latex.sentence_around(text, at, at, bounds)
            if e > s:
                found[(s, e)] = None
            at = max(e, at) + 1
    return list(found)


def _worth_it(sentence: str) -> bool:
    plain = latex.strip_cites(sentence)
    return len(plain.split()) >= MIN_WORDS and not sentence.lstrip().startswith(("\\begin", "\\end", "%"))


def is_prose(text: str, start: int, end: int, parts=None) -> bool:
    """Whether ``text[start:end]`` can be a statement: running prose, or a float's caption that cites
    (a figure's or table's body, math and code never are; a caption without a cite describes the float)."""
    where = latex.float_place(parts or latex.float_parts(text), start, end)
    return where == "text" or (where == "caption" and bool(latex.find_cites(text[start:end])))


def _recorded(conn, project_id: str, file_id: str) -> tuple[set[str], list[tuple[str, int, int]]]:
    """The quotes and places of the statements already recorded in the file."""
    rows = conn.execute("SELECT w.anchor_id FROM written_statements w JOIN anchors a ON a.id = w.anchor_id "
                        "WHERE w.project_id = %s AND a.file_id = %s", (project_id, file_id)).fetchall()
    anchors = anchored.as_json(conn, project_id, [str(r["anchor_id"]) for r in rows]).values()
    live = (a for a in anchors if a.get("state") != "orphaned")
    places = [(file_id, a.get("start") or 0, a.get("end") or 0) for a in live]
    return {a.get("quote") for a in anchors}, places


def record(conn, who: Who, file_id: str, ranges: list[tuple[int, int]]) -> int:
    """Anchor the sentences an agent's new text touched (tokens and the project chat agent only). A
    sentence an existing statement already covers (same text, or half of it overlapped) is not recorded
    again."""
    if who.origin not in ("token", "agent") or not ranges:
        return 0
    row = P.text_file(conn, who.project_id, file_id)
    if not row["path"].lower().endswith((".tex", ".ltx")):
        return 0
    fid, text = str(row["id"]), P.read_text(conn, row["id"])
    parts = latex.float_parts(text)
    quotes, places = _recorded(conn, who.project_id, fid)
    count = 0
    for s, e in _sentences(text, ranges):
        if (not _worth_it(text[s:e]) or not is_prose(text, s, e, parts) or text[s:e] in quotes
                or _covered(places, {"file_id": fid, "start": s, "end": e})):
            continue
        anchor_id = anchored.create(conn, who.project_id, fid, s, e)
        conn.execute("INSERT INTO written_statements (project_id, anchor_id, written_via, token_id, user_id) "
                     "VALUES (%s, %s, %s, %s, %s)", (who.project_id, anchor_id, who.origin, who.token_id,
                                                     who.user_id))
        quotes.add(text[s:e])
        places.append((fid, s, e))
        count += 1
    if count:
        conn.execute("UPDATE projects SET claims_changed_at = now() WHERE id = %s", (who.project_id,))
    return count


def record_diff(conn, who: Who, file_id: str, before: str) -> int:
    """``record`` for whatever an agent's write changed compared with ``before`` (no-op for people)."""
    if who.origin not in ("token", "agent"):
        return 0
    return record(conn, who, file_id, written_ranges(before, P.read_text(conn, file_id)))


def heuristic(sentence: str) -> bool:
    """Fallback when the model gives no usable answer: cites, or typical phrasing about others' work."""
    if latex.find_cites(sentence):
        return True
    plain = latex.strip_cites(sentence)
    return not _WE.match(plain) and bool(_LITERATURE.search(plain))


def _ask_model(texts: list[str], background: bool) -> set[int] | None:
    if background:
        llm_priority.yield_to_turns()
    lines = "\n".join(f"{n}. {t}" for n, t in enumerate(texts, 1))
    try:
        raw = llm.chat_completion([{"role": "system", "content": SYSTEM_PROMPT},
                                   {"role": "user", "content": lines}], model=settings.llm_model,
                                  json_object=True, max_tokens=400)
    except Exception:  # noqa: BLE001 - the heuristic decides then
        log.warning("statement classification failed", exc_info=True)
        return None
    data = llm.parse_json_object(raw)
    if not isinstance(data, dict) or not isinstance(data.get("literature"), list):
        return None
    return {int(n) for n in data["literature"] if str(n).isdigit()}


def classify(texts: list[str], background: bool = False) -> list[tuple[bool, str]]:
    """(is literature, reason) per sentence: a cite decides alone, the model the rest."""
    out: list[tuple[bool, str] | None] = [(True, "cites") if latex.find_cites(t) else None for t in texts]
    open_ = [i for i, v in enumerate(out) if v is None]
    for at in range(0, len(open_), MAX_PER_CALL):
        batch = open_[at:at + MAX_PER_CALL]
        picked = _ask_model([latex.strip_cites(texts[i]) for i in batch], background)
        for n, i in enumerate(batch, 1):
            out[i] = (n in picked, "model") if picked is not None else (heuristic(texts[i]), "heuristic")
    return [v or (False, "") for v in out]


def classify_pending(project_id: str, *, background: bool = True) -> int:
    with db.connection() as conn:
        rows = conn.execute("SELECT id, anchor_id FROM written_statements WHERE project_id = %s AND state = "
                            "'pending' ORDER BY created_at LIMIT 200", (str(project_id),)).fetchall()
        anchors = anchored.as_json(conn, project_id, [str(r["anchor_id"]) for r in rows])
        gone = [r["id"] for r in rows if (anchors.get(str(r["anchor_id"])) or {}).get("state") == "orphaned"]
        if gone:
            conn.execute("DELETE FROM anchors WHERE id IN (SELECT anchor_id FROM written_statements "
                         "WHERE id = ANY(%s))", (gone,))
        live = [r for r in rows if r["id"] not in gone]
    texts = [(anchors.get(str(r["anchor_id"])) or {}).get("quote") or "" for r in live]
    verdicts = classify(texts, background) if texts else []
    with db.connection() as conn:
        for r, (lit, reason) in zip(live, verdicts, strict=True):
            conn.execute("UPDATE written_statements SET state = %s, reason = %s, checked_at = now() "
                         "WHERE id = %s AND state = 'pending'",
                         ("literature" if lit else "other", reason, r["id"]))
    return len(live)


def _covered(claim_ranges: list[tuple[str, int, int]], a: dict) -> bool:
    """A claim with evidence covers most of the statement (same file, ≥ half its length overlaps)."""
    s, e = a.get("start") or 0, a.get("end") or 0
    need = max(1, (e - s) // 2)
    return any(f == str(a.get("file_id")) and min(e, ce) - max(s, cs) >= need for f, cs, ce in claim_ranges)


def _prose_check(conn):
    """``is_prose`` for anchors (each file read once): statements recorded before floats were left out
    are not listed either."""
    texts: dict[str, tuple[str, tuple]] = {}

    def check(a: dict) -> bool:
        fid = str(a.get("file_id"))
        if fid not in texts:
            text = P.read_text(conn, fid)
            texts[fid] = (text, latex.float_parts(text))
        text, parts = texts[fid]
        return is_prose(text, a.get("start") or 0, a.get("end") or 0, parts)
    return check


def unsupported(conn, project_id: str) -> list[dict]:
    """Literature statements written by agents that no claim with evidence covers (not dismissed)."""
    rows = conn.execute("SELECT * FROM written_statements WHERE project_id = %s AND state = 'literature' "
                        "ORDER BY created_at", (str(project_id),)).fetchall()
    if not rows:
        return []
    claims = conn.execute("SELECT c.anchor_id FROM claims c WHERE c.project_id = %s AND c.deleted_at IS NULL "
                          "AND (EXISTS "
                          "(SELECT 1 FROM claim_evidence e WHERE e.claim_id = c.id) OR EXISTS "
                          "(SELECT 1 FROM claim_source_evidence s WHERE s.claim_id = c.id))",
                          (str(project_id),)).fetchall()
    ids = [str(r["anchor_id"]) for r in rows] + [str(c["anchor_id"]) for c in claims]
    anchors = anchored.as_json(conn, project_id, ids)
    placed = (anchors.get(str(c["anchor_id"])) for c in claims)
    ranges = [(str(a.get("file_id")), a.get("start") or 0, a.get("end") or 0)
              for a in placed if a and a.get("state") != "orphaned"]
    prose = _prose_check(conn)
    out = []
    for r in rows:
        a = anchors.get(str(r["anchor_id"])) or {}
        if a.get("state") == "orphaned" or _covered(ranges, a) or not prose(a):
            continue
        out.append(jsonable({"id": r["id"], "anchor": a, "sentence": a.get("quote"),
                             "written_via": r["written_via"], "reason": r["reason"],
                             "created_at": r["created_at"]}))
    return out


def dismiss(conn, who: Who, statement_id: str) -> None:
    """A person decides the statement needs no evidence (only people; agents cannot)."""
    review.require_person(who)
    if not P._is_uuid(str(statement_id)):
        raise AccessError("Statement not found", "not_found", 404)
    cur = conn.execute("UPDATE written_statements SET state = 'dismissed', dismissed_by = %s, "
                       "dismissed_at = now() WHERE id = %s AND project_id = %s",
                       (who.user_id, str(statement_id), who.project_id))
    if not cur.rowcount:
        raise AccessError("Statement not found", "not_found", 404)
    _ext.publish(conn, who.project_id, "claims", {"statement_id": str(statement_id)})
