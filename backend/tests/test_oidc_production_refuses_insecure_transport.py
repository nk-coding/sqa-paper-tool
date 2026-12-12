"""Guard (llm-proxy ADR-0025): production refuses HTTP issuer/redirect/base URLs, the insecure switch
and non-Secure cookies; HTTP needs APP_ENV development|test plus ALLOW_INSECURE_HTTP=true. OIDC
mode refuses to start without issuer, client id and secret."""

import pytest

from sqa_papers import config
from sqa_papers.api.app import create_app

HTTPS_OIDC = {"AUTH_MODE": "oidc", "OIDC_ISSUER": "https://keycloak.example/realms/sqa",
              "OIDC_CLIENT_ID": "sqa-paper-tool", "OIDC_CLIENT_SECRET": "s",
              "PUBLIC_BASE_URL": "https://papers.example.org"}


@pytest.fixture
def env(monkeypatch):
    for name in ("APP_ENV", "ALLOW_INSECURE_HTTP", "COOKIE_SECURE", "OIDC_REDIRECT_URI", "OIDC_SCOPES",
                 "EMERGENCY_LOCAL_ADMIN"):
        monkeypatch.delenv(name, raising=False)

    def apply(**values):
        for k, v in values.items():
            monkeypatch.setenv(k, v)
        return config.load_settings()

    return apply


def _problems(s) -> str:
    return " | ".join(config.transport_problems(s))


def test_production_with_https_everywhere_is_accepted_and_forces_secure_cookies(env):
    s = env(**HTTPS_OIDC)
    assert s.app_env == "production" and s.cookie_secure is True
    assert s.oidc_redirect_uri == "https://papers.example.org/api/auth/oidc/callback"
    assert config.transport_problems(s) == []


def test_production_refuses_an_http_issuer_and_redirect(env):
    s = env(**{**HTTPS_OIDC, "OIDC_ISSUER": "http://10.0.0.5/realms/sqa",
               "OIDC_REDIRECT_URI": "http://10.0.0.6/api/auth/oidc/callback"})
    assert "OIDC_ISSUER needs https" in _problems(s) and "OIDC_REDIRECT_URI needs https" in _problems(s)


def test_production_refuses_an_http_public_url(env):
    assert "PUBLIC_BASE_URL needs https" in _problems(env(**{**HTTPS_OIDC, "PUBLIC_BASE_URL": "http://10.0.0.6"}))


def test_production_refuses_the_insecure_switch_and_insecure_cookies(env):
    s = env(**HTTPS_OIDC, ALLOW_INSECURE_HTTP="true", COOKIE_SECURE="false")
    assert s.cookie_secure is True
    assert "ALLOW_INSECURE_HTTP=true is refused" in _problems(s)
    assert "COOKIE_SECURE=false is refused" in _problems(s)


def test_development_needs_the_explicit_switch_for_http(env):
    plain = {**HTTPS_OIDC, "OIDC_ISSUER": "http://10.0.0.5/realms/sqa", "PUBLIC_BASE_URL": "http://10.0.0.6"}
    assert "needs https" in _problems(env(**plain, APP_ENV="development"))
    s = env(**plain, APP_ENV="development", ALLOW_INSECURE_HTTP="true")
    assert config.transport_problems(s) == [] and s.cookie_secure is False
    assert s.oidc_redirect_uri == "http://10.0.0.6/api/auth/oidc/callback"


def test_oidc_mode_needs_issuer_client_and_secret(env):
    s = env(AUTH_MODE="oidc", OIDC_ISSUER="", OIDC_CLIENT_ID="", OIDC_CLIENT_SECRET="",
            PUBLIC_BASE_URL="https://papers.example.org")
    for name in ("OIDC_ISSUER", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET"):
        assert f"{name} is required" in _problems(s)
    assert "AUTH_MODE must be" in _problems(env(**{**HTTPS_OIDC, "AUTH_MODE": "none"}))
    assert "APP_ENV must be" in _problems(env(**HTTPS_OIDC, APP_ENV="staging"))
    assert "OIDC_SCOPES must contain openid" in _problems(env(**HTTPS_OIDC, OIDC_SCOPES="profile"))


def test_the_app_refuses_to_start_with_unsafe_settings(env, monkeypatch):
    monkeypatch.setattr(config, "settings", env(**{**HTTPS_OIDC, "OIDC_ISSUER": "http://10.0.0.5/realms/sqa"}))
    with pytest.raises(RuntimeError, match="refusing to start"):
        create_app(with_mcp=False)
