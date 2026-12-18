"""Guard (ADR 6 §5, decision 9): the directory e-mail counts as verified. A sign-in sets the mail
channel to it and a changed directory e-mail moves the channel along, unless the person typed their
own address, which stays."""
# ruff: noqa: F811

import uuid

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from oidc_fake_provider import claims_for, fake_keycloak, sign_in

from sqa_papers import db


def _mail(client) -> dict:
    return next(c for c in client.get("/api/me/notify-channels").json()["channels"] if c["channel"] == "mail")


def test_the_mail_channel_follows_the_directory_address(app):
    sub = uuid.uuid4().hex
    with fake_keycloak() as provider:
        client, _ = sign_in(app, provider, claims_for(sub))
        first = _mail(client)
        assert first["address"] == f"{sub[:6]}@example.org" and first["verified"] and not first["own_address"]

        client, _ = sign_in(app, provider, claims_for(sub, email="new@example.org"))
        assert _mail(client)["address"] == "new@example.org" and _mail(client)["verified"]

        saved = client.put("/api/me/notify-channels/mail", json={"address": "mine@example.net"})
        assert saved.status_code == 200
        client, _ = sign_in(app, provider, claims_for(sub, email="newer@example.org"))
        kept = _mail(client)
    assert kept["address"] == "mine@example.net" and kept["own_address"] and not kept["verified"]
    assert kept["suggested_address"] == "newer@example.org"


def test_a_directory_address_never_saved_counts_as_verified_and_stays_so(app):
    client, user = signed_in(app)
    with db.connection() as conn:  # an e-mail but no channel row yet
        conn.execute("UPDATE users SET email = 'ada@example.org' WHERE id = %s", (user["id"],))
    assert _mail(client)["verified"] and _mail(client)["address"] == "ada@example.org"
    saved = client.put("/api/me/notify-channels/mail", json={"cadence": "hourly"})
    assert saved.json()["verified"] and saved.json()["cadence"] == "hourly"
