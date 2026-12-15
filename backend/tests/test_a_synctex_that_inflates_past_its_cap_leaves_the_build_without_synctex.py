"""Guard (open item of the security review): the compile service gunzips a build's SyncTeX output with
a hard cap (``outputs.MAX_SYNCTEX_INFLATED``); past it the build simply has no SyncTeX, it does not
fail and nothing larger than the cap is ever inflated into memory."""

from __future__ import annotations

import gzip
import inspect
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "compiler"))

from sqa_compiler import jobs, outputs  # noqa: E402


def test_a_synctex_over_the_cap_is_refused_as_a_value_error(monkeypatch):
    monkeypatch.setattr(outputs, "MAX_SYNCTEX_INFLATED", 64 * 1024)
    bomb = gzip.compress(b"\0" * (1024 * 1024))
    assert len(bomb) < 64 * 1024, "small on disk, large inflated"
    with pytest.raises(ValueError):
        outputs.rewrite_synctex(bomb, ["/work"])
    fine = gzip.compress(b"SyncTeX Version:1\nInput:1:/work/main.tex\n")
    assert b"Input:1:main.tex" in gzip.decompress(outputs.rewrite_synctex(fine, ["/work"]))


def test_the_cap_is_a_documented_constant_and_the_build_treats_over_cap_as_no_synctex():
    assert 16 * 2**20 <= outputs.MAX_SYNCTEX_INFLATED <= 512 * 2**20
    assert issubclass(outputs.SynctexTooLarge, ValueError)
    collect = inspect.getsource(jobs._collect)
    assert "rewrite_synctex" in collect and "ValueError" in collect, "over cap = no SyncTeX, not an error"
