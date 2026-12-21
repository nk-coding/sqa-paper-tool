"""Guard (docs/develop/compile.md, "Citation labels"): a build keeps the short citation its PDF prints for
each cited key ("[10]", "[Knu84]", "Smith et al., 2020"), read from what LaTeX wrote, so that a paper shown
beside the manuscript carries it: ``GET …/cite-labels`` for the UI, ``cited_as`` on the evidence for agents.
A build from before labels were kept is built once more. The compile service reads only plain ``.aux``
files below its output folder."""
# ruff: noqa: F811

import sys
from pathlib import Path

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from reorg_agents_support import agent_client, held_paper
from test_projects_support import files_by_path, live_text, owner_with_project, share_link  # noqa: F401

from sqa_papers import db
from sqa_papers.builds import auto, cite_labels, client, service
from sqa_papers.writing import refs

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "compiler"))
from sqa_compiler import outputs  # noqa: E402

NATBIB = r"""\bibcite{knuth84}{{1}{1984}{{Knuth}}{{}}}
\bibcite{mueller21}{{2}{2021}{{M{\"u}ller and Li}}{{}}}
\bibcite{smith20}{{3}{2020}{{Smith et~al.}}{{Smith, Jones, and Kay}}}
"""
ENTRY = r"""    \entry{%s}{article}{%s}{}
      \name{author}{1}{}{%%
        {{hash=1}{%%
           family={%s},
           given={A}}}%%
      }
      %s\field{year}{%s}
    \endentry
"""


def _bbl(*entries) -> str:
    return "\\refsection{0}\n  \\datalist[entry]{nty/global}\n" + "".join(ENTRY % e for e in entries) \
        + "  \\enddatalist\n"


@pytest.mark.parametrize("aux, text, labels", [
    (r"\bibcite{a}{10}" + "\n" + r"\bibcite{b}{Knu84}", "", {"a": "[10]", "b": "[Knu84]"}),
    (NATBIB, "A [1]. B [3, 2]. References [1] Knuth. [2] Mu\u0308ller. [3] Smith.",
     {"knuth84": "[1]", "mueller21": "[2]", "smith20": "[3]"}),
    (NATBIB, "A Knuth [1984]. B Smith et al. [2020], M\u00a8uller and Li [2021]. References Donald Knuth.",
     {"knuth84": "Knuth, 1984", "mueller21": "Müller and Li, 2021", "smith20": "Smith et al., 2020"}),
])
def test_the_aux_gives_the_label_and_the_pdf_says_which_form_natbib_prints(aux, text, labels):
    assert cite_labels.resolve(cite_labels.from_aux(aux), text) == labels


def test_biblatex_entries_are_numbered_in_the_lists_order_or_named_as_the_pdf_does():
    bbl = _bbl(("b", "", "Knuth", "", "1984"), ("data", "skipbib=true,skiplab=true", "X", "", "1999"),
               ("a", "", "Smith", "", "2020"))
    found = cite_labels.from_bbl(bbl)
    assert cite_labels.resolve(found, "See [2]. [1] Knuth. [2] Smith.") == {"b": "[1]", "a": "[2]"}
    assert cite_labels.resolve(found, "As Smith 2020 says.") == {"b": "Knuth, 1984", "a": "Smith, 2020"}
    alpha = _bbl(("b", "", "Knuth", "\\field{labelalpha}{Knu84}\\field{extraalpha}{2}", "1984"))
    assert cite_labels.resolve(cite_labels.from_bbl(alpha), "") == {"b": "[Knu84b]"}


def test_unreadable_outputs_give_no_labels_and_lose_no_build():
    assert cite_labels.of_build({}) == {}
    assert cite_labels.of_build({"output.pdf": b"not a pdf", "output.aux": NATBIB.encode()}) == {}
    assert cite_labels.of_build({"output.pdf": b"x", "output.aux": b"\\bibcite{a}{unclosed"}) == {}


def test_the_service_hands_out_citation_lines_only_and_follows_no_path_out_of_its_folder():
    aux = (b"\\relax\n\\@input{ch/refs.aux}\n\\@input{../../other/x.aux}\n\\@input{/etc/x.aux}\n"
           b"\\bibcite{a}{1}\n")
    assert outputs.included_aux(aux) == ["ch/refs.aux"]
    assert outputs.cite_lines([aux, b"\\bibcite{b}{2}\n\\secret"]) == b"\\bibcite{a}{1}\n\\bibcite{b}{2}"


@pytest.fixture
def built(app, live_text, monkeypatch) -> dict:
    """A project with a cited and an uncited paper; compiles answer with the cited one as [7]."""
    calls: list[str] = []

    def fake(project_id, engine, main, sources, timeout):
        calls.append(main)
        return ({"status": "success", "exit_code": 0, "duration_ms": 5, "latexmk_output": ""},
                {"output.pdf": b"%PDF-1.5\n%%EOF\n", "output.aux": b"\\bibcite{smith20}{7}\n"})

    monkeypatch.setattr(client, "compile", fake)
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    cited, other = held_paper(pid), held_paper(pid)
    with db.connection() as conn:
        for paper, key in ((cited, "smith20"), (other, "unused21")):
            conn.execute("DELETE FROM project_bib_keys WHERE project_id = %s AND paper_id = %s",
                         (pid, paper["id"]))
            refs.add(conn, pid, user_id=str(user["id"]), paper_id=str(paper["id"]), key=key)
    return {"owner": owner, "pid": pid, "cited": cited, "other": other, "calls": calls, "app": app}


def _labels(client_, pid: str, **kw) -> dict:
    resp = client_.get(f"/api/projects/{pid}/cite-labels", **kw)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_the_newest_pdf_names_each_paper_for_members_and_guests(built):
    owner, pid = built["owner"], built["pid"]
    assert _labels(owner, pid)["build"] is None  # no PDF yet
    number = owner.post(f"/api/projects/{pid}/compile").json()["number"]
    got = _labels(owner, pid)
    assert got["build"] == number and got["labels"] == {"smith20": "[7]"}
    assert got["papers"][str(built["cited"]["id"])] == ["smith20"]
    assert got["papers"][str(built["other"]["id"])] == ["unused21"]
    token = share_link(owner, pid, "viewer")["token"]
    assert _labels(TestClient(built["app"]), pid, params={"share": token}) == got


def test_agents_read_the_label_on_each_paper_evidence(built):
    owner, pid = built["owner"], built["pid"]
    owner.post(f"/api/projects/{pid}/compile")
    file_id = files_by_path(owner, pid)["sections/introduction.tex"]["id"]
    text = owner.get(f"/api/projects/{pid}/files/{file_id}/raw").text
    made = owner.post(f"/api/projects/{pid}/claims", json={
        "file_id": file_id, "start": 0, "end": min(20, len(text)),
        "evidence": [{"paper": f"{built[k]['ref']}#s:2"} for k in ("cited", "other")]})
    assert made.status_code in (200, 201), made.text
    token, _created = agent_client(built["app"], owner, scopes=("projects:read",), project_id=pid)
    (claim,) = token.post("/api/v1/agent/tools/list_project_claims", json={}).json()["claims"]
    assert {e["paper_ref"]: e["cited_as"] for e in claim["evidence"]} == \
        {built["cited"]["ref"]: "[7]", built["other"]["ref"]: None}


def test_a_build_from_before_labels_were_kept_is_built_once_more(built, monkeypatch):
    owner, pid = built["owner"], built["pid"]
    monkeypatch.setattr(service, "VIEWER_MIN_INTERVAL", 0)
    owner.post(f"/api/projects/{pid}/compile")
    with db.connection() as conn:
        conn.execute("UPDATE projects SET sources_changed_at = now() - interval '1 day', "
                     "autobuild_since = NULL WHERE id = %s", (pid,))
        assert not auto.request_if_stale(conn, pid)
        conn.execute("UPDATE project_builds SET cite_labels = NULL WHERE project_id = %s", (pid,))
        assert auto.request_if_stale(conn, pid)
    assert _labels(owner, pid)["build"] is None
    assert owner.post(f"/api/projects/{pid}/compile").json()["number"] == 2
    assert owner.post(f"/api/projects/{pid}/compile").json()["number"] == 2 and len(built["calls"]) == 2
    assert _labels(owner, pid)["labels"] == {"smith20": "[7]"}
