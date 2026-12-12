"""Guard: editing a paper's BibTeX entry may change its key, but only to a free key (no other
reference, no entry of any .bib file), and a key some ``\\cite`` uses changes only together with
every one of those cites (``rename_citations``: one checked live edit per .tex file; comments and
look-alike keys stay). The new key is pinned; claims follow."""
# ruff: noqa: F811  (fixtures are imported and used as arguments)

import uuid

import pytest
from db_fixtures import ready_paper, temp_db  # noqa: F401
from psycopg.types.json import Jsonb
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.access.common import AccessError
from sqa_papers.auth import users
from sqa_papers.writing import latex, paper_bib, refs
from sqa_papers.writing.project import Who


def _setup(fakes) -> tuple[Who, str, str, str]:
    owner = users.create_user(f"w{uuid.uuid4().hex[:8]}", "password123")
    pid = make_project(owner)
    a, b = ready_paper(sentences=2), ready_paper(sentences=2)
    with db.connection() as conn:
        for p, (name, title) in zip((a, b), (("Vaswani", "Attention"), ("Devlin", "BERT")), strict=True):
            conn.execute("UPDATE papers SET authors = %s, year = 2018, title = %s WHERE id = %s",
                         (Jsonb([{"name": name}]), title, p["id"]))
            conn.execute("INSERT INTO project_papers (project_id, paper_id) VALUES (%s, %s)", (pid, p["id"]))
        refs.regenerate(conn, pid)
        keys = refs.managed_keys(conn, pid)
    return Who(project_id=pid, role="owner", user_id=str(owner["id"])), str(a["id"]), keys[str(a["id"])], \
        keys[str(b["id"])]


def _save_with_key(who: Who, paper_id: str, key: str, rename: bool = False) -> dict:
    with db.connection() as conn:
        text = paper_bib.get(conn, who, paper_id)["text"]
        old = text.split("{", 1)[1].split(",", 1)[0]
        return paper_bib.save(conn, who, paper_id, text.replace("{" + old + ",", "{" + key + ",", 1),
                              rename_citations=rename)


def _refusal(who: Who, paper_id: str, key: str, rename: bool = False) -> AccessError:
    with pytest.raises(AccessError) as err:
        _save_with_key(who, paper_id, key, rename)
    return err.value


def test_a_key_of_another_reference_or_bib_file_is_refused(temp_db, fakes):
    who, a, _key_a, key_b = _setup(fakes)
    assert _refusal(who, a, key_b).code == "key_taken"
    add_file(fakes, who.project_id, "extra.bib", "@misc{mine2020, title = {Unrelated}}\n")
    assert _refusal(who, a, "mine2020").code == "key_taken"


def test_an_uncited_key_changes_and_is_pinned(temp_db, fakes):
    who, a, key_a, _ = _setup(fakes)
    assert _save_with_key(who, a, "transformer2017")["key"] == "transformer2017"
    with db.connection() as conn:
        row = conn.execute("SELECT pinned FROM project_bib_keys WHERE project_id = %s AND key = %s",
                           (who.project_id, "transformer2017")).fetchone()
        assert row["pinned"] and refs.managed_keys(conn, who.project_id)[a] == "transformer2017"
        assert key_a not in {e.key for e in refs.bibtex.parse_entries(refs.build_bib(conn, who.project_id))}


def test_a_cited_key_is_refused_unless_its_citations_are_renamed(temp_db, fakes):
    who, a, key_a, key_b = _setup(fakes)
    intro = f"See \\citep[p.~3]{{{key_b}, {key_a}}} and \\cite{{{key_a}x}}.\n% \\cite{{{key_a}}}\n"
    method = f"As \\parencites({key_a})[a]{{{key_a}}}[b]{{{key_b}}} shows.\n"
    fid_intro = add_file(fakes, who.project_id, "intro.tex", intro)
    fid_method = add_file(fakes, who.project_id, "sec/method.tex", method)
    refused = _refusal(who, a, "transformer2017")
    assert refused.code == "key_cited"
    assert "intro.tex" in refused.detail and "sec/method.tex" in refused.detail
    with db.connection() as conn:
        assert refs.managed_keys(conn, who.project_id)[a] == key_a
        assert fakes.docs.read_text(conn, fid_intro) == intro  # nothing changed

    writes = len(getattr(fakes.docs, "writes", []))
    saved = _save_with_key(who, a, "transformer2017", rename=True)
    assert sorted(saved["renamed_in"]) == ["intro.tex", "sec/method.tex"] and saved["cited"]
    with db.connection() as conn:
        new_intro = fakes.docs.read_text(conn, fid_intro)
        new_method = fakes.docs.read_text(conn, fid_method)
    assert new_intro == intro.replace(f"{key_b}, {key_a}}}", f"{key_b}, transformer2017}}", 1)
    assert f"\\cite{{{key_a}x}}" in new_intro and f"% \\cite{{{key_a}}}" in new_intro
    assert new_method == method.replace(f"{{{key_a}}}", "{transformer2017}")
    if hasattr(fakes.docs, "writes"):
        tex = [w for w in fakes.docs.writes[writes:] if w[0] in (fid_intro, fid_method)]
        assert sorted(w[0] for w in tex) == sorted((fid_intro, fid_method))  # one live edit per file


def test_cite_key_spans_skip_comments_and_optional_arguments():
    text = "\\cite[see k1]{k1, k2} % \\cite{k1}\n\\cites{k3}{ k1 }"
    spans = latex.cite_key_spans(text, "k1")
    assert [text[s:e] for s, e in spans] == ["k1", "k1"]
    assert spans[0][0] == text.index("{k1") + 1 and spans[1][0] == text.rindex("k1")
