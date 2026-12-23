"""An ordinary LaTeX project as a new project: Overleaf's *Download source*, or any zipped folder.

*Import project* takes this and our own archives (``archive/``) as one upload; :func:`is_latex_zip` tells
them apart (an archive never holds a ``.tex`` entry). The files come over as they are, except that

- LaTeX sources in an older encoding become UTF-8 (their inputenc declaration too), since the editor
  keeps text in UTF-8: a Latin 1 ``.tex`` would otherwise be a binary nobody can edit;
- ``sqa-refs.bib`` at the root (a ZIP or clone of one of our projects) becomes papers in Literature,
  which write that file again; the tool's own ``.sqa/`` and ``sqa-out/`` stay out;
- ``.git`` and names the compiler could read as options (``-x.tex``) stay out and are reported.

Main file and engine are guessed (:mod:`.latex_sources`); the report says how, and which ``.bib`` files
hold papers that could move to Literature. Nothing moves by itself.
"""

from __future__ import annotations

import posixpath
import re
import zipfile
from pathlib import Path

from .. import db
from . import events, latex_sources, paths, registry, store, templates, textdocs, zipio
from .errors import TooLarge

_OWN = (".sqa", "sqa-out")
_ZIP_SUFFIX = re.compile(r"(\.sqaproj)?\.zip$", re.IGNORECASE)
MAX_LISTED = 50  # skipped / converted paths the report names


def is_latex_zip(path: Path) -> bool:
    """A ZIP holding a ``.tex`` file."""
    try:
        with zipfile.ZipFile(path) as zf:
            return any(n.lower().endswith(".tex") and not n.startswith("__MACOSX/") for n in zf.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


def title_from(filename: str) -> str:
    """The project title of a ZIP: its name, as Overleaf names the ZIP after the project."""
    name = _ZIP_SUFFIX.sub("", posixpath.basename(filename.replace("\\", "/")))
    return " ".join(name.replace("_", " ").split())[:200] or "Imported project"


def import_zip(path: Path, user_id: str, filename: str) -> dict:
    """Make the project (one transaction) → the report the dialog shows; ``ProjectError`` says why not."""
    if path.stat().st_size > zipio.MAX_TOTAL_BYTES:
        raise TooLarge(f"a LaTeX project may have at most {zipio.MAX_TOTAL_BYTES // 2**20} MB")
    skipped: list[dict] = []
    files = zipio.unpack(path.read_bytes(), skipped)
    own = [p for p, _ in files if p.split("/")[0] in _OWN]
    files = {p: data for p, data in files if p not in own}
    skipped += [{"path": p, "reason": "own"} for p in own]
    with db.connection() as conn:
        return _create(conn, user_id, title_from(filename), files, skipped)


def _create(conn, user_id: str, title: str, files: dict[str, bytes | None], skipped: list[dict]) -> dict:
    actor = textdocs.make_actor("user", user_id=user_id)
    managed = files.pop(templates.MANAGED_BIB_PATH, None)
    project = store.create_project(conn, user_id, title, "empty", actor)
    pid = str(project["id"])
    store.check_quota(conn, pid, sum(len(d) for d in files.values() if d), len(files))
    texts, converted = _texts(files)
    for path, data in files.items():
        if data is None:
            if store.get_file_by_path(conn, pid, path) is None:
                store.create_folder(conn, pid, path, actor)
        elif path in texts:
            store.write_text(conn, pid, path, texts[path], actor)
        else:
            store.write_binary(conn, pid, path, data, actor)
    found = _settings(conn, pid, texts, set(files))
    literature = _literature(conn, pid, managed, user_id)
    return {"kind": "latex", "project": {"id": pid, "slug": project["slug"], "title": project["title"]},
            "files": sum(d is not None for d in files.values()), **found, "literature": literature,
            "bibs": _bibs(conn, pid, texts),
            "skipped": skipped[:MAX_LISTED], "converted": converted[:MAX_LISTED]}


def _texts(files: dict[str, bytes | None]) -> tuple[dict[str, str], list[str]]:
    """``(path → text of every text file, paths whose encoding changed)``."""
    codec = latex_sources.declared_codec([d for p, d in files.items() if d and p.lower().endswith(".tex")])
    texts, converted = {}, []
    for path, data in files.items():
        if data is None:
            continue
        text = store.as_text(path, data)
        if text is None and len(data) <= store.MAX_TEXT_BYTES and paths.is_text_name(path):
            text = latex_sources.to_utf8(path, data, codec)
            converted += [path] if text is not None else []
        if text is not None:
            declares = path.lower().endswith((".tex", ".sty", ".cls"))
            texts[path] = latex_sources.declare_utf8(text) if declares else text
    return texts, converted


def _settings(conn, project_id: str, texts: dict[str, str], every: set[str]) -> dict:
    """Set main file and engine → ``{main, documents, engine, engine_from, notes}``."""
    documents = latex_sources.documents(texts, every)
    notes = ["latexmkrc"] if any(posixpath.basename(p) in latex_sources.RC_NAMES for p in every) else []
    if not documents:
        return {"main": None, "documents": [], "engine": None, "engine_from": None,
                "notes": [*notes, "no_main"]}
    main = documents[0]
    engine, why = latex_sources.engine(main, texts, every)
    if "/" in main and latex_sources.closure(main, texts, every)[1]:
        notes.append("nested_main")
    registry.update_project(conn, project_id, {"main_path": main, "engine": engine})
    return {"main": main, "documents": documents, "engine": engine, "engine_from": why, "notes": notes}


def _literature(conn, project_id: str, managed: bytes | None, user_id: str) -> int:
    """The entries of a ``sqa-refs.bib`` of ours, back in Literature under their keys; writes the file."""
    from .. import bibtex
    from ..writing import refs

    added = 0
    if managed:
        text = managed.decode("utf-8", "replace")
        entries, _problems = bibtex.parse_file(text)
        added = bibtex.commit(conn, project_id, text, user_id=user_id,
                              decisions={e.key: "auto" for e in entries})["added"]
    refs.regenerate(conn, project_id)
    return added


def settle(conn, project_id: str, user_id: str | None) -> None:
    """After a git push: a project whose main file is gone gets the pushed one and its engine, and a pushed
    ``sqa-refs.bib`` in a project that had none goes to Literature (not for share-link guests, who
    cannot change papers)."""
    project = registry.require_project(conn, project_id)
    if store.get_file_by_path(conn, project_id, project["main_path"]) is None:
        rows = store.list_files(conn, project_id)
        texts = {r["path"]: textdocs.read_text(conn, str(r["id"])) for r in rows if r["kind"] == "text"}
        if _settings(conn, project_id, texts, {r["path"] for r in rows})["main"]:
            events.publish(conn, project_id, "project", {"fields": ["engine", "main_path"]})
    row = store.get_file_by_path(conn, project_id, templates.MANAGED_BIB_PATH)
    if row is not None and row["kind"] == "text" and not row["generated"] and user_id:
        managed = store.read_raw(conn, row)
        store.delete_file(conn, project_id, str(row["id"]))
        _literature(conn, project_id, managed, user_id)


def _bibs(conn, project_id: str, texts: dict[str, str]) -> list[dict]:
    """The user's .bib files with papers in them: ``[{id, path, papers}]``."""
    from .. import bibtex

    out = []
    for path, text in texts.items():
        if not path.lower().endswith(".bib"):
            continue
        try:
            papers = sum(not bibtex.is_other(e) for e in bibtex.parse_entries(text))
        except bibtex.BibtexError:  # too large to read; it stays the file it is
            continue
        if papers:
            row = store.get_file_by_path(conn, project_id, path)
            out.append({"id": str(row["id"]), "path": path, "papers": papers})
    return out
