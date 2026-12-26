"""Guard: a source's name is short and ends in its extension (it decides kind, format and highlighting);
where the file is from is its ``detail``, shown behind the name in brackets. Uploads that still send both
in one string are taken apart, and the names stored before (or arriving in an older project archive) are
split by the same rule, with keys and kinds untouched, so written addresses keep working."""
# ruff: noqa: F811

import base64
import importlib

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from sources_support import setup, tool, upload
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.projects.archive.hooks import HOOKS
from sqa_papers.sources import model, names

STEP = importlib.import_module("sqa_papers.migrations.042_source_names_give_up_their_brackets")
OLD = "AppConfig.kt (shop@e581935 ∕ platform ∕ backend)"


def _tool(s: dict, name: str, **args) -> dict:
    resp = tool(s["token"], name, **args)
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.parametrize(("given", "name", "detail"), [
    (OLD, "AppConfig.kt", "shop@e581935/platform/backend"),
    ("eval.py (repo/code)", "eval.py", "repo/code"),
    ("a.kt (fork (old))", "a.kt", "fork (old)"),
    ("run (1).py (repo)", "run (1).py", "repo"),
    ("survey (thesis ∕ data).csv", "survey.csv", "thesis/data"),
    ("plot (1).png", "plot (1).png", ""),
    ("(draft).md", "(draft).md", ""),
    ("eval.py", "eval.py", ""),
    ("odd).py)", "odd).py)", ""),
])
def test_brackets_at_the_end_of_a_name_are_its_detail(given, name, detail):
    assert names.split(given) == (name, detail)


def test_an_upload_takes_the_detail_as_a_field_or_from_the_brackets(app, fakes):
    s = setup(app, fakes)
    first = upload(s["member"], s["pid"], "val x = 1\n", name=OLD).json()
    assert (first["name"], first["detail"]) == ("AppConfig.kt", "shop@e581935/platform/backend")
    assert (first["key"], first["kind"], first["format"]) == ("appconfig-kt", "code", "kotlin")
    data = upload(s["member"], s["pid"], '{"a": 1}', name="package.json (shop ∕ app)").json()
    assert (data["kind"], data["format"], data["detail"]) == ("data", "json", "shop/app")

    content = base64.b64encode(b"val x = 2\n").decode()
    made = _tool(s, "upload_source", filename="AppConfig.kt", content_base64=content, detail="shop/other")
    assert (made["source"]["key"], made["source"]["detail"]) == ("appconfig-kt-2", "shop/other")
    moved = _tool(s, "upload_source", filename="AppConfig.kt", content_base64=content, key="appconfig-kt-2",
                 detail="shop/moved")["source"]
    assert (moved["detail"], moved["new_version"]) == ("shop/moved", False)
    kept = _tool(s, "upload_source", filename="AppConfig.kt", content_base64=content, key="appconfig-kt-2")
    assert kept["source"]["detail"] == "shop/moved"


def test_stored_names_are_split_once_and_keep_their_key_and_kind(app, fakes):
    s = setup(app, fakes)
    row = upload(s["member"], s["pid"], '{"a": 1}\n', name="notes.txt.py").json()
    note = s["member"].post(f"/api/projects/{s['pid']}/sources/notes",
                            json={"text": "x\n", "name": "Plan (draft)"}).json()
    with db.connection() as conn:
        conn.execute("UPDATE sources SET name = 'package.json (shop ∕ app)', format = 'plaintext' "
                     "WHERE id = %s", (row["id"],))
        STEP.run(conn)
        STEP.run(conn)
        after = model.get(conn, s["pid"], row["key"])
        assert model.get(conn, s["pid"], note["key"])["name"] == "Plan (draft)"
    assert (after["name"], after["detail"]) == ("package.json", "shop/app")
    assert (after["kind"], after["format"]) == ("code", "json")
    assert str(after["head_version_id"]) == row["head"]["id"]


def test_an_older_archive_has_its_names_split_on_import():
    old = {"origin": "upload", "kind": "code", "format": "plaintext", "name": OLD}
    assert HOOKS["sources"](old, None) == {**old, "name": "AppConfig.kt", "format": "kotlin",
                                           "detail": "shop@e581935/platform/backend"}
    new = {**old, "name": "LICENSE (MIT)", "detail": ""}
    assert HOOKS["sources"](new, None) == new
