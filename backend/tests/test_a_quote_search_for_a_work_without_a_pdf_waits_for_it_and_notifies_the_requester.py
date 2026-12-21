"""Guard (ADR 12 §6, decided 4; docs/guide/related-work.md "Citations in a paper"): a cited work the
project lacks is added from the card by its DOI (only the identifier leaves the house). Without a PDF the
search waits; once someone uploads one and the analysis is done, ingest's hook queues it, it runs, and
the person who asked gets a notification (in-app; mail only by their settings) that leads to the reader
at the best passage. Nobody else is notified, and no paper text goes into the notification."""
# ruff: noqa: F811

from cited_quotes_support import analyse, cite, first_candidate_judge, run
from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db


def test_a_search_waits_for_the_pdf_then_runs_and_tells_only_the_requester(app, fakes, monkeypatch):
    s = setup_project(app, fakes)
    citing = s["paper"]
    cite(citing, {"title": "A work nobody here has read", "doi": "10.5555/waiting.work", "year": 2019})
    first_candidate_judge(monkeypatch)

    started = s["member"].post(f"/api/projects/{s['pid']}/papers/{citing['id']}/references/ref:1/quotes",
                               json={"sentence": "s:4"})
    assert started.status_code == 201, started.text
    body = started.json()
    assert body["added"] is True and body["paper"]["doi"] == "10.5555/waiting.work"
    assert body["search"]["status"] == "waiting" and body["search"]["waited"] is True
    target = body["paper"]["id"]
    papers = s["member"].get(f"/api/projects/{s['pid']}/papers").json()
    assert target in [p["id"] for p in papers]  # in the project's Literature now

    analyse(target)  # someone uploads its PDF; the analysis finishes
    search_id = body["search"]["id"]
    with db.connection() as conn:
        status = conn.execute("SELECT status FROM cited_quote_searches WHERE id = %s",
                              (search_id,)).fetchone()
    assert status["status"] == "running"
    run(search_id)

    inbox = s["member"].get("/api/me/notifications").json()["items"]
    found = [n for n in inbox if n["kind"] == "quotes.found"]
    assert len(found) == 1, inbox
    n = found[0]
    assert n["reason"] == "owner" and n["target"] == {"type": "paper", "id": target}
    assert n["detail"]["name"] == "A work nobody here has read" and n["detail"]["found"] == 1
    assert n["detail"]["item"].startswith("s:") and "Attention" not in (n["snippet"] or "")
    with db.connection() as conn:
        told = conn.execute("SELECT x.user_id FROM notifications x JOIN notification_events e "
                            "ON e.id = x.event_id WHERE e.kind = 'quotes.found' AND e.project_id = %s",
                            (s["pid"],)).fetchall()
    assert len(told) == 1  # the requester only (watchers are not told)
