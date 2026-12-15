"""Guard (ADR 2, ``projects.copying`` / ``sources.copying``): copying a project copies its sources with
every version (the bytes shared by content hash), their settings (a table's row key), confidential flags,
notes, removals and vision descriptions; a project-file source points at the copy's file; a web source
keeps its versions and fetch facts but no queued fetch. The copied claims keep their source evidence on
the copy's sources, so the checker's result is exactly the original's; their review is not current in the
copy (ADR 3 §7: unverified, the original's review kept as ``original``). The original is untouched."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from images_support import LEFT, picture
from test_projects_support import files_by_path, live_text, owner_with_project  # noqa: F401

from sqa_papers import db
from sqa_papers.sources import model, vision

FIRST = "Our script reads the inputs once."
SECOND = "The quokka model reaches an F1 of 0.873."
CODE = "import data\nrows = data.load()\nprint(rows)\n"
CSV = "model,f1\nquokka,0.873\nbaseline,0.61\n"


def _post(client, url: str, **kw) -> dict:
    resp = client.post(url, **kw)
    assert resp.status_code in (200, 201), resp.text
    return resp.json()


def _sources(client, pid: str) -> None:
    base = f"/api/projects/{pid}/sources"
    _post(client, f"{base}/upload", files={"file": ("eval.py", CODE.encode())})
    _post(client, f"{base}/upload", files={"file": ("old.py", b"legacy = 1\n")})
    _post(client, f"{base}/upload", files={"file": ("results.csv", CSV.encode())})
    assert client.put(f"{base}/results-csv/settings", json={"row_key": ["model"]}).status_code == 200
    assert client.patch(f"{base}/results-csv", json={"confidential": True}).status_code == 200
    _post(client, f"{base}/notes", json={"text": "We keep the quokka model.\n", "name": "Decision"})
    _post(client, base, json={"project_file": "code/run.py"})
    image = _post(client, f"{base}/upload", files={"file": ("plot.png", picture())})
    vision.store(image["head"]["id"], LEFT, "vlm-test", "A red bar.")
    with db.connection() as conn:
        web = model.create(conn, pid, kind="web", name="vendor.html", origin="url", created_by=None,
                           created_via="user")
        model.add_version(conn, web, b"<p>Vendors list the quokka model.</p>", created_by=None,
                          created_via="user")
        conn.execute("UPDATE sources SET url = 'https://example.org/v', settings = '{\"fetch\": "
                     "{\"state\": \"queued\", \"job_id\": 7}}' WHERE id = %s", (web["id"],))


def _claim(client, pid: str, file_id: str, text: str, sentence: str, evidence: list[str]) -> str:
    start = text.index(sentence)
    return _post(client, f"/api/projects/{pid}/claims", json={
        "file_id": file_id, "start": start, "end": start + len(sentence),
        "evidence": [{"paper": a} for a in evidence]})["id"]


def _project(app):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    intro = files_by_path(owner, pid)["sections/introduction.tex"]["id"]
    text = owner.get(f"/api/projects/{pid}/files/{intro}/raw").text + f"\n{FIRST}\n{SECOND}\n"
    _post(owner, f"/api/projects/{pid}/files/upload", data={"path": "sections/introduction.tex"},
          files={"file": ("introduction.tex", text.encode())})
    _post(owner, f"/api/projects/{pid}/files/upload", data={"path": "code/run.py"},
          files={"file": ("run.py", b"run()\n")})
    _sources(owner, pid)
    first = _claim(owner, pid, intro, text, FIRST,
                   ["src:eval-py#L2", "src:old-py#L1", "src:decision#L1", "file:code/run.py#L1"])
    second = _claim(owner, pid, intro, text, SECOND, ["src:results-csv#row:1", f"src:plot-png#{LEFT}"])
    assert owner.delete(f"/api/projects/{pid}/sources/old-py").status_code == 200  # its evidence: lost
    for cid in (first, second):
        done = owner.put(f"/api/projects/{pid}/claims/{cid}/review", json={"state": "verified"})
        assert done.status_code == 200, done.text
    changed = CSV.replace("0.873", "0.874")  # the cited row changes after the review
    _post(owner, f"/api/projects/{pid}/sources/upload", data={"key": "results-csv"},
          files={"file": ("results.csv", changed.encode())})
    return owner, pid


def _claims(client, pid: str) -> dict[str, dict]:
    return {c["anchor"]["quote"]: c for c in client.get(f"/api/projects/{pid}/claims").json()}


def _db_view(pid: str) -> dict:
    with db.connection() as conn:
        sources = conn.execute(
            "SELECT s.key, s.confidential, s.settings, s.removed_at IS NOT NULL AS removed, s.url, "
            "f.path, (SELECT array_agg(v.sha256 ORDER BY v.seq) FROM source_versions v "
            "WHERE v.source_id = s.id) AS shas, hv.sha256 AS head FROM sources s "
            "LEFT JOIN project_files f ON f.id = s.project_file_id AND f.project_id = s.project_id "
            "LEFT JOIN source_versions hv ON hv.id = s.head_version_id "
            "WHERE s.project_id = %s ORDER BY s.key", (pid,)).fetchall()
        foreign = conn.execute(
            "SELECT count(*) AS n FROM claim_source_evidence e JOIN claims c ON c.id = e.claim_id "
            "JOIN sources s ON s.id = e.source_id JOIN source_versions v ON v.id = e.version_id "
            "WHERE c.project_id = %s AND (s.project_id <> c.project_id OR v.source_id <> s.id)",
            (pid,)).fetchone()["n"]
        visions = conn.execute(
            "SELECT count(*) AS n FROM source_vision sv JOIN source_versions v ON v.id = sv.version_id "
            "JOIN sources s ON s.id = v.source_id WHERE s.project_id = %s", (pid,)).fetchone()["n"]
    return {"sources": {r["key"]: dict(r) for r in sources}, "foreign": foreign, "visions": visions}


def test_a_copy_keeps_sources_and_its_claims_keep_their_source_evidence_and_review(app, live_text):
    owner, pid = _project(app)
    before, before_db = _claims(owner, pid), _db_view(pid)
    assert before[FIRST]["review"]["status"] == "verified" and before[SECOND]["review"]["status"] == "changed"

    cid = _post(owner, f"/api/projects/{pid}/copy", json={"title": "Copy"})["id"]
    copy, copy_db = _claims(owner, cid), _db_view(cid)
    assert set(copy) == set(before)
    for quote, original in before.items():
        twin = copy[quote]
        assert twin["review"]["status"] == "unverified", quote
        assert twin["review"]["original"]["state"] == original["review"]["state"], quote
        assert twin["check"] == original["check"]
        addresses = [sorted(e["address"] for e in c["evidence"]) for c in (twin, original)]
        assert addresses[0] == addresses[1], quote
        assert [e.get("state") for e in twin["evidence"]] == [e.get("state") for e in original["evidence"]]
    assert copy_db["foreign"] == 0 and copy_db["visions"] == before_db["visions"] == 1

    src, dst = before_db["sources"], copy_db["sources"]
    assert set(dst) == set(src) == {"decision", "eval-py", "old-py", "results-csv", "run-py", "plot-png",
                                    "vendor-html"}
    for key, row in src.items():
        twin = dst[key]
        assert (twin["shas"], twin["head"], twin["confidential"], twin["removed"], twin["path"]) == \
            (row["shas"], row["head"], row["confidential"], row["removed"], row["path"]), key
    assert dst["results-csv"]["confidential"] and dst["results-csv"]["settings"]["row_key"] == ["model"]
    assert dst["old-py"]["removed"] and dst["run-py"]["path"] == "code/run.py"
    fetch = dst["vendor-html"]["settings"]["fetch"]
    assert fetch["state"] == "failed" and "job_id" not in fetch
    assert dst["vendor-html"]["url"] == src["vendor-html"]["url"] == "https://example.org/v"
    read = owner.get(f"/api/projects/{cid}/sources/eval-py/content", params={"selector": "L2"})
    assert read.status_code == 200 and read.json()["text"] == "rows = data.load()"

    assert _claims(owner, pid) == before and _db_view(pid) == before_db  # the original is untouched
