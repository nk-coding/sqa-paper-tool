"""The compiled document seen from the source (SyncTeX both ways) and the project's settings (general,
engine, auto-compile) and spell-check dictionary. Compiling, builds, logs, PDFs, compile targets, the
main file and the word count are the build tools in ``access.tools`` (``writing.agent_builds``)."""

from __future__ import annotations

from ...writing import _ext
from ..common import AccessError, Viewer
from .common import Result, project, result, tool


def _synctex(conn, project_id: str, main_path: str | None, build: int | None):
    """``(build number, main_path, parsed SyncTeX)`` of the newest build of the target that has one."""
    from ... import blobs
    from ...writing import synctex

    sql = ("SELECT number, main_path, synctex_sha256 FROM project_builds WHERE project_id = %s"
           " AND synctex_sha256 IS NOT NULL")
    args: list = [project_id]
    if build is not None:
        sql, args = sql + " AND number = %s", [*args, int(build)]
    else:
        sql += " AND main_path = coalesce(%s, (SELECT main_path FROM projects WHERE id = %s))"
        args += [main_path, project_id]
    row = conn.execute(sql + " ORDER BY number DESC LIMIT 1", args).fetchone()
    if row is None or not blobs.exists(row["synctex_sha256"]):
        raise AccessError("No build with SyncTeX data yet; compile the project first.", "not_found", 404)
    return row["number"], row["main_path"], synctex.parse(blobs.path_for(row["synctex_sha256"]).read_bytes())


def _exact_line(conn, project_id: str, number: int, path: str, line: int) -> dict | None:
    """Where the line's text starts and ends per the build's position build (``builds.positions``)."""
    from ...builds import positions, service

    row = service.get(conn, project_id, number)
    if row is None or positions.row_status(row) != "ready":
        return None
    ends = {s["side"]: s["pos"] for s in positions.to_api(row)["sentences"]
            if s["path"] == path and s["line"] == line and s["edge"]}
    return ends if len(ends) == 2 else None


@tool("find_pdf_for_source", "projects:read",
      "SyncTeX forward search: where a source line appears in the compiled PDF (page, x, y and a rect in "
      "PDF points from the page's top-left). Uses the newest build of `main_path` (default: main file). "
      "`exact` (when the build's position build is ready): {start, end} of the line's text, each "
      "{page, x, y = baseline, h = line height}.")
def find_pdf_for_source(conn, viewer: Viewer, path: str, line: int, main_path: str | None = None,
                        build: int | None = None) -> Result:
    from ...writing import synctex

    _row, who = project(conn, viewer)
    number, main, sync = _synctex(conn, who.project_id, main_path, build)
    pos = synctex.forward(sync, str(path), int(line))
    exact = _exact_line(conn, who.project_id, number, str(path), int(line))
    return result(who, {"build": number, "main_path": main, "path": path, "line": int(line),
                        "found": pos is not None or exact is not None, **(pos or {}),
                        **({"exact": exact} if exact else {})})


@tool("find_source_for_pdf", "projects:read",
      "SyncTeX inverse search: the source file and line under a point of the compiled PDF (page 1-based, "
      "x/y in PDF points from the page's top-left, e.g. from find_pdf_for_source or a rendered page).")
def find_source_for_pdf(conn, viewer: Viewer, page: int, x: float, y: float, main_path: str | None = None,
                        build: int | None = None) -> Result:
    from ...writing import synctex

    _row, who = project(conn, viewer)
    number, main, sync = _synctex(conn, who.project_id, main_path, build)
    hit = synctex.inverse(sync, int(page), float(x), float(y))
    return result(who, {"build": number, "main_path": main, "page": int(page), "found": hit is not None,
                        **(hit or {})})


@tool("update_project_settings", "projects:write",
      "Change the project's title, description, spell-check language (off | en | de), LaTeX engine "
      "(pdflatex | xelatex | lualatex), auto-compile (true/false) or track changes for everyone "
      "(true/false: every member's typing becomes tracked changes); only the arguments given change. "
      "The main file: set_project_main_file.")
def update_project_settings(conn, viewer: Viewer, title: str | None = None, description: str | None = None,
                            spell_language: str | None = None, engine: str | None = None,
                            auto_compile: bool | None = None, track_changes: bool | None = None) -> Result:
    _row, who = project(conn, viewer, "editor", manuscript=False)
    fields: dict = {k: v for k, v in (("title", title), ("description", description), ("engine", engine))
                    if v is not None}
    flags = {k: v for k, v in (("spell_lang", spell_language), ("auto_compile", auto_compile),
                               ("track_changes", track_changes)) if v is not None}
    if flags:
        fields["settings"] = flags
    if not fields:
        raise AccessError("nothing to change", "invalid", 422)
    with _ext.project_errors():
        row = _ext.store().update_project(conn, who.project_id, fields)
    _ext.publish(conn, who.project_id, "project", {"fields": sorted(fields)})
    settings = row.get("settings") or {}
    return result(who, {"title": row["title"], "description": row.get("description"),
                        "engine": row.get("engine"), "spell_language": settings.get("spell_lang"),
                        "auto_compile": settings.get("auto_compile"),
                        "track_changes": bool(settings.get("track_changes"))})


@tool("add_spelling_words", "projects:write", "Add words to the project's spell-check dictionary.")
def add_spelling_words(conn, viewer: Viewer, words: list[str]) -> Result:
    from ...writing import spelling

    _row, who = project(conn, viewer, "editor", manuscript=False)
    clean = [str(w).strip() for w in (words or []) if str(w).strip()][:200]
    if not clean or any(len(w) > spelling.MAX_WORD_LEN for w in clean):
        raise AccessError(f"send 1..200 words of at most {spelling.MAX_WORD_LEN} characters", "invalid", 422)
    current: list[str] = []
    for word in clean:
        current = spelling.add_project_word(conn, who.project_id, word)
    _ext.publish(conn, who.project_id, "project", {"fields": ["settings"]})
    return result(who, {"spell_words": current})
