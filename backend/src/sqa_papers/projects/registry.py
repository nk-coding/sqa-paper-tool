"""Projects and their members (rows only; the file tree lives in ``store``)."""

from __future__ import annotations

import json
import re
import secrets
import unicodedata

from psycopg.types.json import Jsonb

from ..builds.auto import SOURCES_CHANGED_NOW
from . import auto_archive
from .errors import Conflict, Invalid, NotFound
from .paths import is_safe_main, normalise
from .tags import TAGS_OF_MEMBER_SQL

ROLES = ("viewer", "commenter", "editor", "owner")
ENGINES = ("pdflatex", "xelatex", "lualatex")
PATCHABLE = ("title", "description", "main_path", "engine", "settings", "archived", "auto_archive_days")
MAX_TITLE = 200
MAX_DESCRIPTION = 2000
SPELL_LANGS = ("off", "en", "de")
MAX_SETTINGS_BYTES = 4096
MAX_SPELL_WORDS = 5000
CANDIDATE_LIMIT = 10

_PROJECT_COLS = (
    "p.id, p.slug, p.title, p.description, p.manuscript, p.owner_id, p.main_path, p.engine, p.settings,"
    " p.archived, p.git_head, p.review_rule,"
    " p.dirty_at, p.created_at, p.updated_at, u.display_name AS owner_name, u.username AS owner_username,"
    f" p.auto_archive_days, p.auto_archived_at, {auto_archive.DUE_AT_COLUMN}"
)


def role_rank(role: str | None) -> int:
    return ROLES.index(role) if role in ROLES else -1


def slugify(title: str) -> str:
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")[:40].strip("-")
    return f"{base or 'project'}-{secrets.token_hex(2)}"


def clean_title(title: str) -> str:
    title = (title or "").strip()
    if not title or len(title) > MAX_TITLE:
        raise Invalid(f"title must have 1–{MAX_TITLE} characters")
    return title


def to_api(row: dict, role: str | None = None) -> dict:
    out = {
        "id": str(row["id"]), "slug": row["slug"], "title": row["title"],
        "description": row.get("description") or "", "manuscript": bool(row.get("manuscript", True)),
        "owner": {"id": str(row["owner_id"]),
                  "display_name": row.get("owner_name") or row.get("owner_username") or ""},
        "main_path": row["main_path"], "engine": row["engine"], "settings": row["settings"] or {},
        "archived": row["archived"], "git_head": row.get("git_head"),
        "dirty": row.get("dirty_at") is not None, "review_rule": row.get("review_rule") or "relaxed",
        "created_at": row["created_at"], "updated_at": row["updated_at"],
        # Automatic archiving (projects/auto_archive.py): days (None = off), when it is due, when it happened.
        "auto_archive_days": row.get("auto_archive_days"), "auto_archive_at": row.get("auto_archive_at"),
        "auto_archived_at": row.get("auto_archived_at"),
    }
    if role is not None:
        out["role"] = role
    if "tags" in row:  # the requesting member's personal tags (``list_for_user``)
        out["tags"] = [{**t, "id": str(t["id"])} for t in row["tags"] or []]
    return out


def clean_description(text: str | None) -> str:
    text = (text or "").strip()
    if len(text) > MAX_DESCRIPTION:
        raise Invalid(f"description must have at most {MAX_DESCRIPTION} characters")
    return text


def insert_project(conn, title: str, owner_id: str, *, manuscript: bool = True,
                   description: str = "", project_id: str | None = None) -> dict:
    """Project row + owner membership; retries the random slug suffix on collision. ``project_id``: the
    id to use (an import prepares the git repository before the row exists)."""
    title = clean_title(title)
    description = clean_description(description)
    for _ in range(8):
        row = conn.execute(
            "INSERT INTO projects (id, slug, title, owner_id, manuscript, description)"
            " VALUES (coalesce(%s::uuid, gen_random_uuid()), %s, %s, %s, %s, %s)"
            " ON CONFLICT (slug) DO NOTHING RETURNING id",
            (project_id, slugify(title), title, owner_id, manuscript, description),
        ).fetchone()
        if row:
            conn.execute(
                "INSERT INTO project_members (project_id, user_id, role) VALUES (%s, %s, 'owner')",
                (row["id"], owner_id),
            )
            return get_project(conn, str(row["id"]))
    raise Conflict("could not allocate a unique slug")


def get_project(conn, project_id: str) -> dict | None:
    return conn.execute(
        f"SELECT {_PROJECT_COLS} FROM projects p JOIN users u ON u.id = p.owner_id WHERE p.id = %s",
        (project_id,),
    ).fetchone()


def project_exists(conn, project_id: str) -> bool:
    """Cheap existence check for the access gate (the full row computes the automatic-archiving date)."""
    return conn.execute("SELECT 1 FROM projects WHERE id = %s", (project_id,)).fetchone() is not None


def require_project(conn, project_id: str) -> dict:
    row = get_project(conn, project_id)
    if row is None:
        raise NotFound("no such project")
    return row


def list_for_user(conn, user_id: str, include_archived: bool = True) -> list[dict]:
    """The user's projects with their role and the user's own tags (``projects.tags``)."""
    rows = conn.execute(
        f"SELECT {_PROJECT_COLS}, m.role, {TAGS_OF_MEMBER_SQL} FROM project_members m"
        " JOIN projects p ON p.id = m.project_id JOIN users u ON u.id = p.owner_id"
        " WHERE m.user_id = %s AND (%s OR NOT p.archived) ORDER BY p.updated_at DESC",
        (user_id, include_archived),
    ).fetchall()
    return [to_api(r, r["role"]) for r in rows]


def _check_settings(settings) -> dict:
    """Known keys are typed (``auto_compile`` and ``track_changes`` bool, ``spell_lang`` off|en|de); None
    removes a key. ``track_changes``: everyone types with track changes on (docs/develop/track-changes.md)."""
    if not isinstance(settings, dict):
        raise Invalid("settings must be an object")
    for flag in ("auto_compile", "track_changes"):
        if settings.get(flag) is not None and not isinstance(settings[flag], bool):
            raise Invalid(f"settings.{flag} must be true or false")
    if settings.get("spell_lang") is not None and settings["spell_lang"] not in SPELL_LANGS:
        raise Invalid(f"settings.spell_lang must be one of {', '.join(SPELL_LANGS)}")
    _check_spell_words(settings.get("spell_words"))
    # The project dictionary has its own cap; everything else shares MAX_SETTINGS_BYTES.
    if len(json.dumps({k: v for k, v in settings.items() if k != "spell_words"})) > MAX_SETTINGS_BYTES:
        raise Invalid("settings are too large")
    return settings


def _check_spell_words(words) -> None:
    """``spell_words``: the project dictionary of the spell check, a list of short words."""
    if words is None:
        return
    if not isinstance(words, list) or len(words) > MAX_SPELL_WORDS \
            or not all(isinstance(w, str) and 0 < len(w) <= 64 for w in words):
        raise Invalid(f"settings.spell_words must be a list of at most {MAX_SPELL_WORDS} words")


def check_patch(fields: dict) -> dict:
    """The patchable fields of ``fields``, checked as a settings change checks them (also an imported
    project row, ADR 8)."""
    clean = {k: v for k, v in fields.items() if k in PATCHABLE}
    if "title" in clean:
        clean["title"] = clean_title(clean["title"])
    if "description" in clean:
        clean["description"] = clean_description(clean["description"])
    if "main_path" in clean:
        clean["main_path"] = normalise(clean["main_path"])
        if not is_safe_main(clean["main_path"]):
            raise Invalid("main file name may only use letters, digits, spaces and _ . + - (not leading)")
    if "engine" in clean and clean["engine"] not in ENGINES:
        raise Invalid(f"engine must be one of {', '.join(ENGINES)}")
    if "settings" in clean:
        clean["settings"] = _check_settings(clean["settings"])
    if "archived" in clean:
        clean["archived"] = bool(clean["archived"])
    if "auto_archive_days" in clean:
        clean["auto_archive_days"] = _check_auto_archive_days(clean["auto_archive_days"])
    return clean


def _check_auto_archive_days(days) -> int | None:
    """None switches automatic archiving off; otherwise whole days in ``MIN_DAYS..MAX_DAYS``."""
    lo, hi = auto_archive.MIN_DAYS, auto_archive.MAX_DAYS
    if days is not None and (isinstance(days, bool) or not isinstance(days, int) or not lo <= days <= hi):
        raise Invalid(f"auto_archive_days must be {lo}–{hi} days or null (off)")
    return days


def _lifecycle_sets(clean: dict) -> str:
    """Archiving by hand clears the automatic mark; restoring or changing the setting restarts the quiet
    period (the baseline of ``auto_archive``), so a restored project is not archived again at once."""
    sets = ", auto_archived_at = NULL" if "archived" in clean else ""
    if "auto_archive_days" in clean or clean.get("archived") is False:
        sets += ", auto_archive_baseline = now()"
    return sets


def update_project(conn, project_id: str, fields: dict) -> dict:
    """Patch the project row; ``settings`` is merged key by key (a None value removes the key),
    so two browsers changing different settings do not overwrite each other."""
    clean = check_patch(fields)
    settings = clean.pop("settings", None)
    if settings is not None:
        current = dict(require_project(conn, project_id)["settings"] or {})
        current.update(settings)
        clean["settings"] = Jsonb({k: v for k, v in current.items() if v is not None})
    if clean:
        sets = ", ".join(f"{k} = %s" for k in clean)
        # A new main file or engine changes the build; switching auto-compile on asks for one.
        if {"main_path", "engine"} & clean.keys() or (settings or {}).get("auto_compile") is True:
            sets += f", {SOURCES_CHANGED_NOW}"
        sets += _lifecycle_sets(clean)
        conn.execute(f"UPDATE projects SET {sets}, updated_at = now() WHERE id = %s",
                     (*clean.values(), project_id))
    return require_project(conn, project_id)


def delete_project(conn, project_id: str) -> None:
    conn.execute("DELETE FROM projects WHERE id = %s", (project_id,))


def touch(conn, project_id: str, dirty: bool = True) -> None:
    """Structural change: bump ``updated_at`` and mark the live state dirty for the git snapshot and
    the automatic build (``builds.auto``), which starts at once: the change is complete."""
    if dirty:
        conn.execute("UPDATE projects SET dirty_at = coalesce(dirty_at, now()), updated_at = now(),"
                     f" {SOURCES_CHANGED_NOW} WHERE id = %s", (project_id,))
    else:
        conn.execute("UPDATE projects SET updated_at = now() WHERE id = %s", (project_id,))


def member_role(conn, project_id: str, user_id: str) -> str | None:
    row = conn.execute("SELECT role FROM project_members WHERE project_id = %s AND user_id = %s",
                       (project_id, user_id)).fetchone()
    return row["role"] if row else None


def list_members(conn, project_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT m.user_id, m.role, m.added_at, u.username, u.display_name FROM project_members m"
        " JOIN users u ON u.id = m.user_id WHERE m.project_id = %s"
        " ORDER BY array_position(ARRAY['owner','editor','commenter','viewer'], m.role), u.username",
        (project_id,),
    ).fetchall()
    return [{"user_id": str(r["user_id"]), "username": r["username"],
             "display_name": r["display_name"] or r["username"], "role": r["role"],
             "added_at": r["added_at"]} for r in rows]


def set_member(conn, project_id: str, user_id: str, role: str) -> None:
    """Add or change a member. The owner stays owner; ``owner`` cannot be granted here."""
    if role not in ("editor", "commenter", "viewer"):
        raise Invalid("role must be editor, commenter or viewer")
    project = require_project(conn, project_id)
    if str(project["owner_id"]) == str(user_id):
        raise Conflict("the owner's role cannot be changed")
    if not conn.execute("SELECT 1 FROM users WHERE id = %s AND NOT disabled", (user_id,)).fetchone():
        raise NotFound("no such user")
    conn.execute(
        "INSERT INTO project_members (project_id, user_id, role) VALUES (%s, %s, %s)"
        " ON CONFLICT (project_id, user_id) DO UPDATE SET role = EXCLUDED.role",
        (project_id, user_id, role),
    )


def remove_member(conn, project_id: str, user_id: str) -> None:
    project = require_project(conn, project_id)
    if str(project["owner_id"]) == str(user_id):
        raise Conflict("the owner cannot be removed")
    conn.execute("DELETE FROM project_members WHERE project_id = %s AND user_id = %s",
                 (project_id, user_id))


def _like_pattern(text: str) -> str:
    return "%" + re.sub(r"([\\%_])", r"\\\1", text) + "%"


def member_candidates(conn, project_id: str, query: str, limit: int = CANDIDATE_LIMIT) -> list[dict]:
    """Enabled users who are neither members nor invited yet, for the owner's invite search (ADR 3 §11).

    Matches anywhere in the user or display name (the directory lists every user anyway, ADR 3 §11).
    Only ``id``, ``username`` and ``display_name`` leave this function: the lookup must not become a
    way to read other user data. Exact and prefix matches of the user name come first."""
    query = query.strip()
    pattern = _like_pattern(query)
    rows = conn.execute(
        "SELECT u.id, u.username, u.display_name FROM users u WHERE NOT u.disabled"
        " AND NOT EXISTS (SELECT 1 FROM project_members m WHERE m.project_id = %(pid)s AND m.user_id = u.id)"
        " AND NOT EXISTS (SELECT 1 FROM project_invitations i"
        " WHERE i.project_id = %(pid)s AND i.invitee_id = u.id)"
        " AND (u.username ILIKE %(pat)s OR u.display_name ILIKE %(pat)s)"
        " ORDER BY lower(u.username) = lower(%(q)s) DESC, u.username ILIKE %(prefix)s DESC, u.username"
        " LIMIT %(limit)s",
        {"pid": project_id, "pat": pattern, "q": query, "prefix": pattern[1:], "limit": limit},
    ).fetchall()
    return [{"id": str(r["id"]), "username": r["username"],
             "display_name": r["display_name"] or r["username"]} for r in rows]
