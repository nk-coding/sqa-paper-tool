"""Guard (ADR 6 §5): a typed address gets its confirmation link and nothing else until the link is
opened by its signed-in owner; the link is single use, belongs to that person only, and changing the
address again clears the verification. The directory e-mail counts as verified at once."""
# ruff: noqa: F811

from urllib.parse import parse_qs, urlsplit

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from notify_support import channels_on, directory_mail, reply, sent, sweep, team, thread

MAIL = "/api/me/notify-channels/mail"


def _mail(client) -> dict:
    got = client.get("/api/me/notify-channels")
    assert got.status_code == 200, got.text
    return next(c for c in got.json()["channels"] if c["channel"] == "mail")


def _token(message) -> str:
    link = next(w for w in message.text.split() if "confirm=" in w)
    return parse_qs(urlsplit(link).query)["confirm"][0]


def test_an_unverified_address_receives_nothing_but_its_confirmation(app, monkeypatch):
    channels_on(monkeypatch)
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    directory = directory_mail(t["people"][0]["user"])
    mail = _mail(anna)
    assert mail["verified"] and mail["address"] == directory
    saved = anna.put(MAIL, json={"address": "anna.private@example.net"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["verified"] is False and saved.json()["waiting"] is True

    made = thread(anna, t, "Is this the right baseline?")
    reply(ben, t, made["id"], "I think so.")
    sweep(minutes=11)
    to_private = sent("anna.private@example.net")
    assert len(to_private) == 1 and "confirm=" in to_private[0].text
    assert "I think so" not in to_private[0].text
    assert sent(directory) == []  # the old address is no longer the channel's

    other, _ = signed_in(app)
    assert other.post(f"{MAIL}/confirm", json={"secret": _token(to_private[0])}).status_code == 409
    assert anna.post(f"{MAIL}/confirm", json={"secret": "not-the-token"}).status_code == 400
    confirmed = anna.post(f"{MAIL}/confirm", json={"secret": _token(to_private[0])})
    assert confirmed.status_code == 200 and confirmed.json()["verified"] is True
    assert anna.post(f"{MAIL}/confirm", json={"secret": _token(to_private[0])}).status_code == 409

    reply(ben, t, made["id"], "After confirming.")
    sweep(minutes=11)
    assert "After confirming." in sent("anna.private@example.net")[-1].text
    assert "I think so" not in sent("anna.private@example.net")[-1].text  # from before it was verified


def test_a_changed_address_must_be_confirmed_again_and_the_directory_one_needs_nothing(app, monkeypatch):
    channels_on(monkeypatch)
    t = team(app)
    anna = t["people"][0]["client"]
    directory = directory_mail(t["people"][0]["user"])
    anna.put(MAIL, json={"address": "first@example.net"})
    assert _mail(anna)["verified"] is False
    back = anna.put(MAIL, json={"address": ""})  # empty: back to the directory e-mail
    assert back.json()["address"] == directory and back.json()["verified"] is True
    assert back.json()["own_address"] is False
    assert anna.put(MAIL, json={"address": "not an address"}).status_code == 422


def test_without_the_server_switch_nothing_is_confirmed_or_sent(app, monkeypatch):
    channels_on(monkeypatch, mail=False, rocketchat=False)
    t = team(app)
    anna = t["people"][0]["client"]
    assert _mail(anna)["available"] is False
    anna.put(MAIL, json={"address": "anna@example.net"})
    assert anna.post(f"{MAIL}/confirmation").status_code == 409
    sweep(minutes=11)
    assert sent() == []
