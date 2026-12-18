"""Guard (ADR 6 §8): mail and Rocket.Chat ship switched off, and their credentials (SMTP login, the bot's
token) sit in a Secret of their own that only the worker container mounts: the API never sends. Read from
the chart's files; CI also renders it (scripts/check-chart.sh checks the rendered containers)."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

CHART = Path(__file__).resolve().parents[2] / "infra" / "helm" / "sqa-paper-tool"
VALUES = yaml.safe_load((CHART / "values.yaml").read_text())["notifications"]
HELPERS = (CHART / "templates" / "_helpers.tpl").read_text()
CREDENTIALS = ("SMTP_USERNAME", "SMTP_PASSWORD", "ROCKETCHAT_BOT_USER_ID", "ROCKETCHAT_BOT_TOKEN")


def _define(name: str) -> str:
    pattern = r'\{\{- define "' + re.escape(name) + r'" -\}\}(.*?)\{\{- end -\}\}\n\n'
    return re.search(pattern, HELPERS, re.S).group(1)


def test_both_channels_ship_switched_off():
    assert VALUES["mail"]["enabled"] is False and VALUES["rocketchat"]["enabled"] is False
    assert VALUES["egress"]["enabled"] is False


def test_only_the_worker_container_mounts_the_notification_secret():
    templates = (CHART / "templates").iterdir()
    users = [p.name for p in templates if 'include "papers.notifySecretName"' in p.read_text()]
    assert sorted(users) == ["NOTES.txt", "_helpers.tpl", "notify-secret.yaml"]
    assert 'include "papers.notifySecretName"' in _define("papers.workerContainer")
    assert "notifySecretName" not in _define("papers.envFrom")
    secret = (CHART / "templates" / "notify-secret.yaml").read_text()
    assert all(key in secret for key in CREDENTIALS)
    for template in ("secret.yaml", "configmap.yaml"):
        text = (CHART / "templates" / template).read_text()
        assert not any(key in text for key in CREDENTIALS), template
