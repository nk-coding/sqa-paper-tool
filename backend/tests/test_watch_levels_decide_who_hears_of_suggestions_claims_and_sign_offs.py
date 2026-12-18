"""Guard (ADR 6 §1, §3): suggestions, claims, reviews and sign-offs are recorded like comments. Members on
*All activity* hear of new suggestions and claims (``watching``); the author of a suggestion hears of its
decision, the creator of a claim of a person's review, the creator of a group of its sign-off
(``participant``); *Off* hears nothing. Typing with track changes is editing, not a suggestion to report.
An agent token acts as its user: the user is not notified, the others read "via agent" (``via = token``)."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, temp_db  # noqa: F401
from notify_support import inbox, kinds, team, watch
from verify_support import put_review, put_signoff


def _suggest(client, t, replacement: str, **extra) -> dict:
    made = client.post(f"{t['base']}/suggestions", json={"file_id": t["fid"], "start": 0, "end": 9,
                                                          "replacement": replacement, **extra})
    assert made.status_code == 201, made.text
    return made.json()


def test_suggestions_reach_watchers_and_their_decision_reaches_the_author(app):
    t = team(app, "editor", "editor")
    anna, ben, carla = (p["client"] for p in t["people"])
    watch(anna, t, "all")
    watch(carla, t, "off")
    made = _suggest(ben, t, "\\Documentclass", rationale="Typo")
    assert kinds(anna) == [("suggestion.created", "watching")]
    assert inbox(anna)[0]["snippet"] == "\\Documentclass\n\nTypo"
    assert anna.post(f"{t['base']}/suggestions/{made['id']}/accept").status_code == 200
    assert kinds(ben) == [("suggestion.accepted", "participant")]
    assert inbox(carla) == []

    _suggest(ben, t, "typed", tracked=True)
    assert len(inbox(anna)) == 1  # a tracked change is typing


def test_a_claim_and_its_review_and_a_group_sign_off_reach_their_people(app):
    t = team(app, "editor", "editor")
    anna, ben, carla = (p["client"] for p in t["people"])
    watch(carla, t, "all")
    claim = anna.post(f"{t['base']}/claims", json={"file_id": t["fid"], "start": 0, "end": 9, "kind": "free"})
    assert claim.status_code == 201, claim.text
    cid = claim.json()["id"]
    assert kinds(carla) == [("claim.created", "watching")] and inbox(ben) == []

    assert put_review(ben, t["pid"], cid, "verified", note="Checked against Table 2").status_code == 200
    got = inbox(anna)
    assert [(n["kind"], n["reason"], n["detail"]) for n in got] == [
        ("claim.reviewed", "participant", {"state": "verified"})]
    assert got[0]["snippet"] == "Checked against Table 2"

    groups = f"{t['base']}/validation-groups"
    gid = anna.post(groups, json={"name": "Intro"}).json()["id"]
    assert anna.post(f"{groups}/assign", json={"claims": [cid], "group_id": gid}).status_code == 200
    signed_off = put_signoff(carla, groups, gid, "All good")  # four eyes: not the reviewer
    assert signed_off.status_code == 200, signed_off.text
    assert ("group.signed_off", "participant") in kinds(anna)
    signed = next(n for n in inbox(anna) if n["kind"] == "group.signed_off")
    assert signed["detail"] == {"name": "Intro"} and signed["target"] == {"type": "group", "id": gid}


def test_an_agent_token_acts_as_its_user(app):
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    watch(anna, t, "all")
    watch(ben, t, "all")
    token, _ = agent_client(app, anna, scopes=("projects:read", "projects:write"), project_id=t["pid"])
    made = token.post(f"{t['base']}/threads",
                      json={"file_id": t["fid"], "start": 0, "end": 9, "body": "From the agent"})
    assert made.status_code == 201, made.text
    assert inbox(anna) == []
    got = inbox(ben)
    assert [(n["kind"], n["actor"]["via"]) for n in got] == [("comment.thread", "token")]
    assert got[0]["actor"]["label"] == t["people"][0]["user"]["display_name"]


def test_an_agents_suggestion_carries_no_text_until_a_member_accepts_it(app):
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    watch(ben, t, "all")
    token, _ = agent_client(app, anna, scopes=("projects:read", "projects:write"), project_id=t["pid"])
    made = _suggest(token, t, "\\Documentclass", rationale="Quoting a paper")
    assert [(n["kind"], n["snippet"]) for n in inbox(ben)] == [("suggestion.created", None)]
    assert ben.post(f"{t['base']}/suggestions/{made['id']}/accept").status_code == 200
    assert kinds(anna) == [("suggestion.accepted", "participant")]
    assert inbox(anna)[0]["snippet"] == "\\Documentclass"  # accepted: the text is the project's now
