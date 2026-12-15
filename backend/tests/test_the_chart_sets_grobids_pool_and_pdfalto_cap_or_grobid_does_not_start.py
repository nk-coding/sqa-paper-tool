"""Guard (docs/develop/deployment.md, "GROBID"): the chart sets GROBID's engine pool (``grobid.concurrency``)
and pdfalto's per-PDF memory cap (``grobid.pdfaltoMemoryLimitMb``) in the image's grobid.yaml, which reads
neither from the environment, and the start command refuses to run when that file has no such line (an image
whose config moved), instead of running with the image defaults. The memory defaults hold what was measured
on 0.9.1-crf (~3.1 GiB idle, ~4.1 GiB for one paper) plus pdfalto's cap. Read from the chart's files; CI
also renders it (scripts/check-chart.sh)."""

from __future__ import annotations

from pathlib import Path

import yaml

CHART = Path(__file__).resolve().parents[2] / "infra" / "helm" / "sqa-paper-tool"
TEMPLATE = (CHART / "templates" / "grobid.yaml").read_text()
GROBID = yaml.safe_load((CHART / "values.yaml").read_text())["grobid"]


def _gib(quantity: str) -> float:
    assert quantity.endswith("Gi"), quantity
    return float(quantity[:-2])


def test_both_values_reach_grobid_yaml_through_the_start_command():
    assert isinstance(GROBID["concurrency"], int) and GROBID["concurrency"] >= 1
    assert isinstance(GROBID["pdfaltoMemoryLimitMb"], int)
    assert "value: {{ .Values.grobid.concurrency | int | quote }}" in TEMPLATE
    assert "value: {{ .Values.grobid.pdfaltoMemoryLimitMb | int | quote }}" in TEMPLATE
    assert 'command: ["/tini", "-s", "--", "sh", "-c"]' in TEMPLATE  # the image's own init stays
    script = TEMPLATE[TEMPLATE.index("set -eu"):TEMPLATE.index("exec ./grobid-service/bin/grobid-service")]
    assert "s/^(  concurrency:) [0-9]+" in script and "s/^(      memoryLimitMb:) [0-9]+" in script
    assert 'grep -qx "  concurrency: ${GROBID_CONCURRENCY}"' in script
    assert 'grep -qx "      memoryLimitMb: ${GROBID_PDFALTO_MEMORY_MB}"' in script
    assert "exit 1" in script, "a grobid.yaml without the lines must not start with the image defaults"


def test_the_memory_defaults_hold_one_paper_and_pdfaltos_cap():
    limit, request = (_gib(GROBID["resources"][k]["memory"]) for k in ("limits", "requests"))
    assert request >= 4, "below what the CRF image holds at rest plus one paper"
    assert limit >= 4.1 + GROBID["pdfaltoMemoryLimitMb"] / 1024 - 0.5, "pdfalto's cap must fit beside GROBID"
    assert GROBID["pdfaltoMemoryLimitMb"] < 6096, "the image default is above the container limit"
