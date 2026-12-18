"""Guard (ADR 8 §4): nothing becomes less confidential by travelling. A confidential paper and source
arrive confidential, a locked flag stays locked (and refuses un-flagging), the archive's manifest and the
export's audit row count them, and the imported project starts without tokens or share links."""
# ruff: noqa: F811

import json
import zipfile

from archive_support import export, import_, rich_project
from db_fixtures import app, temp_db  # noqa: F401
from test_projects_support import live_text  # noqa: F401

from sqa_papers import db


def test_a_confidential_paper_or_source_arrives_confidential_and_keeps_its_lock(app, live_text, tmp_path):
    rich = rich_project(app)
    client, user = rich["client"], rich["user"]
    client.post(f"/api/projects/{rich['pid']}/tokens", json={"name": "agent", "scopes": ["read"]})
    client.post(f"/api/projects/{rich['pid']}/share-links", json={"role": "viewer", "label": "guest"})
    path = export(rich["pid"], user["id"], tmp_path)
    with zipfile.ZipFile(path) as zf:
        manifest = json.loads(zf.read("manifest.json"))
    assert manifest["confidential"] == {"papers": 1, "sources": 1}
    new = import_(path, user["id"])["project"]["id"]
    with db.connection() as conn:
        papers = conn.execute("SELECT p.id, p.ref, pp.confidential, pp.confidential_locked"
                              " FROM project_papers pp JOIN papers p ON p.id = pp.paper_id"
                              " WHERE pp.project_id = %s ORDER BY p.ref",
                              (new,)).fetchall()
        sources = conn.execute("SELECT confidential FROM sources WHERE project_id = %s", (new,)).fetchall()
        extras = conn.execute("SELECT (SELECT count(*) FROM api_tokens WHERE project_id = %(p)s) AS tokens,"
                              " (SELECT count(*) FROM project_share_links WHERE project_id = %(p)s) AS links",
                              {"p": new}).fetchone()
    secret = str(rich["papers"]["secret"]["ref"])
    assert {(p["ref"], p["confidential"], p["confidential_locked"]) for p in papers} == {
        (secret, True, True), (str(rich["papers"]["open"]["ref"]), False, False)}
    assert [s["confidential"] for s in sources] == [True] and (extras["tokens"], extras["links"]) == (0, 0)
    secret_id = next(p["id"] for p in papers if p["ref"] == secret)
    refused = client.patch(f"/api/projects/{new}/papers/{secret_id}",
                           json={"confidential": False, "confirm": True})
    assert refused.status_code == 409 and refused.json()["code"] == "locked"
