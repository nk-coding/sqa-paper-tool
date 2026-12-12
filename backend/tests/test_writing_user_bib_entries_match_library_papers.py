"""Guard: entries of a user's own .bib file are matched to the project's papers by DOI, then arXiv id,
then normalised title + year; unmatched entries stay listed without a paper."""
# ruff: noqa: F811

import uuid

from db_fixtures import ready_paper, temp_db  # noqa: F401
from reorg_agents_support import hold
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.auth import users
from sqa_papers.writing import refs


def _paper(**alias) -> dict:
    paper = ready_paper(sentences=1)
    with db.connection() as conn:
        conn.execute(
            "UPDATE papers SET title = %s, year = %s WHERE id = %s",
            (alias.get("title", paper["title"]), alias.get("year"), paper["id"]),
        )
        for kind in ("doi", "title"):
            if alias.get(kind):
                value = alias[kind] if kind == "doi" else "title:" + alias[kind].lower()
                conn.execute(
                    "INSERT INTO paper_aliases (alias, paper_id, kind) VALUES (%s, %s, %s)",
                    ((f"doi:{value}" if kind == "doi" else value), paper["id"], kind),
                )
    return paper


def test_user_bib_entries_match_by_doi_arxiv_and_title(temp_db, fakes):
    owner = users.create_user(f"b{uuid.uuid4().hex[:8]}", "password123")
    pid = make_project(owner)
    suffix = uuid.uuid4().hex[:6]
    by_doi = _paper(doi=f"10.1234/x{suffix}")
    by_arxiv = ready_paper(sentences=1)  # ref/alias arxiv:2601.NNNNN
    title = f"Deep matching of references {suffix}"
    by_title = _paper(title=title, year=2021)
    for p in (by_doi, by_arxiv, by_title):
        hold(pid, p["id"])
    arxiv_id = by_arxiv["ref"].split(":", 1)[1]
    add_file(
        fakes,
        pid,
        "refs/own.bib",
        f"""
@article{{doiKey, title={{Whatever}}, doi={{https://doi.org/10.1234/X{suffix}}}}}
@misc{{arxivKey, title={{Some preprint}}, eprint={{{arxiv_id}v2}}, archivePrefix={{arXiv}}}}
@inproceedings{{titleKey, title={{Deep {{M}}atching of References {suffix}}}, year={{2021}}}}
@inproceedings{{wrongYear, title={{{title}}}, year={{1999}}}}
@book{{unknownKey, title={{A book nobody has}}, author={{Doe, Jane}}, year={{2001}}}}
""",
    )
    with db.connection() as conn:
        rows = {r["key"]: r for r in refs.entries(conn, pid)}
    assert (rows["doiKey"]["paper_id"], rows["doiKey"]["match"]) == (str(by_doi["id"]), "doi")
    assert (rows["arxivKey"]["paper_id"], rows["arxivKey"]["match"]) == (str(by_arxiv["id"]), "arxiv")
    assert (rows["titleKey"]["paper_id"], rows["titleKey"]["match"]) == (str(by_title["id"]), "title")
    assert rows["wrongYear"]["paper_id"] is None
    assert rows["unknownKey"]["paper_id"] is None and rows["unknownKey"]["title"] == "A book nobody has"
    mine = ("doiKey", "arxivKey", "titleKey", "wrongYear", "unknownKey")
    assert {rows[k]["source"] for k in mine} == {"user"}
    assert {r["source"] for k, r in rows.items() if k not in mine} == {"managed"}  # the project papers
    assert rows["doiKey"]["bib_path"] == "refs/own.bib"


def test_entries_removed_from_the_bib_file_disappear(temp_db, fakes):
    owner = users.create_user(f"b{uuid.uuid4().hex[:8]}", "password123")
    pid = make_project(owner)
    fid = add_file(fakes, pid, "own.bib", "@misc{one, title={One}}\n@misc{two, title={Two}}\n")
    with db.connection() as conn:
        assert {r["key"] for r in refs.entries(conn, pid)} == {"one", "two"}
        fakes.docs.texts[fid] = "@misc{two, title={Two}}\n"
        assert {r["key"] for r in refs.entries(conn, pid)} == {"two"}
