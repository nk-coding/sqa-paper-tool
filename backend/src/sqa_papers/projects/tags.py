"""Personal project tags: each user organises their own project list (docs/develop/data-model.md,
"Personal project tags").

A tag belongs to one user (``project_tags.user_id``) and is never shown to anyone else; every function
here takes the acting user and touches only that user's tags. A user tags only projects they are a
member of (``set_project_tags`` checks it); when a membership ends, a trigger of migration 031 deletes
that user's links on the project, and every read joins the membership as well.
"""

from __future__ import annotations

import psycopg

from .errors import Conflict, Invalid, NotFound

COLOURS = ("grey", "blue", "green", "amber", "red", "violet")
MAX_NAME = 40
MAX_TAGS = 100

_COLS = "t.id, t.name, t.colour"


def tag_to_api(row: dict) -> dict:
    return {"id": str(row["id"]), "name": row["name"], "colour": row["colour"]}


def clean_name(name: str | None) -> str:
    name = " ".join((name or "").split())
    if not name or len(name) > MAX_NAME:
        raise Invalid(f"a tag name has 1–{MAX_NAME} characters")
    return name


def clean_colour(colour: str | None) -> str:
    if colour not in COLOURS:
        raise Invalid(f"colour must be one of {', '.join(COLOURS)}")
    return colour


def list_tags(conn, user_id: str) -> list[dict]:
    """The user's tags by name, each with how many of the user's projects carry it."""
    rows = conn.execute(
        f"SELECT {_COLS}, count(m.project_id) AS projects FROM project_tags t"
        " LEFT JOIN project_tag_links l ON l.tag_id = t.id"
        " LEFT JOIN project_members m ON m.project_id = l.project_id AND m.user_id = t.user_id"
        " WHERE t.user_id = %s GROUP BY t.id ORDER BY lower(t.name)",
        (user_id,),
    ).fetchall()
    return [{**tag_to_api(r), "projects": r["projects"]} for r in rows]


def _own_tag(conn, user_id: str, tag_id: str) -> dict:
    row = conn.execute(f"SELECT {_COLS} FROM project_tags t WHERE t.id = %s AND t.user_id = %s",
                       (tag_id, user_id)).fetchone()
    if row is None:  # another user's tag is as absent as a missing one
        raise NotFound("no such tag")
    return row


def _write(conn, sql: str, params: tuple) -> dict:
    try:
        with conn.transaction():
            return conn.execute(sql, params).fetchone()
    except psycopg.errors.UniqueViolation:
        raise Conflict("you already have a tag with this name") from None


def create_tag(conn, user_id: str, name: str, colour: str) -> dict:
    name, colour = clean_name(name), clean_colour(colour)
    count = conn.execute("SELECT count(*) AS n FROM project_tags WHERE user_id = %s", (user_id,)).fetchone()
    if count["n"] >= MAX_TAGS:
        raise Invalid(f"at most {MAX_TAGS} tags")
    row = _write(conn, "INSERT INTO project_tags (user_id, name, colour) VALUES (%s, %s, %s)"
                       " RETURNING id, name, colour", (user_id, name, colour))
    return tag_to_api(row)


def update_tag(conn, user_id: str, tag_id: str, name: str | None = None, colour: str | None = None) -> dict:
    """Rename and/or recolour one of the user's own tags."""
    current = _own_tag(conn, user_id, tag_id)
    name = clean_name(name) if name is not None else current["name"]
    colour = clean_colour(colour) if colour is not None else current["colour"]
    row = _write(conn, "UPDATE project_tags SET name = %s, colour = %s WHERE id = %s AND user_id = %s"
                       " RETURNING id, name, colour", (name, colour, tag_id, user_id))
    return tag_to_api(row)


def delete_tag(conn, user_id: str, tag_id: str) -> None:
    _own_tag(conn, user_id, tag_id)
    conn.execute("DELETE FROM project_tags WHERE id = %s AND user_id = %s", (tag_id, user_id))


def project_tags(conn, user_id: str, project_id: str) -> list[dict]:
    rows = conn.execute(
        f"SELECT {_COLS} FROM project_tag_links l JOIN project_tags t ON t.id = l.tag_id"
        " JOIN project_members m ON m.project_id = l.project_id AND m.user_id = t.user_id"
        " WHERE l.project_id = %s AND t.user_id = %s ORDER BY lower(t.name)",
        (project_id, user_id),
    ).fetchall()
    return [tag_to_api(r) for r in rows]


def set_project_tags(conn, user_id: str, project_id: str, tag_ids: list[str]) -> list[dict]:
    """Replace the user's tags on a project they are a member of; returns them. A project the user is
    not a member of answers like a missing one (no existence oracle)."""
    if not conn.execute("SELECT 1 FROM project_members WHERE project_id = %s AND user_id = %s",
                        (project_id, user_id)).fetchone():
        raise NotFound("no such project")
    wanted = sorted({str(t) for t in tag_ids})
    own = {str(r["id"]) for r in conn.execute(
        "SELECT id FROM project_tags WHERE user_id = %s AND id = ANY(%s::uuid[])", (user_id, wanted))}
    if own != set(wanted):
        raise NotFound("no such tag")
    conn.execute("DELETE FROM project_tag_links l USING project_tags t"
                 " WHERE l.tag_id = t.id AND t.user_id = %s AND l.project_id = %s", (user_id, project_id))
    conn.execute("INSERT INTO project_tag_links (tag_id, project_id)"
                 " SELECT unnest(%s::uuid[]), %s", (wanted, project_id))
    return project_tags(conn, user_id, project_id)


# The requesting member's tags of the project ``p`` in a project list (``registry.list_for_user``,
# membership row ``m``): one JSON array per row, so the list renders in one request.
TAGS_OF_MEMBER_SQL = (
    "coalesce((SELECT json_agg(json_build_object('id', t.id, 'name', t.name, 'colour', t.colour)"
    " ORDER BY lower(t.name)) FROM project_tag_links l JOIN project_tags t ON t.id = l.tag_id"
    " WHERE l.project_id = p.id AND t.user_id = m.user_id), '[]'::json) AS tags"
)
