"""Guard: ``POST /api/projects/{id}/spellcheck`` checks the words the editor sends against a server-side
Hunspell dictionary (members and share-link guests with at least the viewer role), returns the
misspelled ones with at most five suggestions, accepts at most 2000 words of at most 64 characters,
answers 503 when no dictionary is installed, and honours the project dictionary
``settings.spell_words`` that editors (not viewers) extend with ``POST …/spellcheck/words``."""
# ruff: noqa: F811

from pathlib import Path

from db_fixtures import app, override, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from test_projects_support import live_text, owner_with_project, share_link  # noqa: F401

from sqa_papers.writing import spelling

FIXTURE_DICTS = Path(__file__).parent / "fixtures" / "hunspell"  # tiny en_US: the model receive parameter/S …


def _fresh_engine() -> None:
    spelling._dicts.clear()
    spelling._known.clear()
    spelling._suggested.clear()


def test_viewers_get_misspelled_words_with_suggestions(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    guest = TestClient(app, headers={"X-Share-Token": share_link(owner, pid, "viewer")["token"],
                                     "X-Guest-Name": "Gast"})
    url = f"/api/projects/{pid}/spellcheck"
    words = ["The", "model", "paramter", "parameters", "recieve", "paramter"]
    _fresh_engine()
    with override(spell_dict_dirs=(FIXTURE_DICTS,)):
        resp = guest.post(url, json={"lang": "en", "words": words})
        assert resp.status_code == 200, resp.text
        misspelled = resp.json()["misspelled"]
        assert [m["word"] for m in misspelled] == ["paramter", "recieve"]
        assert misspelled[0]["suggestions"] == ["parameter"]
        assert all(len(m["suggestions"]) <= spelling.MAX_SUGGESTIONS for m in misspelled)
        # Cached: a second ask without suggestion search still carries them.
        again = guest.post(url, json={"lang": "en", "words": ["recieve"], "suggest": False})
        assert again.json()["misspelled"] == [{"word": "recieve", "suggestions": ["receive"]}]
    stranger, _ = signed_in(app)
    assert stranger.post(url, json={"lang": "en", "words": ["x"]}).status_code == 404
    assert TestClient(app).post(url, json={"lang": "en", "words": []}).status_code == 401


def test_requests_are_capped_and_a_missing_dictionary_is_a_503(app, live_text):
    owner, _, project = owner_with_project(app)
    url = f"/api/projects/{project['id']}/spellcheck"
    _fresh_engine()
    with override(spell_dict_dirs=(FIXTURE_DICTS,)):
        assert owner.post(url, json={"lang": "en", "words": ["a"] * 2001}).status_code == 422
        assert owner.post(url, json={"lang": "en", "words": ["a" * 65]}).status_code == 422
        assert owner.post(url, json={"lang": "fr", "words": ["a"]}).status_code == 422
        assert owner.post(url, json={"lang": "en", "words": ["the"] * 2000}).status_code == 200
    with override(spell_dict_dirs=(FIXTURE_DICTS / "missing",)):
        resp = owner.post(url, json={"lang": "de", "words": ["Haus"]})
        assert resp.status_code == 503
        assert resp.json()["code"] == "spellcheck_unavailable"
    _fresh_engine()


def test_editors_extend_the_project_dictionary(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    reader, row = signed_in(app)
    owner.put(f"/api/projects/{pid}/members/{row['id']}", json={"role": "viewer"})
    _fresh_engine()
    with override(spell_dict_dirs=(FIXTURE_DICTS,)):
        words = owner.post(f"/api/projects/{pid}/spellcheck/words", json={"word": "Transformer"}).json()
        assert words == {"spell_words": ["Transformer"]}
        twice = owner.post(f"/api/projects/{pid}/spellcheck/words", json={"word": "Transformer"}).json()
        assert twice == {"spell_words": ["Transformer"]}
        assert reader.post(f"/api/projects/{pid}/spellcheck/words", json={"word": "x"}).status_code == 403
        check = {"lang": "en", "words": ["Transformer", "Trnsfrmr"]}
        resp = reader.post(f"/api/projects/{pid}/spellcheck", json=check)
        assert [m["word"] for m in resp.json()["misspelled"]] == ["Trnsfrmr"]
    settings = owner.get(f"/api/projects/{pid}").json()["settings"]
    assert settings["spell_words"] == ["Transformer"]
    url = f"/api/projects/{pid}"
    assert owner.patch(url, json={"settings": {"spell_words": ["x" * 65]}}).status_code == 422
    assert owner.patch(url, json={"settings": {"spell_words": "x"}}).status_code == 422
    big = [f"word{i}" for i in range(1000)]  # larger than the 4 KB of the other settings
    assert owner.patch(url, json={"settings": {"spell_words": big}}).json()["settings"]["spell_words"] == big
