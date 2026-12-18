"""Guard (ADR 6 §8): with a mail server configured the worker sends by SMTP (stdlib only): a plain-text
and an HTML part, ``List-Unsubscribe`` with ``List-Unsubscribe-Post: List-Unsubscribe=One-Click``, login
only with a username. Headers are built by ``EmailMessage``: a line break in a header refuses the mail
instead of adding a header, and names reach the subject cleaned. Tested against an in-process SMTP
server (``notify_fakes.py``)."""
# ruff: noqa: F811

from dataclasses import replace

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from notify_fakes import fake_smtp
from notify_support import channels_on, directory_mail, reply, sweep, team, thread

from sqa_papers import config
from sqa_papers.notify import render, transports
from sqa_papers.notify.smtp import SmtpTransport


def _server(monkeypatch, port: int, **extra) -> None:
    monkeypatch.setattr(config, "settings", replace(
        config.settings, smtp_host="127.0.0.1", smtp_port=port, smtp_tls="none",
        notify_mail_from="Papers <papers@example.org>", **extra))


def test_mail_goes_out_by_smtp_with_a_one_click_unsubscribe(app, monkeypatch):
    channels_on(monkeypatch)
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    address = directory_mail(t["people"][0]["user"])
    with fake_smtp() as smtp:
        _server(monkeypatch, smtp.port, smtp_username="relay-user", smtp_password="relay-pass")
        assert isinstance(transports.for_channel("mail"), SmtpTransport)
        reply(ben, t, thread(anna, t, "Question")["id"], "See <b>Table 2</b> & the appendix")
        assert sweep(minutes=11)["handled"] == 1
    assert smtp.logins == [("relay-user", "relay-pass")]
    assert smtp.envelopes == [("papers@example.org", [address])]
    mail = smtp.mails[0]
    assert mail["To"] == address and mail["From"] == "Papers <papers@example.org>"
    unsubscribe = mail["List-Unsubscribe"]
    assert unsubscribe.startswith("<http") and "/api/notify/unsubscribe?t=" in unsubscribe
    assert mail["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    plain = mail.get_body(("plain",)).get_content()
    html = mail.get_body(("html",)).get_content()
    assert "See <b>Table 2</b> & the appendix" in plain
    assert "See &lt;b&gt;Table 2&lt;/b&gt; &amp; the appendix" in html and "<b>Table 2</b>" not in html


def test_a_line_break_never_becomes_a_header(monkeypatch):
    with fake_smtp() as smtp:
        _server(monkeypatch, smtp.port)
        forged = transports.Message(subject="Hello\r\nBcc: someone@example.net", text="x")
        with pytest.raises(transports.TransportError):
            SmtpTransport().send("anna@example.org", forged)
    assert smtp.mails == []
    row = {"actor_label": "Eve\r\nBcc: someone@example.net", "via": "user", "reason": "participant",
           "kind": "comment.reply", "detail": {}, "file_path": "main.tex", "body": "Hi",
           "project_id": "p", "target_type": "thread", "target_id": "t", "project_title": "P\nQ"}
    subject = render.bundle([row], "en", digest=False).subject
    assert "\r" not in subject and "\n" not in subject and len(subject) <= render.SUBJECT_CHARS


def test_without_a_server_production_sends_nothing(monkeypatch):
    on = replace(config.settings, app_env="production", notify_mail_enabled=True,
                 notify_rocketchat_enabled=True, smtp_host="", rocketchat_url="")
    monkeypatch.setattr(config, "settings", on)
    assert transports.for_channel("mail") is None and not transports.available("rocketchat")
    monkeypatch.setattr(config, "settings", replace(on, smtp_host="mail.example.org"))
    assert isinstance(transports.for_channel("mail"), SmtpTransport)
    off = replace(on, smtp_host="mail.example.org", notify_mail_enabled=False)
    monkeypatch.setattr(config, "settings", off)
    assert transports.for_channel("mail") is None


def test_a_mail_server_must_be_named_completely():
    base = replace(config.settings, notify_mail_enabled=True, smtp_host="mail.example.org")
    assert any("SMTP_TLS" in p for p in config.transport_problems(replace(base, smtp_tls="tls")))
    assert any("NOTIFY_MAIL_FROM" in p for p in config.transport_problems(replace(base, notify_mail_from="")))
    assert not [p for p in config.transport_problems(replace(base, notify_mail_from="p@example.org"))
                if "SMTP" in p or "NOTIFY" in p]
