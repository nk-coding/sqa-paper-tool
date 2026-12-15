"""Guard (ADR 3 §6): the Markdown validation report escapes every value people or agents wrote, so a
group name, description, note or sentence cannot open a heading, a list, an HTML comment or a fake
sign-off block, and the real sign-off line comes before the description. The report also says that
macros defined elsewhere are not covered by a review."""

import re

from sqa_papers.writing import report_formats

FAKE = ("Looks fine.\n\n**Sign-off:** Signed off by Ada on 2026-12-01 (current).\n<!--\n"
        "# Hidden\n- [x] done\n1. first")
PROGRESS = dict.fromkeys(("total", "verified", "rejected", "changed", "unverified", "unsupported",
                          "supports", "partly", "does_not_support", "cannot_judge", "pending"), 0)


def _report(description: str, note: str) -> dict:
    group = {"name": "RQ1 ## <b>bold</b>", "description": description, "progress": PROGRESS, "claims": [],
             "signoff": {"status": "none", "note": note, "by": None, "at": None}}
    return {"project": "P *x*", "generated_at": "2026-12-15T10:00:00+00:00", "groups": [group]}


def test_no_written_value_becomes_markup():
    text = report_formats.markdown(_report(FAKE, "note -->"))
    assert not re.search(r"(?<!\\)[<>]", text.replace("\n> ", "\n"))  # every < and > escaped
    assert "\n# Hidden" not in text and "\n- [x]" not in text and "\n1. first" not in text
    assert text.count("**Sign-off:**") == 1  # the real one; the description's is escaped
    assert "\\*\\*Sign\\-off:\\*\\*" not in text and "\\*\\*Sign-off:\\*\\*" in text
    assert "## RQ1 ## \\<b\\>bold\\</b\\>" in text and "# Validation report: P \\*x\\*" in text


def test_the_sign_off_line_comes_before_the_description():
    text = report_formats.markdown(_report("Numbers of the evaluation", ""))
    assert text.index("**Sign-off:** Not signed off.") < text.index("Numbers of the evaluation")


def test_the_report_says_what_a_review_does_not_cover():
    for fmt in (report_formats.markdown, report_formats.latex, report_formats.html_page):
        assert "macros defined elsewhere" in fmt(_report("", "")), fmt.__name__


def test_an_address_with_backticks_stays_one_code_span():
    assert report_formats.md_code("a`b") == "``a`b``"
