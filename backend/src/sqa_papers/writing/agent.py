"""Project operations shared by the in-platform project chat and the external agent tools.

The project chat only reads and *proposes* (``propose_edit`` → suggestion); external tokens with
``projects:write`` edit directly (``write_file`` / ``edit_file``, origin ``token``).
"""

from __future__ import annotations

import hashlib

from .. import db
from ..access.common import AccessError, jsonable
from . import _ext, claims, latex, statements, suggestions
from . import project as P
from .project import Who

MAX_LINES = 400
MAX_CHARS = 40_000
MAX_HITS = 100
MAX_DIAGNOSTICS = 200


def list_files(conn, project_id: str) -> list[dict]:
    return jsonable([{"path": f["path"], "kind": f["kind"], "generated": f["generated"], "size": f["size"],
                      "file_id": f["id"], "updated_at": f["updated_at"]} for f in P.files(conn, project_id)])


def read_lines(conn, project_id: str, path: str, start_line: int | None = None,
               end_line: int | None = None, *, external: bool = False) -> dict:
    """Lines ``start_line..end_line`` (1-based, inclusive) of a text file, capped.

    ``external`` (agent tokens): sqa-refs.bib without confidential papers (``refs.visible_text``)."""
    from . import refs

    row = P.text_file(conn, project_id, path=path)
    text = refs.visible_text(conn, project_id, row, external=external)
    lines = text.split("\n")
    first = max(1, int(start_line or 1))
    last = min(len(lines), int(end_line or len(lines)), first + MAX_LINES - 1)
    chunk, size = [], 0
    for no in range(first, last + 1):
        size += len(lines[no - 1]) + 1
        if size > MAX_CHARS and chunk:
            last = no - 1
            break
        chunk.append(lines[no - 1])
    return {"path": row["path"], "file_id": str(row["id"]), "start_line": first, "end_line": last,
            "total_lines": len(lines), "truncated": last < min(len(lines), int(end_line or len(lines))),
            "generated": row["generated"], "sha256": text_sha256(text), "text": "\n".join(chunk)}


def text_sha256(text: str) -> str:
    """The version of a text file an agent read: pass it back as ``expected_sha256`` when writing."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_version(conn, row: dict, expected_sha256: str | None) -> None:
    """Optimistic concurrency for agent writes: refuse when the file changed since it was read."""
    if not expected_sha256:
        return
    current = text_sha256(P.read_text(conn, row["id"]))
    if current != str(expected_sha256).strip().lower():
        raise AccessError(f"{row['path']} changed since you read it (now {current[:12]}); read it again "
                          "or use edit_project_file", "conflict", 409)


def search(conn, project_id: str, query: str, max_hits: int = MAX_HITS) -> list[dict]:
    """grep over the project's text files: case-insensitive regex, literal if it is not a valid one; one hit
    per line. Runs in the search panel's engine (``projects.search``: the ``regex`` module under its time
    limits), so a catastrophic pattern fails fast instead of stalling the API."""
    from ..projects import search as S

    query = str(query or "")
    if not query.strip():
        raise AccessError("query is empty", "invalid", 422)
    pattern, clock, hits = _grep_pattern(query), S.Clock(), []
    for row in P.files(conn, project_id, "text"):
        text = P.read_text(conn, row["id"])
        if len(text) > S.MAX_FILE_CHARS:
            continue
        try:
            for line, shown in _line_hits(S.first_per_line(pattern, text, clock), text):
                hits.append({"path": row["path"], "line": line, "text": shown[:300]})
                if len(hits) >= max_hits:
                    return hits
        except S.OutOfTime:
            break
        except S.PatternTooSlow as exc:
            raise AccessError(exc.detail, exc.code, exc.status) from exc
    return hits


def _grep_pattern(query: str):
    from ..projects import search as S
    from ..projects.errors import Invalid

    try:
        return S.compile_query(S.Query(query, regex=True))
    except Invalid:
        try:
            return S.compile_query(S.Query(query))
        except Invalid as exc:
            raise AccessError(exc.detail, exc.code, exc.status) from exc


def _line_hits(matches, text: str):
    """(1-based line, line text) of each match, counting lines as it goes."""
    at, line = 0, 1
    for m in matches:
        line += text.count("\n", at, m.start())
        at = m.start()
        end = text.find("\n", at)
        yield line, text[text.rfind("\n", 0, at) + 1:end if end >= 0 else len(text)]


def search_files(conn, project_id: str, query, *, external: bool) -> dict:
    """The search panel's search (``projects.search``: plain/regex, case, word, globs), grouped by file.
    ``external`` (tokens, guests): sqa-refs.bib without the entries of confidential papers."""
    from ..projects import search as S
    from . import refs

    pid = str(project_id)
    return S.search(_ext.store().list_files(conn, pid), query,
                    lambda row: refs.visible_text(conn, pid, row, external=external))


def replace_files(conn, project_id: str, query, replacement: str, actor, target) -> dict:
    """Replace the matches in all targeted files or none (409 when the expected counts changed)."""
    from ..projects import search as S
    from ..projects import textdocs

    pid = str(project_id)
    result = S.replace(conn, _ext.store().list_files(conn, pid), query, replacement, actor, target,
                       lambda row: textdocs.read_text(conn, str(row["id"])))
    if result["files"]:
        paths = [f["path"] for f in result["files"]][:50]
        _ext.publish(conn, pid, "files", {"action": "replaced", "paths": paths})
    return result


def find_unique(text: str, find: str) -> int:
    """Offset of the only occurrence of ``find``; refuses missing and ambiguous matches."""
    if not find:
        raise AccessError("find must not be empty", "invalid", 422)
    count = text.count(find)
    if count != 1:
        what = "does not occur" if count == 0 else f"occurs {count} times; include more context"
        raise AccessError(f"find text {what}", "no_match" if count == 0 else "ambiguous", 409)
    return text.index(find)


def edit_file(conn, who: Who, path: str, find: str, replace: str, expected_sha256: str | None = None) -> dict:
    """Direct exact find/replace (external agents with projects:write)."""
    who.require("editor")
    row = P.text_file(conn, who.project_id, path=path)
    P.require_writable(row)
    check_version(conn, row, expected_sha256)
    before = P.read_text(conn, row["id"])
    start = find_unique(before, find)
    try:
        update_id = _ext.ydocs().apply_edits(conn, str(row["id"]), [(start, start + len(find), replace)],
                                             who.actor(), expect={start: find})
    except ValueError as exc:
        raise AccessError("the file changed meanwhile; read it again", "conflict", 409) from exc
    statements.record_diff(conn, who, str(row["id"]), before)  # agent sentences → evidence check
    text = P.read_text(conn, row["id"])
    return {"path": row["path"], "file_id": str(row["id"]), "update_id": update_id,
            "line": latex.line_of(text, start), "sha256": text_sha256(text)}


MAX_BATCH_EDITS = 200


def _batch_plan(conn, who: Who, edits: list[dict], expected: dict) -> dict[str, dict]:
    """path → ``{row, before, ranges}`` for ``edit_files``, every edit located and checked before any
    is applied: ``find`` occurs exactly once in its file as it is before the call, and no two edits of
    a file overlap. Errors name the edit (1-based)."""
    plan: dict[str, dict] = {}
    for n, edit in enumerate(edits, 1):
        if not isinstance(edit, dict) or not isinstance(edit.get("path"), str) \
                or not isinstance(edit.get("find"), str) or not isinstance(edit.get("replace"), str):
            raise AccessError(f"edit {n}: give path, find and replace as strings", "invalid", 422)
        path = edit["path"].strip().lstrip("/")
        if path not in plan:
            row = P.text_file(conn, who.project_id, path=path)
            P.require_writable(row)
            check_version(conn, row, expected.get(path) or expected.get(row["path"]))
            plan[path] = {"row": row, "before": P.read_text(conn, row["id"]), "ranges": []}
        try:
            start = find_unique(plan[path]["before"], edit["find"])
        except AccessError as exc:
            raise AccessError(f"edit {n} ({path}): {exc.detail}; nothing was changed", exc.code,
                              exc.status) from None
        for other, (s, e, _r) in plan[path]["ranges"]:
            if start < e and s < start + len(edit["find"]):
                raise AccessError(f"edits {other} and {n} overlap in {path}; nothing was changed",
                                  "overlap", 409)
        plan[path]["ranges"].append((n, (start, start + len(edit["find"]), edit["replace"])))
    return plan


def edit_files(conn, who: Who, edits: list[dict], expected_sha256: dict[str, str] | None = None) -> dict:
    """Several exact find/replace edits across files, all or none (one transaction; nothing is written
    until every edit is located). Each ``find`` is looked up in its file as it is before the call."""
    who.require("editor")
    if not edits or len(edits) > MAX_BATCH_EDITS:
        raise AccessError(f"give 1 to {MAX_BATCH_EDITS} edits", "invalid", 422)
    plan = _batch_plan(conn, who, list(edits), dict(expected_sha256 or {}))
    out = []
    for path, item in plan.items():
        row, ranges = item["row"], [r for _n, r in item["ranges"]]
        try:
            update_id = _ext.ydocs().apply_edits(conn, str(row["id"]), ranges, who.actor(),
                                                 expect={s: item["before"][s:e] for s, e, _r in ranges})
        except ValueError as exc:
            raise AccessError(f"{path} changed meanwhile; read it again (nothing was changed)",
                              "conflict", 409) from exc
        statements.record_diff(conn, who, str(row["id"]), item["before"])
        text = P.read_text(conn, row["id"])
        out.append({"path": row["path"], "file_id": str(row["id"]), "update_id": update_id,
                    "edits": len(ranges), "lines": sorted(latex.line_of(text, s) for s, _e, _r in ranges),
                    "sha256": text_sha256(text)})
    return {"files": out, "edits": len(edits)}


def write_file(conn, who: Who, path: str, content: str, expected_sha256: str | None = None) -> dict:
    """Replace a text file's content (minimal diff, so anchors survive) or create the file."""
    who.require("editor")
    path = str(path or "").strip().lstrip("/")
    row = P.file_by_path(conn, who.project_id, path)
    if row is None:
        with _ext.project_errors():
            created = _ext.store().create_text_file(conn, who.project_id, path, content, who.actor())
        statements.record_diff(conn, who, str(created["id"]), "")
        return {"path": path, "file_id": str(created["id"]), "created": True, "sha256": text_sha256(content)}
    if row["kind"] != "text":
        raise AccessError(f"{path} is not a text file", "invalid", 422)
    P.require_writable(row)
    check_version(conn, row, expected_sha256)
    before = P.read_text(conn, row["id"])
    update_id = _ext.ydocs().replace_text(conn, str(row["id"]), content, who.actor())
    statements.record_diff(conn, who, str(row["id"]), before)
    return {"path": path, "file_id": str(row["id"]), "created": False, "changed": update_id is not None,
            "sha256": text_sha256(P.read_text(conn, row["id"]))}


def diagnostics(conn, project_id: str) -> dict:
    build = _ext.builds().latest(conn, str(project_id))
    if not build:
        return {"build": None, "diagnostics": [], "hint": "No build yet; compile the project."}
    diags = list(build.get("diagnostics") or [])
    summary = {k: build.get(k) for k in ("number", "status", "engine", "main_path", "started_at",
                                          "finished_at", "duration_ms", "counts")}
    return jsonable({"build": summary, "diagnostics": diags[:MAX_DIAGNOSTICS],
                     "truncated": len(diags) > MAX_DIAGNOSTICS})


def compile_project(who: Who) -> dict:
    """Run a build now (blocking, up to COMPILE_TIMEOUT); call without holding a connection."""
    viewer = _ext.project_viewer(who.project_id, who.role, who.user_id, who.token_id)
    build = _ext.builds().compile(db.connection, who.project_id, viewer)
    diags = list((build or {}).get("diagnostics") or [])
    return jsonable({**(build or {}), "diagnostics": diags[:MAX_DIAGNOSTICS]})


def propose_edit(conn, who: Who, path: str, find: str, replace: str, rationale: str = "",
                 chat_id: str | None = None, turn_id: str | None = None,
                 evidence: list[dict] | None = None) -> dict:
    """A suggestion replacing the unique occurrence of ``find`` — never a direct write. ``evidence``:
    ``[{sentence, address}]`` for the replacement's sentences, linked when it is accepted."""
    row = P.text_file(conn, who.project_id, path=path)
    P.require_writable(row)
    start = find_unique(P.read_text(conn, row["id"]), find)
    return suggestions.create(conn, who, file_id=str(row["id"]), start=start, end=start + len(find),
                              replacement=replace, rationale=rationale, author_kind="agent", chat_id=chat_id,
                              turn_id=turn_id, evidence=evidence)


def claim_at(conn, who: Who, path: str, quote: str) -> str:
    """The claim covering the unique occurrence of ``quote`` in ``path``; created if there is none."""
    row = P.text_file(conn, who.project_id, path=path)
    start = find_unique(P.read_text(conn, row["id"]), quote)
    end = start + len(quote)
    found = claims.covering(conn, who.project_id, str(row["id"]), start, end)
    return found or str(claims.create(conn, who, file_id=str(row["id"]), start=start, end=end)["id"])
