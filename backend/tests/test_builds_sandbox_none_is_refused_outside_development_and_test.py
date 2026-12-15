"""Guards for ADR 4 "Scope": ``COMPILER_SANDBOX=none`` (TeX without any namespace) runs only when
``APP_ENV`` is ``development`` or ``test``. Anywhere else (``production``, the default, or unset) the
mode is ``unavailable``: /health answers 503 with the reason and every job is refused, as when bwrap
cannot run. A working bwrap logs at start-up that it is for trusted users only, and the compose
files say so; the development compose file sets ``APP_ENV=development`` for its ``none`` default,
and the Helm chart (the multi-user deployment) refuses to render ``none`` (scripts/check-chart.sh)."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "compiler"))

from sqa_compiler import config, sandbox, server  # noqa: E402
from test_builds_compile_service_fails_closed_without_a_sandbox import _request  # noqa: E402


@pytest.mark.parametrize("app_env", [None, "production", "staging", ""])
def test_none_outside_development_and_test_disables_compiling(tmp_path, monkeypatch, app_env):
    monkeypatch.setenv("COMPILER_WORK_ROOT", str(tmp_path))
    if app_env is None:
        monkeypatch.delenv("APP_ENV", raising=False)
    else:
        monkeypatch.setenv("APP_ENV", app_env)
    box = sandbox.probe("none", tmp_path)
    assert box.mode == sandbox.UNAVAILABLE and "APP_ENV" in box.reason
    svc = server.Service(config.load(), box)
    status, body = svc.health()
    assert status == 503 and body["ok"] is False and body["detail"] == box.reason
    with pytest.raises(server.Refused) as err:
        svc.run("p1", "compile", _request())
    assert err.value.status == 503 and "development or test" in err.value.detail


@pytest.mark.parametrize("app_env", ["development", "test", "Development"])
def test_none_runs_in_development_and_test(tmp_path, monkeypatch, app_env):
    monkeypatch.setenv("APP_ENV", app_env)
    assert sandbox.probe("none", tmp_path).mode == "none"


def test_a_working_bwrap_logs_that_it_is_for_trusted_users_only(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(sandbox, "_try_mode", lambda mode, scratch: True)
    with caplog.at_level(logging.WARNING, logger="sqa_compiler.sandbox"):
        assert sandbox.probe("bwrap", tmp_path).mode == "bwrap"
    assert any("TRUSTED USERS ONLY" in r.getMessage() for r in caplog.records)


def test_the_compose_files_say_trusted_users_only_and_set_app_env_for_none():
    prod = (ROOT / "infra" / "docker-compose.yaml").read_text()
    dev = (ROOT / "infra" / "docker-compose.dev.yaml").read_text()
    assert "TRUSTED USERS ONLY" in prod
    assert "APP_ENV: ${APP_ENV:-production}" in prod
    assert "COMPILER_SANDBOX: ${COMPILER_SANDBOX:-bwrap}" in prod
    assert "COMPILER_SANDBOX: ${COMPILER_SANDBOX:-none}" in dev and "APP_ENV: development" in dev
