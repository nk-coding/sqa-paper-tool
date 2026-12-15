"""Persistence of chats, turns, LLM history, the citation registry and reports (004_chats.sql).

Chats and reports belong to a project (``project_id`` NOT NULL since 009, REORG §1)."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import messages_from_dict, messages_to_dict
from psycopg.types.json import Jsonb

from .. import db

CHAT_COLS = (
    "id, owner_id, title, paper_ids, lang, model, pending, shared, created_at, updated_at, project_id"
)
REPORT_COLS = (
    "id, owner_id, chat_id, project_id, title, markdown, sources, shared_with, shared_all, "
    "created_at, updated_at"
)
# Report columns prefixed with ``r.`` plus the owner's display name (``LEFT JOIN users u``).
_REPORT_SELECT = (
    ", ".join("r." + c.strip() for c in REPORT_COLS.split(",")) + ", u.display_name AS owner_name"
)


def _row(r: Any) -> dict | None:
    return dict(r) if r else None


# --------------------------------------------------------------------------- chats


def create_chat(owner_id: str, project_id: str, title: str, lang: str,
                paper_ids: list[str] | None = None) -> dict:
    """A chat of the project; ``paper_ids`` (optional) narrows its scope to some project papers."""
    with db.connection() as conn:
        return dict(
            conn.execute(
                f"INSERT INTO chats (owner_id, project_id, title, paper_ids, lang) "
                f"VALUES (%s, %s, %s, %s::uuid[], %s) RETURNING {CHAT_COLS}",
                (owner_id, project_id, title, list(paper_ids or []), lang),
            ).fetchone()
        )


def get_chat(chat_id: str) -> dict | None:
    with db.connection() as conn:
        return _row(conn.execute(f"SELECT {CHAT_COLS} FROM chats WHERE id = %s", (chat_id,)).fetchone())


def list_chats(user_id: str, project_id: str) -> list[dict]:
    """The user's chats of the project plus chats other members shared (``own`` tells them apart)."""
    cols = ", ".join("c." + c.strip() for c in CHAT_COLS.split(","))
    with db.connection() as conn:
        rows = conn.execute(
            f"SELECT {cols}, u.display_name AS owner_name, (c.owner_id = %s) AS own FROM chats c "
            "LEFT JOIN users u ON u.id = c.owner_id "
            "WHERE c.project_id = %s AND (c.owner_id = %s OR c.shared) "
            "ORDER BY c.updated_at DESC LIMIT 500",
            (user_id, project_id, user_id),
        ).fetchall()
    return [dict(r) for r in rows]


def update_chat(chat_id: str, **fields: Any) -> None:
    allowed = {k: v for k, v in fields.items() if k in ("title", "shared", "pending", "model", "lang")}
    if not allowed:
        return
    sets = ", ".join(f"{k} = %s" for k in allowed)
    vals = [Jsonb(v) if k == "pending" and v is not None else v for k, v in allowed.items()]
    with db.connection() as conn:
        conn.execute(f"UPDATE chats SET {sets}, updated_at = now() WHERE id = %s", (*vals, chat_id))


def delete_chat(chat_id: str) -> None:
    with db.connection() as conn:
        conn.execute("DELETE FROM chats WHERE id = %s", (chat_id,))


# --------------------------------------------------------------------------- turns + history


def start_turn(chat_id: str, user_text: str) -> str:
    with db.connection() as conn:
        seq = conn.execute(
            "SELECT coalesce(max(seq), 0) + 1 AS n FROM chat_turns WHERE chat_id = %s", (chat_id,)
        )
        n = seq.fetchone()["n"]
        row = conn.execute(
            "INSERT INTO chat_turns (chat_id, seq, user_text) VALUES (%s, %s, %s) RETURNING id",
            (chat_id, n, user_text),
        ).fetchone()
        conn.execute("UPDATE chats SET updated_at = now() WHERE id = %s", (chat_id,))
    return str(row["id"])


def finish_turn(
    turn_id: str,
    *,
    answer: str,
    reasoning: str,
    steps: list,
    verification: list | None,
    status: str,
    error: str | None = None,
) -> None:
    with db.connection() as conn:
        conn.execute(
            "UPDATE chat_turns SET answer = %s, reasoning = %s, steps = %s, verification = %s, status = %s, "
            "error = %s, finished_at = now() WHERE id = %s",
            (
                answer,
                reasoning,
                Jsonb(steps),
                Jsonb({"claims": verification}) if verification is not None else None,
                status,
                error,
                turn_id,
            ),
        )


def list_turns(chat_id: str) -> list[dict]:
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT id, seq, user_text, answer, reasoning, steps, verification, status, error, created_at, "
            "finished_at FROM chat_turns WHERE chat_id = %s ORDER BY seq",
            (chat_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def load_messages(chat_id: str) -> list:
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT message FROM chat_messages WHERE chat_id = %s ORDER BY seq", (chat_id,)
        ).fetchall()
    return messages_from_dict([r["message"] for r in rows])


def append_messages(chat_id: str, turn_id: str, messages: list) -> None:
    if not messages:
        return
    with db.connection() as conn:
        n = conn.execute(
            "SELECT coalesce(max(seq), 0) AS n FROM chat_messages WHERE chat_id = %s", (chat_id,)
        )
        start = n.fetchone()["n"]
        for i, m in enumerate(messages_to_dict(messages), 1):
            conn.execute(
                "INSERT INTO chat_messages (chat_id, turn_id, seq, message) VALUES (%s, %s, %s, %s)",
                (chat_id, turn_id, start + i, Jsonb(json.loads(json.dumps(m, default=str)))),
            )


# --------------------------------------------------------------------------- citation registry


def load_sources(chat_id: str) -> list[dict]:
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT no, data FROM chat_sources WHERE chat_id = %s ORDER BY no", (chat_id,)
        ).fetchall()
    return [{**r["data"], "no": r["no"]} for r in rows]


def save_sources(chat_id: str, items: list[dict]) -> None:
    with db.connection() as conn:
        conn.execute("DELETE FROM chat_sources WHERE chat_id = %s", (chat_id,))
        for s in items:
            conn.execute(
                "INSERT INTO chat_sources (chat_id, no, address, paper_id, item_key, data) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    chat_id,
                    s["no"],
                    s["address"],
                    s.get("paper_id"),
                    s.get("key"),
                    Jsonb(json.loads(json.dumps(s, default=str))),
                ),
            )


# --------------------------------------------------------------------------- reports


def save_report_from_chat(*, owner_id, chat_id, project_id, report_id, title, markdown, sources) -> str:
    if report_id:
        rep = get_report(report_id)
        if rep and str(rep["owner_id"]) == str(owner_id) and str(rep["project_id"]) == str(project_id):
            update_report(report_id, title=title, markdown=markdown, sources=sources)
            return report_id
    return str(
        create_report(owner_id, title, markdown, sources, chat_id=chat_id, project_id=project_id)["id"]
    )


def create_report(owner_id: str, title: str, markdown: str, sources: list, *, project_id: str,
                  chat_id=None) -> dict:
    with db.connection() as conn:
        return dict(
            conn.execute(
                f"INSERT INTO reports (owner_id, chat_id, project_id, title, markdown, sources) "
                f"VALUES (%s, %s, %s, %s, %s, %s) RETURNING {REPORT_COLS}",
                (owner_id, chat_id, project_id, title, markdown, Jsonb(sources)),
            ).fetchone()
        )


def get_report(report_id: str) -> dict | None:
    with db.connection() as conn:
        return _row(conn.execute(
            f"SELECT {_REPORT_SELECT} FROM reports r LEFT JOIN users u ON u.id = r.owner_id WHERE r.id = %s",
            (report_id,),
        ).fetchone())


def list_reports(user_id: str, project_id: str) -> list[dict]:
    """Reports of the project the user may read: own, shared with them, or shared with all members."""
    with db.connection() as conn:
        rows = conn.execute(
            f"SELECT {_REPORT_SELECT} FROM reports r LEFT JOIN users u ON u.id = r.owner_id "
            "WHERE r.project_id = %s AND (r.owner_id = %s OR r.shared_all OR %s = ANY(r.shared_with)) "
            "ORDER BY r.updated_at DESC LIMIT 500",
            (project_id, user_id, user_id),
        ).fetchall()
        return [dict(r) for r in rows]


def update_report(report_id: str, **fields: Any) -> None:
    allowed = {
        k: v for k, v in fields.items() if k in ("title", "markdown", "sources", "shared_with", "shared_all")
    }
    if not allowed:
        return
    sets = ", ".join(f"{k} = %s" + ("::uuid[]" if k == "shared_with" else "") for k in allowed)
    vals = [Jsonb(v) if k == "sources" else v for k, v in allowed.items()]
    with db.connection() as conn:
        conn.execute(f"UPDATE reports SET {sets}, updated_at = now() WHERE id = %s", (*vals, report_id))


def delete_report(report_id: str) -> None:
    with db.connection() as conn:
        conn.execute("DELETE FROM reports WHERE id = %s", (report_id,))


def papers_by_id(paper_ids: list[str], project_id: str) -> dict[str, dict]:
    """Paper metadata for exports, with the project's managed citation key where there is one. Only
    papers the project holds: a report's sources are client-written, so a foreign paper id must not
    return another project's (possibly confidential) title, authors or DOI."""
    if not paper_ids:
        return {}
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT p.id, p.ref, p.title, p.authors, p.year, p.venue, p.doi, p.arxiv_id, k.key AS bibtex_key "
            "FROM papers p JOIN project_papers pp ON pp.paper_id = p.id AND pp.project_id = %s "
            "LEFT JOIN project_bib_keys k ON k.paper_id = p.id AND k.project_id = pp.project_id "
            "AND k.source = 'managed' WHERE p.id = ANY(%s::uuid[])",
            (project_id, list(paper_ids)),
        ).fetchall()
    return {str(r["id"]): dict(r) for r in rows}
