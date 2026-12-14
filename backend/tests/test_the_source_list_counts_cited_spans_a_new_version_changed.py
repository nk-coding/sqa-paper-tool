"""Guard (ADR 2 §11, F1): the Sources panel pills come from the list. ``citations.changed`` counts the
evidence whose cited span a newer version changed (``prev_version`` kept for the diff), ``lost`` the
evidence that could not follow; ``GET /api/source-kinds`` lists the kinds this server resolves, so the
add menu offers only what the server takes (*Add link* once a ``web`` resolver is registered)."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from sources_support import CODE, claim_on_sentence, setup, upload
from writing_fakes import fakes  # noqa: F401

from sqa_papers.sources import resolve


def _citations(s) -> dict:
    (row,) = s["member"].get(f"/api/projects/{s['pid']}/sources").json()
    return row["citations"]


def test_the_list_counts_changed_and_lost_citations(app, fakes):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CODE)
    claim_on_sentence(s, ["src:eval-py#L3"])
    assert _citations(s) == {"current": 1, "lost": 0, "claims": 1, "changed": 0}

    upload(s["member"], s["pid"], CODE.replace("line 3 of", "line three of"), key="eval-py")
    assert _citations(s) == {"current": 1, "lost": 0, "claims": 1, "changed": 1}

    upload(s["member"], s["pid"], "".join(f"other {n}\n" for n in range(9)), key="eval-py")
    assert _citations(s) == {"current": 0, "lost": 1, "claims": 1, "changed": 0}


def test_the_source_kinds_route_lists_the_registered_resolvers(app, fakes):
    s = setup(app, fakes)
    body = s["member"].get("/api/source-kinds").json()
    assert body["kinds"] == resolve.kinds() and {"code", "note"} <= set(body["kinds"])
    assert TestClient(app).get("/api/source-kinds").status_code == 401
