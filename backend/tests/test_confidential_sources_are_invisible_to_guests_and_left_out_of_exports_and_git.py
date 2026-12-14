"""Guard (ADR 2 §8): share-link guests see open sources read-only and never a confidential one: it is
not listed, its key, content and raw routes answer 404, its evidence is missing from their claim views,
the git sidecar ``.sqa/claims.json`` leaves its evidence out while open source evidence goes in, and
the validation report (every format) shows open code evidence with its lines and counts the confidential
item as withheld.
Guests cannot change sources, whatever their link's role. The raw route answers inert attachments."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from sources_support import CODE, claim, claim_on_sentence, guest, setup, upload
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import report_formats, sidecar, validation_report


def _setup(app, fakes):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CODE, name="open.py")
    secret = upload(s["member"], s["pid"], CODE.replace("evaluation", "secret"), name="secret.py").json()
    cid = claim_on_sentence(s, ["src:open-py#L1", "src:secret-py#L2"])
    flip = s["member"].patch(f"/api/projects/{s['pid']}/sources/secret-py", json={"confidential": True})
    assert flip.status_code == 200, flip.text
    return s, cid, secret


def test_guests_never_meet_a_confidential_source(app, fakes):
    s, cid, secret = _setup(app, fakes)
    visitor = guest(app, s)
    base = f"/api/projects/{s['pid']}/sources"
    listed = visitor.get(base)
    assert listed.status_code == 200 and [x["key"] for x in listed.json()] == ["open-py"]
    for path in ("/secret-py", f"/{secret['id']}", "/secret-py/content",
                 f"/secret-py/versions/{secret['head']['version']}/raw"):
        assert visitor.get(base + path).status_code == 404, path
    assert visitor.get(base + "/open-py/content?selector=L1").json()["text"].startswith("line 1")
    item_addresses = [e["address"] for e in claim(visitor, s, cid)["evidence"]]
    assert len(item_addresses) == 1 and item_addresses[0].startswith("src:open-py@")
    assert "secret" not in str(claim(visitor, s, cid))
    assert visitor.post(base + "/upload", files={"file": ("x.py", b"x = 1\n")}).status_code == 403
    assert visitor.post(base + "/notes", json={"text": "hi"}).status_code == 403
    assert visitor.delete(base + "/open-py").status_code == 403


def test_the_git_sidecar_carries_open_source_evidence_only(app, fakes):
    s, cid, _secret = _setup(app, fakes)
    with db.connection() as conn:
        exported = sidecar.export_claims(conn, s["pid"]).decode()
    assert "src:open-py@" in exported and "secret-py" not in exported


def test_the_validation_report_shows_open_code_and_withholds_the_confidential_source(app, fakes):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CODE, name="open.py")
    upload(s["member"], s["pid"], CODE.replace("evaluation", "secret"), name="secret.py")
    s["member"].patch(f"/api/projects/{s['pid']}/sources/secret-py", json={"confidential": True})
    claim_on_sentence(s, ["src:open-py#L2-L3", "src:secret-py#L2"])
    with db.connection() as conn:
        report = validation_report.collect(conn, s["pid"])
    [entry] = [c for g in report["groups"] for c in g["claims"]]
    [item] = entry["evidence"]
    assert entry["withheld"] == 1 and item["type"] == "source" and item["lines"] == "L2-L3"
    assert item["version"] == "v1" and item["excerpt"].splitlines() == CODE.splitlines()[1:3]
    for fmt in ("md", "tex", "html"):
        text = report_formats.render(report, fmt).decode()
        assert "line 3 of the evaluation script" in text and "secret" not in text, fmt
    assert "> line 2 of the evaluation script\n    > line 3" in report_formats.render(report, "md").decode()


def test_raw_versions_are_inert_attachments(app, fakes):
    s, _cid, _secret = _setup(app, fakes)
    head = s["member"].get(f"/api/projects/{s['pid']}/sources/open-py").json()["head"]["version"]
    raw = s["member"].get(f"/api/projects/{s['pid']}/sources/open-py/versions/{head}/raw")
    assert raw.status_code == 200 and raw.content == CODE.encode()
    assert raw.headers["content-type"].startswith("text/plain")
    assert raw.headers["x-content-type-options"] == "nosniff"
    assert raw.headers["content-disposition"].startswith("attachment")
    assert "sandbox" in raw.headers["content-security-policy"]
