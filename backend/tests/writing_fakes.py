"""Stand-ins for the other writing streams in ``test_writing_*`` guards (stream F).

The writing package reaches ``ydocs.service``, ``anchors``, ``projects.store``/``events``/``access``
and ``builds.service`` only through ``importlib`` (``sqa_papers.writing._ext``), so swapping
``sys.modules`` entries replaces them. Text lives in memory; files, anchors and everything of
stream F live in the real (temporary) database.

``FakeAnchors`` behaves like sticky positions that never shift: a range keeps its offsets, and
every resolve refreshes the stored quote from the current text (as B's resolver does), so a
same-length edit inside a range is *not* detected by the anchor — only by the suggestion guard.
"""

from __future__ import annotations

import sys
import types
import uuid
from dataclasses import dataclass

import pytest
from fastapi import HTTPException, Request

from sqa_papers import db


@dataclass(frozen=True)
class Actor:
    origin: str
    user_id: str | None = None
    token_id: str | None = None
    share_link_id: str | None = None


class FakeDocs(types.ModuleType):
    Actor = Actor

    def __init__(self) -> None:
        super().__init__("sqa_papers.ydocs.service")
        self.texts: dict[str, str] = {}
        self.writes: list[tuple[str, str, Actor]] = []  # (file_id, kind, actor)

    def create_text(self, conn, file_id, text, actor):
        self.texts[str(file_id)] = text

    def read_text(self, conn, file_id):
        return self.texts.get(str(file_id), "")

    def replace_text(self, conn, file_id, new_text, actor):
        if self.texts.get(str(file_id)) == new_text:
            return None
        self.texts[str(file_id)] = new_text
        self.writes.append((str(file_id), "replace", actor))
        return len(self.writes)

    def apply_edits(self, conn, file_id, edits, actor, expect=None):
        text = self.texts[str(file_id)]
        for start, old in (expect or {}).items():
            if text[start : start + len(old)] != old:
                raise ValueError(f"text at {start} changed")
        for start, end, new in sorted(edits, reverse=True):
            text = text[:start] + new + text[end:]
        self.texts[str(file_id)] = text
        self.writes.append((str(file_id), "edits", actor))
        return len(self.writes)


class FakeAnchors(types.ModuleType):
    def __init__(self, docs: FakeDocs) -> None:
        super().__init__("sqa_papers.anchors")
        self.docs = docs

    def create(self, conn, project_id, file_id, start, end):
        text = self.docs.read_text(conn, file_id)
        return str(
            conn.execute(
                "INSERT INTO anchors (project_id, file_id, quote, prefix, suffix, pos_hint) "
                "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                (
                    project_id,
                    file_id,
                    text[start:end],
                    text[max(0, start - 32) : start],
                    text[end : end + 32],
                    start,
                ),
            ).fetchone()["id"]
        )

    def create_from_client(self, conn, project_id, file_id, rel_start, rel_end):
        raise ValueError("positions unknown to the server (not synced yet?)")

    def reattach(self, conn, anchor_id, file_id, start, end):
        text = self.docs.read_text(conn, file_id)
        if not 0 <= start <= end <= len(text):
            raise ValueError("range outside the text")
        conn.execute(
            "UPDATE anchors SET file_id = %s, quote = %s, prefix = %s, suffix = %s, pos_hint = %s, "
            "state = 'ok', confidence = 1 WHERE id = %s",
            (file_id, text[start:end], text[max(0, start - 32) : start], text[end : end + 32], start,
             anchor_id),
        )
        return self.resolve(conn, anchor_id)

    def reattach_from_client(self, conn, anchor_id, file_id, rel_start, rel_end):
        raise ValueError("positions unknown to the server (not synced yet?)")

    def resolve(self, conn, anchor_id):
        row = conn.execute(
            "SELECT a.*, f.path FROM anchors a LEFT JOIN project_files f ON f.id = a.file_id WHERE a.id = %s",
            (anchor_id,),
        ).fetchone()
        text = self.docs.read_text(conn, row["file_id"])
        start, end = row["pos_hint"], row["pos_hint"] + len(row["quote"])
        state = "ok" if end <= len(text) else "orphaned"
        if state == "ok":
            conn.execute("UPDATE anchors SET quote = %s WHERE id = %s", (text[start:end], anchor_id))
        return {
            "id": str(row["id"]),
            "file_id": str(row["file_id"]),
            "path": row["path"],
            "start": start,
            "end": end,
            "quote": text[start:end] if state == "ok" else row["quote"],
            "state": state,
            "confidence": 1.0 if state == "ok" else 0.0,
            "original_quote": row["original_quote"],
            "original_path": row["original_path"],
            "created_at": row["created_at"].isoformat(),
        }

    def resolve_many(self, conn, project_id, file_id=None, anchor_ids=None):
        ids = [r["id"] for r in conn.execute("SELECT id FROM anchors WHERE project_id = %s", (project_id,))]
        wanted = None if anchor_ids is None else set(map(str, anchor_ids))
        return {str(i): self.resolve(conn, i) for i in ids if wanted is None or str(i) in wanted}

    def to_json(self, resolved):
        return {**resolved, "rel_start": None, "rel_end": None}


class FakeStore(types.ModuleType):
    def __init__(self, docs: FakeDocs) -> None:
        super().__init__("sqa_papers.projects.store")
        self.docs = docs

    def create_text_file(self, conn, project_id, path, text, actor, generated=None):
        row = conn.execute(
            "INSERT INTO project_files (project_id, path, kind, generated) "
            "VALUES (%s, %s, 'text', %s) RETURNING *",
            (project_id, path, generated),
        ).fetchone()
        self.docs.create_text(conn, row["id"], text, actor)
        return row

    def get_file_by_path(self, conn, project_id, path):
        return conn.execute(
            "SELECT * FROM project_files WHERE project_id = %s AND path = %s", (project_id, path)
        ).fetchone()


class FakeEvents(types.ModuleType):
    def __init__(self) -> None:
        super().__init__("sqa_papers.projects.events")
        self.sent: list[tuple[str, str, dict]] = []

    def publish(self, conn, project_id, type, data):
        self.sent.append((str(project_id), type, data))


class FakeBuilds(types.ModuleType):
    def __init__(self) -> None:
        super().__init__("sqa_papers.builds.service")
        self.compiled: list[str] = []

    def latest(self, conn, project_id):
        return None

    def compile(self, conn_factory, project_id, viewer):
        self.compiled.append(str(project_id))
        return {"number": 1, "status": "success", "counts": {"errors": 0}, "diagnostics": []}


@dataclass(frozen=True)
class FakeViewer:
    project_id: str
    role: str
    user: object | None
    token_id: str | None = None
    share_link_id: str | None = None
    guest_name: str | None = None


class RealTexts:
    """``texts[file_id]`` over B's real service; assigning is an edit by a (browser) user."""

    def __init__(self, service) -> None:
        self.service = service

    def __getitem__(self, file_id: str) -> str:
        with db.connection() as conn:
            return self.service.read_text(conn, str(file_id))

    def __setitem__(self, file_id: str, text: str) -> None:
        from sqa_papers.ydocs import Actor as RealActor

        with db.connection() as conn:
            self.service.replace_text(conn, str(file_id), text, RealActor("user"))


class RealDocs:
    """B's real ``ydocs.service`` with the views the guards read (``texts``, ``writes``)."""

    def __init__(self) -> None:
        import importlib

        self.service = importlib.import_module("sqa_papers.ydocs.service")
        self.texts = RealTexts(self.service)
        with db.connection() as conn:
            self.since = conn.execute("SELECT coalesce(max(id), 0) AS n FROM ydoc_updates").fetchone()["n"]

    def read_text(self, conn, file_id):
        return self.service.read_text(conn, str(file_id))

    @property
    def writes(self) -> list[tuple[str, str, types.SimpleNamespace]]:
        """Updates after a file's creation (its first update), oldest first."""
        with db.connection() as conn:
            rows = conn.execute(
                "SELECT u.* FROM ydoc_updates u WHERE u.id > %s AND u.id > "
                "(SELECT min(id) FROM ydoc_updates f WHERE f.file_id = u.file_id) ORDER BY u.id",
                (self.since,),
            ).fetchall()
        return [
            (
                str(r["file_id"]),
                "update",
                types.SimpleNamespace(
                    origin=r["origin"],
                    user_id=str(r["user_id"]) if r["user_id"] else None,
                    token_id=str(r["token_id"]) if r["token_id"] else None,
                ),
            )
            for r in rows
        ]


@dataclass
class Fakes:
    docs: FakeDocs | RealDocs
    anchors: object
    store: object
    events: FakeEvents
    builds: FakeBuilds
    real: bool = False

    def actor(self, origin: str):
        if self.real:
            from sqa_papers.ydocs import Actor as RealActor

            return RealActor(origin)
        return Actor(origin)


def _real() -> Fakes:
    import importlib

    store = importlib.import_module("sqa_papers.projects.store")
    anchors = importlib.import_module("sqa_papers.anchors")
    return Fakes(RealDocs(), anchors, store, FakeEvents(), FakeBuilds(), real=True)


@pytest.fixture(params=["fake", "real"])
def fakes(request, monkeypatch) -> Fakes:
    """Streams A/B as in-memory fakes, then once more with the real modules (B's CRDT documents and
    anchors, A's file store). Events and builds stay recorded fakes in both runs."""
    if request.param == "real":
        request.getfixturevalue("temp_db")
        out = _real()
        mods = (("projects.events", out.events), ("builds.service", out.builds))
    else:
        docs = FakeDocs()
        out = Fakes(docs, FakeAnchors(docs), FakeStore(docs), FakeEvents(), FakeBuilds())
        access = types.ModuleType("sqa_papers.projects.access")
        access.ProjectViewer = FakeViewer
        mods = (
            ("ydocs.service", docs),
            ("anchors", out.anchors),
            ("projects.store", out.store),
            ("projects.events", out.events),
            ("builds.service", out.builds),
            ("projects.access", access),
        )
    for name, mod in mods:
        monkeypatch.setitem(sys.modules, f"sqa_papers.{name}", mod)
    return out


def make_project(owner: dict, members: dict[str, str] | None = None, title: str = "Survey") -> str:
    """A project row with ``owner`` as owner and ``members`` (user id → role)."""
    with db.connection() as conn:
        pid = str(
            conn.execute(
                "INSERT INTO projects (slug, title, owner_id) VALUES (%s, %s, %s) RETURNING id",
                (f"p-{uuid.uuid4().hex[:10]}", title, owner["id"]),
            ).fetchone()["id"]
        )
        for uid, role in {str(owner["id"]): "owner", **(members or {})}.items():
            conn.execute(
                "INSERT INTO project_members (project_id, user_id, role) VALUES (%s, %s, %s)",
                (pid, uid, role),
            )
    return pid


def add_file(fakes: Fakes, project_id: str, path: str, text: str) -> str:
    with db.connection() as conn:
        return str(fakes.store.create_text_file(conn, project_id, path, text, fakes.actor("system"))["id"])


def override_project_gates(app) -> None:
    """Route gates resolved from the session user's ``project_members`` row (stands in for A)."""
    from sqa_papers.auth import sessions
    from sqa_papers.config import settings
    from sqa_papers.writing import deps
    from sqa_papers.writing.project import Who, role_of, role_rank

    def gate(min_role):
        def dependency(request: Request) -> Who:
            user = sessions.user_for_session(request.cookies.get(settings.session_cookie, ""))
            pid = request.path_params["project_id"]
            with db.connection() as conn:
                role = role_of(conn, pid, user.id) if user else None
            if role is None:
                raise HTTPException(404, {"detail": "project not found", "code": "not_found"})
            if role_rank(role) < role_rank(min_role):
                raise HTTPException(403, {"detail": "role too low", "code": "forbidden"})
            return Who.of(FakeViewer(pid, role, user))

        return dependency

    for dep, role in ((deps.VIEWER, "viewer"), (deps.COMMENTER, "commenter"), (deps.EDITOR, "editor")):
        app.dependency_overrides[dep] = gate(role)


def unknown_rel() -> str:
    """Base64 of a Yjs RelativePosition the server cannot place (an unknown client id)."""
    import base64

    from sqa_papers.ydocs import positions

    return base64.b64encode(positions.item_rel(987654321, 5, 0)).decode()
