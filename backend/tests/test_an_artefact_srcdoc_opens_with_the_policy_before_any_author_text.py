"""Guard (ADR 2 §9 "No network"): the ``srcdoc`` of an HTML artefact starts with our own doctype and the
no-network policy at offset 0, whatever the page starts with, and the page follows unchanged. Nothing of
the author's text decides where the policy goes: HTML ends a comment at ``<!-->`` and ``--!>``, so a page
that seems to open with a comment can run a script before a policy placed "after the comments"."""

import pytest

from sqa_papers.sources import artefacts

PREFIX = "<!DOCTYPE html>" + artefacts.CSP_META
PAGES = [
    "",
    "<p>no doctype</p>",
    "<!DOCTYPE html><html><body>x</body></html>",
    "  \n<!-- a comment -->\n<!doctype html><p>x</p>",
    "<!--><script>fetch('//x')</script>--><!doctype html><p>hi</p>",
    "<!----!><script>fetch('//x')</script>--><!doctype html>",
    "<!-- a --!><script>fetch('//x')</script>--><!doctype html>",
    "<!---->" * 40 + "<p>x</p>",
    "<script>fetch('//x')</script><!doctype html>",
    '<meta http-equiv="Content-Security-Policy" content="default-src *"><p>x</p>',
    "﻿<!doctype html><p>bom</p>",
]


@pytest.mark.parametrize("page", PAGES)
def test_the_policy_comes_first_and_the_page_follows_unchanged(page):
    out = artefacts.srcdoc(page)
    assert out.startswith(PREFIX)
    assert out[len(PREFIX):] == page


def test_the_prefix_carries_exactly_the_adr_policy():
    assert artefacts.SRCDOC_PREFIX == PREFIX
    assert f'content="{artefacts.FRAME_CSP}"' in PREFIX and "connect-src 'none'" in PREFIX
