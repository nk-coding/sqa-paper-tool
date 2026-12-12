"""Guard: ``PATCH /api/projects/{id}`` merges ``settings`` key by key (a null removes a key), so the
auto-compile switch and the spell-check language of different browsers never overwrite each other;
the known keys are typed (``auto_compile`` boolean, ``spell_lang`` off|en|de)."""
# ruff: noqa: F811

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from test_projects_support import live_text, owner_with_project  # noqa: F401


def test_settings_merge_and_known_keys_are_checked(app, live_text):
    owner, _, project = owner_with_project(app)
    url = f"/api/projects/{project['id']}"
    first = owner.patch(url, json={"settings": {"auto_compile": True}}).json()["settings"]
    assert first == {"auto_compile": True}
    merged = owner.patch(url, json={"settings": {"spell_lang": "de"}}).json()["settings"]
    assert merged == {"auto_compile": True, "spell_lang": "de"}
    removed = owner.patch(url, json={"settings": {"auto_compile": None}}).json()["settings"]
    assert removed == {"spell_lang": "de"}
    assert owner.patch(url, json={"settings": {"spell_lang": "fr"}}).status_code == 422
    assert owner.patch(url, json={"settings": {"auto_compile": "yes"}}).status_code == 422
    assert owner.patch(url, json={"settings": {"x": "y" * 5000}}).status_code == 422


def test_viewers_cannot_change_settings(app, live_text):
    owner, _, project = owner_with_project(app)
    reader, row = signed_in(app)
    owner.put(f"/api/projects/{project['id']}/members/{row['id']}", json={"role": "viewer"})
    denied = reader.patch(f"/api/projects/{project['id']}", json={"settings": {"auto_compile": True}})
    assert denied.status_code == 403
