"""People in an archive (ADR 8 decision 3, §5): who the rows name, matched on import by OIDC subject,
then username.

- **Trusted archive** (its signature verifies here, or an admin imports it): a matched person becomes a
  member with their old role, rows keep naming them.
- **Any other archive**: a matched person is invited with their old role (owners as editors) and the
  rows they wrote are imported like an unmatched author's: owned by the importer, their name kept as
  text. Only the importer themself is named in such an archive (they can only put words in their own
  mouth).

The importer always owns the new project; the original owner, matched in a trusted archive, stays an
owner beside them."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..invitations import INVITE_ROLES, invite
from ..registry import ROLES
from .catalogue import describe
from .tables import TABLES

_FIELDS = ("id", "username", "display_name", "oidc_subject")


def collect(conn, project_id: str) -> list[dict]:
    """Every person an exported row names, with their role in the project (None: not a member)."""
    parts = ["SELECT user_id AS id FROM project_members WHERE project_id = %(p)s",
             "SELECT unnest(shared_with) FROM reports WHERE project_id = %(p)s"]
    for spec in TABLES:
        info = describe(conn, spec.name)
        parts += [f"SELECT t.{col} FROM {spec.name} t WHERE {spec.where}"
                  for col, ref in info.fks.items() if ref == "users"]
    rows = conn.execute(
        "SELECT u.id, u.username, u.display_name, u.oidc_subject, m.role FROM users u"
        " LEFT JOIN project_members m ON m.user_id = u.id AND m.project_id = %(p)s"
        f" WHERE u.id IN ({' UNION '.join(parts)}) ORDER BY u.username", {"p": project_id}).fetchall()
    return [{**{k: (str(r[k]) if r[k] is not None else None) for k in _FIELDS}, "role": r["role"]}
            for r in rows]


def _clean(person) -> dict | None:
    if not isinstance(person, dict) or not isinstance(person.get("id"), str):
        return None
    out = {k: person.get(k) if isinstance(person.get(k), str) else None for k in _FIELDS}
    out["id"] = out["id"].lower()
    out["role"] = person.get("role") if person.get("role") in ROLES else None
    return out


def _match(conn, person: dict) -> dict | None:
    for column in ("oidc_subject", "username"):
        if person.get(column):
            row = conn.execute(f"SELECT id, username, display_name FROM users WHERE {column} = %s "
                               "AND NOT disabled", (person[column],)).fetchone()
            if row:
                return row
    return None


@dataclass
class People:
    importer: str
    persons: dict[str, dict] = field(default_factory=dict)     # old id → person of the archive
    users: dict[str, str] = field(default_factory=dict)        # old id → user id named in rows
    matched: dict[str, dict] = field(default_factory=dict)     # old id → matched user row

    def map(self, old) -> str | None:
        return self.users.get(str(old).lower()) if old else None

    def named(self, old) -> bool:
        return self.map(old) is not None

    def person(self, old) -> dict | None:
        return self.persons.get(str(old).lower()) if old else None


def match(conn, raw: list, importer_id: str, trusted: bool) -> People:
    out = People(str(importer_id))
    for person in filter(None, map(_clean, raw)):
        out.persons[person["id"]] = person
        user = _match(conn, person)
        if user is None:
            continue
        out.matched[person["id"]] = user
        if trusted or str(user["id"]) == out.importer:
            out.users[person["id"]] = str(user["id"])
    return out


def _brief(user: dict, role: str | None) -> dict:
    return {"username": user["username"], "display_name": user.get("display_name") or user["username"],
            "role": role}


def restore(conn, project_id: str, people: People, trusted: bool) -> dict:
    """Members (trusted) or invitations (untrusted) for the matched people with a role; returns the
    report's ``members``, ``invited`` and ``by_name`` (people whose rows keep only their name)."""
    members, invited = [], []
    for old, user in people.matched.items():
        role, uid = people.persons[old]["role"], str(user["id"])
        if role is None or uid == people.importer:
            continue
        if trusted:
            conn.execute("INSERT INTO project_members (project_id, user_id, role) VALUES (%s, %s, %s)"
                         " ON CONFLICT DO NOTHING", (project_id, uid, role))
            members.append(_brief(user, role))
        else:
            role = role if role in INVITE_ROLES else "editor"
            invite(conn, project_id, uid, role, people.importer)
            invited.append(_brief(user, role))
    by_name = [{"username": p.get("username") or "", "display_name": p.get("display_name") or "",
                "matched": old in people.matched}
               for old, p in people.persons.items() if old not in people.users]
    return {"members": members, "invited": invited, "by_name": by_name}
