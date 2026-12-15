"""Guard: production refuses to start with an empty or default ``SECRET_PEPPER`` (password and token
hashes and the OIDC state-cookie key would be computable), and the interactive API docs
(``/api/docs``, ``/api/openapi.json``, ReDoc) exist only with ``APP_ENV=development``."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from sqa_papers import config
from sqa_papers.api import app as app_module

DOC_PATHS = ("/api/docs", "/api/openapi.json", "/api/redoc")


@pytest.mark.parametrize("pepper", ["", "   ", config.DEFAULT_PEPPER])
def test_production_refuses_an_empty_or_default_pepper(pepper):
    s = replace(config.settings, app_env="production", secret_pepper=pepper)
    assert config.secret_problems(s) == ["SECRET_PEPPER must be set to a long random value with "
                                         "APP_ENV=production"]


def test_development_and_test_accept_the_default_pepper_and_production_a_real_one():
    for env in ("development", "test"):
        assert config.secret_problems(replace(config.settings, app_env=env, secret_pepper="")) == []
    real = replace(config.settings, app_env="production", secret_pepper="x" * 48)
    assert config.secret_problems(real) == []


def test_check_settings_refuses_the_default_pepper_in_production(monkeypatch):
    s = replace(config.settings, app_env="production", secret_pepper=config.DEFAULT_PEPPER,
                public_base_url="https://papers.example", allow_insecure_http=False)
    monkeypatch.setattr(config, "settings", s)
    with pytest.raises(RuntimeError, match="SECRET_PEPPER"):
        app_module.check_settings()


def _doc_statuses(monkeypatch, env: str) -> list[int]:
    monkeypatch.setattr(config, "settings", replace(config.settings, app_env=env))
    monkeypatch.setattr(app_module, "check_settings", lambda: None)
    client = TestClient(app_module.create_app(with_mcp=False))
    return [client.get(path).status_code for path in DOC_PATHS]


def test_the_api_docs_are_off_outside_development(monkeypatch):
    assert _doc_statuses(monkeypatch, "production") == [404, 404, 404]
    assert _doc_statuses(monkeypatch, "test") == [404, 404, 404]


def test_the_api_docs_are_on_in_development(monkeypatch):
    assert _doc_statuses(monkeypatch, "development")[:2] == [200, 200]
