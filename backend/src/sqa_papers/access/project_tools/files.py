"""Files of the token's project beyond read/write/edit (``access.tools``): folders, binary uploads
(figures, zips), move/rename, delete, project-wide search and replace, the outline."""

from __future__ import annotations

from ...writing import _ext
from ..common import AccessError, Viewer
from ..visibility import hides_confidential
from . import limits
from .common import Result, decode_b64, project, result, tool


def _file(conn, project_id: str, path: str) -> dict:
    row = _ext.store().get_file_by_path(conn, project_id, str(path or "").strip().strip("/"))
    if row is None:
        raise AccessError(f"No file or folder {path!r} in the project.", "not_found", 404)
    return row


def _files_event(conn, project_id: str, action: str, paths: list[str]) -> None:
    _ext.publish(conn, project_id, "files", {"action": action, "paths": paths[:50]})


@tool("create_project_folder", "projects:write",
      "Create a folder (and missing parents), e.g. 'figures' or 'sections/appendix'.")
def create_project_folder(conn, viewer: Viewer, path: str) -> Result:
    _row, who = project(conn, viewer, "editor")
    with _ext.project_errors():
        row = _ext.store().create_folder(conn, who.project_id, path, who.actor())
    _files_event(conn, who.project_id, "created", [row["path"]])
    return result(who, {"path": row["path"], "kind": "folder", "created": True})


@tool("upload_project_file", "projects:write",
      "Upload a file as base64 (figures: PNG/JPG/PDF/SVG, data, any binary; at most 25 MB) to `path`, "
      "replacing an existing file there. A .zip unpacks below `path` (a folder, '' = root) unless `path` "
      "ends in .zip. Larger files: multipart POST /api/projects/{id}/files/upload with the same token.")
def upload_project_file(conn, viewer: Viewer, path: str, content_base64: str, filename: str = "") -> Result:
    from ...projects import uploads

    _row, who = project(conn, viewer, "editor")
    data = decode_b64(content_base64)
    if viewer.external:
        limits.check_uploads(conn, viewer.user_id, logged_already=False)
    target = str(path or "").strip()
    name = filename or target.rsplit("/", 1)[-1]
    if not target and not uploads.is_zip(name or ".zip", data):
        raise AccessError("path is required", "invalid", 422)
    with _ext.project_errors():
        saved = uploads.save(conn, who.project_id, target, name or "upload.zip", data, who.actor())
    files = [{"path": f["path"], "kind": f["kind"], "size": f.get("size")} for f in saved["files"]]
    return result(who, {"files": files, "skipped": saved["skipped"], "bytes": len(data)})


@tool("move_project_file", "projects:write",
      "Rename or move a file or folder (with everything below it); the main file setting follows.")
def move_project_file(conn, viewer: Viewer, path: str, new_path: str) -> Result:
    _row, who = project(conn, viewer, "editor")
    row = _file(conn, who.project_id, path)
    with _ext.project_errors():
        moved = _ext.store().rename(conn, who.project_id, str(row["id"]), new_path, who.actor())
    _files_event(conn, who.project_id, "renamed", [row["path"], moved["path"]])
    return result(who, {"path": row["path"], "new_path": moved["path"]})


@tool("delete_project_file", "projects:write",
      "Delete a file, or a folder with everything below it. History keeps old versions (restore_version).")
def delete_project_file(conn, viewer: Viewer, path: str) -> Result:
    _row, who = project(conn, viewer, "editor")
    row = _file(conn, who.project_id, path)
    with _ext.project_errors():
        removed = _ext.store().delete_file(conn, who.project_id, str(row["id"]), who.actor())
    _files_event(conn, who.project_id, "deleted", removed)
    return result(who, {"deleted": removed})


def _query(query: str, regex: bool, case: bool, word: bool, include: str, exclude: str):
    from ...projects import search as S

    return S.Query(q=str(query), regex=bool(regex), case=bool(case), word=bool(word),
                   include=str(include or ""), exclude=str(exclude or ""))


@tool("search_project", "projects:read",
      "Search all text files of the project like the search panel: plain text or regex, case, whole word, "
      "include/exclude globs ('sections/**, *.tex'). Matches grouped by file with line and context.")
def search_project(conn, viewer: Viewer, query: str, regex: bool = False, case: bool = False,
                   word: bool = False, include: str = "", exclude: str = "",
                   max_matches: int = 200) -> Result:
    from ...writing import agent

    _row, who = project(conn, viewer)
    with _ext.project_errors():
        found = agent.search_files(conn, who.project_id, _query(query, regex, case, word, include, exclude),
                                   external=viewer.external, guest=hides_confidential(viewer))
    return result(who, _trim(found, max(1, min(int(max_matches), 2000))))


def _trim(found: dict, limit: int) -> dict:
    left, files = limit, []
    for f in found["files"]:
        matches = [{"line": m["line"], "text": m["before"] + m["match"] + m["after"], "match": m["match"]}
                   for m in f["matches"][:left]]
        left -= len(matches)
        files.append({"path": f["path"], "count": f["count"], "generated": f["generated"],
                      "matches": matches})
        if left <= 0:
            break
    return {"files": files, "total": found["total"],
            "truncated": found["truncated"] or left <= 0 and found["listed"] > limit}


@tool("replace_in_project", "projects:write",
      "Replace every match of a search across the project (same options as search_project; regex "
      "replacements may use $1, $&). `expected_total`, if given, must equal the current number of "
      "matches (else conflict, nothing changes). Generated files are skipped.")
def replace_in_project(conn, viewer: Viewer, query: str, replacement: str, regex: bool = False,
                       case: bool = False, word: bool = False, include: str = "", exclude: str = "",
                       expected_total: int | None = None) -> Result:
    from ...projects import search as S
    from ...writing import agent

    _row, who = project(conn, viewer, "editor")
    q = _query(query, regex, case, word, include, exclude)
    with _ext.project_errors():
        if expected_total is not None:
            seen = agent.search_files(conn, who.project_id, q, external=viewer.external,
                                      guest=hides_confidential(viewer))
            writable = sum(f["count"] for f in seen["files"] if not f["generated"])
            if writable != int(expected_total):
                raise AccessError(f"{writable} matches now, not {expected_total}; search again",
                                  "conflict", 409)
        done = agent.replace_files(conn, who.project_id, q, str(replacement), who.actor(), S.Target())
    return result(who, done)


@tool("project_outline", "projects:read",
      "Headings (part … paragraph) in reading order from the main file through \\input/\\include, "
      "each with path, line and \\label; `main_path` picks another root document.")
def project_outline(conn, viewer: Viewer, main_path: str | None = None) -> Result:
    from ...writing import outline
    from ...writing import project as wp

    row, who = project(conn, viewer)
    main = main_path or conn.execute("SELECT main_path FROM projects WHERE id = %s",
                                     (row["id"],)).fetchone()["main_path"]
    texts = {f["path"]: wp.read_text(conn, f["id"]) for f in wp.tex_files(conn, who.project_id)}
    return result(who, outline.outline(texts, main))
