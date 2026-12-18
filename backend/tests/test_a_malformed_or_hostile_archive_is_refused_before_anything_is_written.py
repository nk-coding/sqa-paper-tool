"""Guard (ADR 8 §1, §3): an archive is read as hostile. Entry names outside the format (``..``, absolute
paths, anything unknown), tables or columns this instance does not know, a newer format or schema, a blob
that does not hash to its name, an entry compressed like a zip bomb and a project row with values the
project settings would refuse (an unsafe main file, unchecked settings) are refused with a reason, and the
importer gets no project."""
# ruff: noqa: F811

import hashlib
import json

import pytest
from archive_support import edit_rows, export, import_, ok
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from test_projects_support import live_text  # noqa: F401

from sqa_papers import db
from sqa_papers.projects.archive.reading import Refused

ZEROS = b"\x00" * (8 << 20)



def _manifest(change):
    def edit(name: str, data: bytes) -> bytes:
        return json.dumps(change(json.loads(data))).encode() if name == "manifest.json" else data
    return edit


def _project(change: dict):
    return edit_rows("projects", lambda r: {**r, **change})


CASES = {
    "dot-dot": ("../escape.txt", b"x", None),
    "absolute": ("/etc/escape", b"x", None),
    "unknown entry": ("notes.txt", b"x", None),
    "unknown table": ("tables/secrets.jsonl", b"{}\n", None),
    "wrong blob": ("blobs/" + "0" * 64, b"not zeros", None),
    "zip bomb": ("blobs/" + hashlib.sha256(ZEROS).hexdigest(), ZEROS, None),
    "unknown column": (None, None, edit_rows("comments", lambda r: {**r, "secret_column": 1})),
    "newer format": (None, None, _manifest(lambda m: {**m, "version": 99})),
    "newer schema": (None, None, _manifest(lambda m: {**m, "migration": "999_future.sql"})),
    "not an archive": (None, None, _manifest(lambda m: {**m, "format": "something-else"})),
    # The project row sets nothing an owner could not set in the project settings.
    "option as main file": (None, None, _project({"main_path": "-shell-escape.tex"})),
    "settings unchecked": (None, None, _project({"settings": {"spell_words": 7}})),
}


def _craft(src, dst, extra_name, extra_data, edit):
    import zipfile

    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info)
            zout.writestr(info.filename, edit(info.filename, data) if edit else data)
        if extra_name:
            zout.writestr(extra_name, extra_data)
    return dst


@pytest.fixture(scope="module")
def base(app, tmp_path_factory):
    client, user = signed_in(app)
    pid = ok(client.post("/api/projects", json={"title": "Plain", "template": "article"}))["id"]
    main = next(f for f in ok(client.get(f"/api/projects/{pid}/files")) if f["path"] == "main.tex")["id"]
    thread = {"file_id": main, "start": 0, "end": 5, "body": "Hm"}
    ok(client.post(f"/api/projects/{pid}/threads", json=thread))
    return export(pid, user["id"], tmp_path_factory.mktemp("archives"))


def _projects_of(user_id) -> int:
    with db.connection() as conn:
        row = conn.execute("SELECT count(*) AS n FROM projects WHERE owner_id = %s", (user_id,)).fetchone()
    return row["n"]


@pytest.mark.parametrize("case", sorted(CASES))
def test_a_malformed_or_hostile_archive_is_refused_before_anything_is_written(app, live_text, base, tmp_path,
                                                                              case):
    name, data, edit = CASES[case]
    crafted = _craft(base, tmp_path / "crafted.zip", name, data, edit)
    _client, importer = signed_in(app)
    with pytest.raises(Refused) as refused:
        import_(crafted, importer["id"], admin=True)
    assert refused.value.problems and _projects_of(importer["id"]) == 0


def test_an_archive_the_data_disk_has_no_room_for_is_refused(app, live_text, base, monkeypatch):
    from sqa_papers.projects.archive import reading

    monkeypatch.setattr(reading, "KEEP_FREE", 1 << 60)  # as if the disk were all but full
    _client, importer = signed_in(app)
    with pytest.raises(Refused, match="free disk space"):
        import_(base, importer["id"], admin=True)
    assert _projects_of(importer["id"]) == 0


def test_a_file_that_is_no_zip_is_refused(app, tmp_path):
    path = tmp_path / "no.zip"
    path.write_bytes(b"%PDF-1.7 not a zip")
    _client, importer = signed_in(app)
    with pytest.raises(Refused, match="not a zip"):
        import_(path, importer["id"])
