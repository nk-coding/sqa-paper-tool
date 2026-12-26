"""Guard (docs/develop/deployment.md "Project usage overview"): ``GET /api/admin/projects/usage`` is for
admins only and names a project only by the first three characters of its title plus "…" and its
owner; full titles, ids, slugs, files, members and papers never leave the route. Its figures come from
the quota's measurement, the git repository on disk, the blob store and database sizes, ``llm_usage``,
``project_builds`` and ``audit_log``."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

import json
import uuid

from db_fixtures import add_member, app, signed_in, temp_db  # noqa: F401
from test_projects_support import new_project

from sqa_papers import admin_usage, db, llm, llm_usage

URL = "/api/admin/projects/usage"
SECRET_TITLE = "Reliability of secret budget forecasts"
ROW_KEYS = {"title_prefix", "owner", "storage", "git_bytes", "llm", "builds", "agents"}


def _project_with_traces(app):
    owner, user = signed_in(app)
    project = new_project(owner, title=SECRET_TITLE, template="article")
    pid = project["id"]
    member_client, member = signed_in(app)
    add_member(owner, pid, member["id"])
    assert owner.post(f"/api/projects/{pid}/files/upload", files={"file": ("data.bin", b"x" * 5000)},
                      data={"path": "data.bin"}).status_code == 201
    with db.connection() as conn:
        ref = f"sqa:{uuid.uuid4().hex}"
        paper = conn.execute("INSERT INTO papers (ref, title, project_id) VALUES"
                             " (%s, 'Confidential paper title', %s) RETURNING id", (ref, pid)).fetchone()
        conn.execute("INSERT INTO paper_files (paper_id, sha256, size, version) VALUES (%s, %s, 70000, 1)",
                     (paper["id"], "a" * 64))
        conn.execute("INSERT INTO project_builds (project_id, number, status, engine, main_path, duration_ms)"
                     " VALUES (%s, 1, 'success', 'pdflatex', 'main.tex', 4000),"
                     " (%s, 2, 'failed', 'pdflatex', 'main.tex', 1000)", (pid, pid))
        prefix = f"usage-guard-{uuid.uuid4().hex[:8]}"
        token = conn.execute("INSERT INTO api_tokens (user_id, name, prefix, secret_hash) VALUES (%s, 't',"
                             " %s, 'usage-guard-hash') RETURNING id", (user["id"], prefix)).fetchone()
        for chars in (100, 50):  # one call returning two papers: two rows, one transaction time
            conn.execute("INSERT INTO audit_log (token_id, user_id, tool, chars_returned, project_id)"
                         " VALUES (%s, %s, 'get_items', %s, %s)", (token["id"], user["id"], chars, pid))
    with llm_usage.attribute(pid, user["id"], "chat"):
        llm.chat_completion([{"role": "user", "content": "x" * 400}], model="guard-m")
    llm_usage.flush()
    return pid, user, member


def test_only_admins_open_the_overview(app):
    member, _ = signed_in(app)
    assert member.get(URL).status_code == 403


def test_a_project_shows_only_its_title_prefix_and_owner(app):
    pid, user, member = _project_with_traces(app)
    admin, _ = signed_in(app, role="admin")
    resp = admin.get(URL)
    assert resp.status_code == 200, resp.text
    text = resp.text
    secrets = (SECRET_TITLE, "Reliability", pid, "data.bin", "Confidential paper title", member["username"],
               "usage-guard", "reliability-of")
    for secret in secrets:
        assert secret not in text, f"{secret!r} must not leave the overview"
    [row] = [r for r in resp.json()["projects"] if r["owner"]["username"] == user["username"]]
    assert set(row) == ROW_KEYS
    assert row["title_prefix"] == "Rel…"
    assert row["owner"] == {"username": user["username"], "display_name": user["display_name"]}
    assert json.dumps(row).count("Rel") == 1


def test_short_titles_get_the_ellipsis_too():
    assert admin_usage.title_prefix("AB") == "AB…"
    assert admin_usage.title_prefix("  Graph models") == "Gra…"
    assert admin_usage.title_prefix("") == "…"


def test_the_figures_come_from_files_papers_git_tokens_builds_and_audit(app):
    pid, user, _ = _project_with_traces(app)
    admin, _ = signed_in(app, role="admin")
    body = admin.get(URL).json()
    [row] = [r for r in body["projects"] if r["owner"]["username"] == user["username"]]
    assert row["storage"]["bytes"] >= 5000 and row["storage"]["files"] >= 2
    assert (row["storage"]["paper_files"], row["storage"]["paper_bytes"]) == (1, 70000)
    assert row["git_bytes"] == admin_usage.git_bytes(pid)
    [model] = row["llm"]["models"]
    assert (model["model"], model["prompt"], model["prompt_30d"]) == ("guard-m", 100, 100)
    assert row["llm"]["completion"] == model["completion"] > 0
    assert row["builds"] == {"count_30d": 2, "ms_30d": 5000, "ms_total": 5000}
    assert row["agents"] == {"calls_30d": 1, "chars_30d": 150}
    assert body["quota"]["project_max_mb"] > 0 and body["window_days"] == 30
    sizes = [r["storage"]["bytes"] + r["storage"]["paper_bytes"] for r in body["projects"]]
    assert sizes == sorted(sizes, reverse=True), "storage descending by default"


def test_a_file_two_projects_hold_counts_once_in_the_disk_space_used(app):
    owner, user = signed_in(app)
    admin, _ = signed_in(app, role="admin")
    data = uuid.uuid4().bytes * 5000  # 80,000 bytes no other test stores

    def upload_to_a_new_project() -> tuple[int, int]:
        pid = new_project(owner)["id"]
        assert owner.post(f"/api/projects/{pid}/files/upload", files={"file": ("data.bin", data)},
                          data={"path": "data.bin"}).status_code == 201
        admin_usage._size_cache.clear()
        body = admin.get(URL).json()
        mine = [r for r in body["projects"] if r["owner"]["username"] == user["username"]]
        assert body["disk"]["database_bytes"] > 0
        return body["disk"]["blob_bytes"], sum(r["storage"]["bytes"] for r in mine)

    admin_usage._size_cache.clear()
    before = admin.get(URL).json()["disk"]["blob_bytes"]
    disk_one, summed_one = upload_to_a_new_project()
    disk_two, summed_two = upload_to_a_new_project()
    assert disk_one - before >= len(data)
    assert summed_two - summed_one >= len(data)
    assert disk_two - disk_one < len(data)
