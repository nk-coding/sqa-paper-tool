"""Guard: nobody signs off the ungrouped claims, so the report's *Ungrouped* part has no sign-off line
(Markdown, LaTeX, HTML) and its ``signoff`` is null; a group's part keeps its line."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from groups_support import assign, make_group, two_claims
from writing_fakes import fakes  # noqa: F401

MARKS = {"md": ("## Ungrouped", "**Sign-off:**"), "tex": ("\\subsection*{Ungrouped}", "\\textbf{Sign-off:}"),
         "html": ("<h2>Ungrouped</h2>", "<strong>Sign-off:</strong>")}


def test_only_the_groups_parts_say_whether_they_are_signed_off(app, fakes):
    s = two_claims(app, fakes)
    assign(s, make_group(s, "RQ1"), s["a"])  # b stays ungrouped
    for fmt, (ungrouped, signoff) in MARKS.items():
        out = s["member"].get(f"{s['groups']}/report", params={"format": fmt})
        assert out.status_code == 200, out.text
        grouped_part, ungrouped_part = out.text.split(ungrouped)
        assert signoff in grouped_part and "Not signed off" in grouped_part, fmt
        assert signoff not in ungrouped_part and "signed off" not in ungrouped_part.lower(), fmt
