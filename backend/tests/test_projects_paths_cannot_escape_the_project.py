"""Guards: no path (typed, uploaded, renamed or inside a zip) can leave the project tree."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

import io
import zipfile

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from test_projects_support import files_by_path, live_text, owner_with_project  # noqa: F401

from sqa_papers.projects import paths, zipio
from sqa_papers.projects.errors import Invalid

BAD = ["../x.tex", "a/../../x.tex", "/etc/passwd", "a\\b.tex", "C:/x.tex", "a//b.tex", "./a.tex",
       "a/./b.tex", ".git/config", "a/.git/hooks/x", "", "   ", "a\x00b", "x" * 600]


@pytest.mark.parametrize("raw", BAD)
def test_bad_paths_are_rejected(raw):
    with pytest.raises(Invalid):
        paths.normalise(raw)


def test_good_paths_are_kept():
    assert paths.normalise("sections/intro.tex") == "sections/intro.tex"
    assert paths.normalise("figures/") == "figures"
    assert paths.parents("a/b/c.tex") == ["a", "a/b"]


def _zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


@pytest.mark.parametrize("name", ["../evil.tex", "/abs.tex", "a\\b.tex", "ok/../../evil.tex"])
def test_a_zip_with_an_escaping_name_is_rejected_whole(name):
    with pytest.raises(Invalid):
        zipio.unpack(_zip({"main.tex": b"ok", name: b"evil"}))


def test_a_zip_with_a_single_top_folder_is_unwrapped():
    out = dict(zipio.unpack(_zip({"repo/main.tex": b"a", "repo/fig/x.png": b"b", "__MACOSX/._x": b""})))
    assert out == {"main.tex": b"a", "fig/x.png": b"b"}


def test_zip_limits_are_enforced(monkeypatch):
    monkeypatch.setattr(zipio, "MAX_ENTRIES", 2)
    with pytest.raises(Exception, match="entries"):
        zipio.unpack(_zip({"a.tex": b"a", "b.tex": b"b", "c.tex": b"c"}))


def test_the_api_rejects_escaping_paths_and_writes_nothing(app, live_text):
    client, _, project = owner_with_project(app, template="empty")
    pid = project["id"]
    for bad in ("../x.tex", "/x.tex", "a\\x.tex"):
        assert client.post(f"/api/projects/{pid}/files", json={"path": bad}).status_code == 422
    evil = _zip({"main.tex": b"x", "../../evil.tex": b"evil"})
    resp = client.post(f"/api/projects/{pid}/files/upload", files={"file": ("p.zip", evil)},
                       data={"path": ""})
    assert resp.status_code == 422
    assert files_by_path(client, pid) == {}


def test_renames_cannot_escape_either(app, live_text):
    client, _, project = owner_with_project(app)
    pid = project["id"]
    main = files_by_path(client, pid)["main.tex"]
    for bad in ("../main.tex", "/main.tex", "sections/../../main.tex"):
        assert client.patch(f"/api/projects/{pid}/files/{main['id']}", json={"path": bad}).status_code == 422


def test_an_unsafe_main_file_name_is_refused_on_update():
    import pytest

    from sqa_papers.projects.errors import Invalid
    from sqa_papers.projects.registry import _check_patch

    with pytest.raises(Invalid):
        _check_patch({"main_path": "sections/x;touch y.tex"})
    assert _check_patch({"main_path": "paper main.tex"})["main_path"] == "paper main.tex"
