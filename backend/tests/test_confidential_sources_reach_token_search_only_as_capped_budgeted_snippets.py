"""Guard (ADR 2 §8 and §10, CLAUDE.md "confidential only as capped excerpts"): the agent tool
``search_sources`` gives hits in open sources as they are, but hits in a confidential source only as
capped snippets — per call at most ``EXTERNAL_MAX_SENTENCES`` snippets and ``EXTERNAL_MAX_CHARS``
characters — each charged to the per-user per-source 24 h budget (``audit_log.source_id``) that
``read_source`` uses. Once that budget is used up the source yields no hits at all (searching cannot
probe it for free), and a confidential image never yields one (its only text is what a vision model
said about its pixels)."""
# ruff: noqa: F811

from db_fixtures import app, override, temp_db  # noqa: F401
from images_support import LEFT, picture
from sources_support import setup, tool, upload
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.sources import vision

LINES = "".join(f"secret quokka step {n:02d}\n" for n in range(1, 11))


def _charged(s: dict) -> dict[str, int]:
    with db.connection() as conn:
        rows = conn.execute("SELECT source_id, sum(chars_returned) AS chars FROM audit_log "
                            "WHERE token_id = %s AND tool = 'search_sources' AND source_id IS NOT NULL "
                            "GROUP BY source_id",
                            (s["token_id"],)).fetchall()
    return {str(r["source_id"]): int(r["chars"]) for r in rows}


def _confidential(s: dict, key: str) -> None:
    flip = s["member"].patch(f"/api/projects/{s['pid']}/sources/{key}", json={"confidential": True})
    assert flip.status_code == 200 and flip.json()["confidential"] is True


def _hits(s: dict, **args) -> dict:
    found = tool(s["token"], "search_sources", **args)
    assert found.status_code == 200, found.text
    return found.json()


def test_confidential_hits_are_capped_charged_and_stop_with_the_budget(app, fakes):
    s = setup(app, fakes)
    secret = upload(s["member"], s["pid"], LINES, name="secret.py").json()
    open_ = upload(s["member"], s["pid"], LINES, name="open.py").json()
    _confidential(s, "secret-py")

    with override(external_max_sentences=3, external_max_chars=10_000):
        out = _hits(s, query="quokka", limit=50)
    by_source = {k: [h for h in out["hits"] if h["source"] == k] for k in ("secret-py", "open-py")}
    assert len(by_source["open-py"]) == 10 and len(by_source["secret-py"]) == 3
    assert all(h["confidential"] for h in by_source["secret-py"]) and out["truncated"] is True
    charged = _charged(s)
    assert charged[secret["id"]] == sum(len(h["snippet"]) for h in by_source["secret-py"])
    assert charged[open_["id"]] == sum(len(h["snippet"]) for h in by_source["open-py"])

    with override(external_max_sentences=10, external_max_chars=30):
        cut = [h for h in _hits(s, query="quokka", source="secret-py")["hits"]]
    assert sum(len(h["snippet"]) for h in cut) <= 30 and cut[-1].get("cut") is True

    used = _charged(s)[secret["id"]]
    with override(external_budget_chars_per_paper=used + 30):
        left = _hits(s, query="quokka", source="secret-py")["hits"]
        assert sum(len(h["snippet"]) for h in left) <= 30
        assert _hits(s, query="quokka", source="secret-py")["hits"] == []  # used up: nothing, not even keys
        assert len(_hits(s, query="quokka", source="open-py")["hits"]) == 10


def test_a_confidential_image_gives_tokens_no_search_hits(app, fakes):
    s = setup(app, fakes)
    made = s["member"].post(f"/api/projects/{s['pid']}/sources/upload",
                            files={"file": ("plot.png", picture())}).json()
    vision.store(made["head"]["id"], LEFT, "vlm-test", "A red bar labelled quokka.")
    assert [h["selector"] for h in _hits(s, query="quokka")["hits"]] == [LEFT]
    _confidential(s, made["key"])
    assert _hits(s, query="quokka")["hits"] == []
