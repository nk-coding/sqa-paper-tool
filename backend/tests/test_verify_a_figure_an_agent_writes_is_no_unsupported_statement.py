"""Guard: floats are not statements. When an agent writes a figure or table, its body (placement
options, ``\\centering``, ``\\includegraphics``, ``\\label``, tabular cells) never becomes a written
statement; a caption only when it cites (a caption without a cite describes the float, it is no
statement about the literature). Statements recorded before this rule are not listed as unsupported,
and recording the same write again adds no duplicate."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import anchored, latex, link_check, statements
from sqa_papers.writing.project import Who

FIGURE = ("\\begin{figure}[t]\n  \\centering\n  \\includegraphics[width=\\linewidth]{figures/map.pdf}\n"
          "  \\caption{Map of the related work: prior work on generators and bug reproduction.}\n"
          "  \\label{fig:map}\n\\end{figure}\n")
CITED = "Coverage that earlier studies of test generators reported for their tools~\\cite{k2}."
TABLE = ("\\begin{table}[t]\n  \\caption{" + CITED + "}\n  \\begin{tabular}{ll}\n"
         "  Tool & Coverage reached by the prior work tools \\\\\n  \\end{tabular}\n\\end{table}\n")
PROSE = "Prior work has shown that generated tests reach high coverage on small projects."


def _places(text: str) -> list[str]:
    parts = latex.float_parts(text)
    return [latex.float_place(parts, text.index(q), text.index(q) + len(q))
            for q in ("\\centering", "Map of the related work", "Tool & Coverage", CITED, PROSE)]


def test_float_bodies_captions_and_prose_are_told_apart():
    text = PROSE + "\n" + FIGURE + TABLE + "% \\begin{figure} in a comment\n" + PROSE + "\n"
    assert _places(text) == ["body", "caption", "body", "caption", "text"]
    assert latex.float_place(latex.float_parts(text), text.rindex(PROSE), len(text)) == "text"


def _statements(pid: str) -> list[str]:
    with db.connection() as conn:
        rows = conn.execute("SELECT a.quote FROM written_statements w JOIN anchors a ON a.id = w.anchor_id "
                            "WHERE w.project_id = %s", (pid,)).fetchall()
    return sorted(r["quote"] for r in rows)


def test_an_agents_figure_records_only_prose_and_citing_captions(app, fakes):
    s = setup_project(app, fakes)
    edited = tool(s["token"], "edit_project_file", path="main.tex", find="We build a new tool.",
                  replace=PROSE + "\n" + FIGURE + TABLE + "We build a new tool.")
    assert edited.status_code == 200, edited.text
    assert _statements(s["pid"]) == sorted([PROSE, CITED])
    link_check.check_project(s["pid"], background=False)
    open_ = tool(s["token"], "list_claim_reviews", filter="unsupported").json()["items"]
    listed = [i["sentence"] for i in open_ if i["type"] == "statement"]
    assert "\\centering" not in "".join(listed) and "Map of the related work" not in "".join(listed)

    who = Who(project_id=s["pid"], role="owner", user_id=str(s["owner"]["id"]), token_id=s["token_id"],
              origin="token")
    with db.connection() as conn:  # the same write once more: nothing new
        text = statements.P.read_text(conn, s["fid"])
        assert statements.record(conn, who, s["fid"], [(text.index(PROSE), text.index("We build"))]) == 0
    assert _statements(s["pid"]) == sorted([PROSE, CITED])


def test_a_float_statement_recorded_before_the_rule_is_not_listed(app, fakes):
    s = setup_project(app, fakes)
    tool(s["token"], "edit_project_file", path="main.tex", find="We build a new tool.",
         replace=FIGURE + "We build a new tool.")
    with db.connection() as conn:  # what the old detector stored: options, includegraphics, caption
        text = statements.P.read_text(conn, s["fid"])
        start = text.index("[t]")
        aid = anchored.create(conn, s["pid"], s["fid"], start, text.index("\\label"))
        conn.execute("INSERT INTO written_statements (project_id, anchor_id, written_via, state, reason) "
                     "VALUES (%s, %s, 'token', 'literature', 'heuristic')", (s["pid"], aid))
        assert not [u for u in statements.unsupported(conn, s["pid"]) if "\\centering" in u["sentence"]]
