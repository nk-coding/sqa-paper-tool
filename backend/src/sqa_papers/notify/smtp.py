"""The mail transport (ADR 6 §8): stdlib ``smtplib`` and ``email.message.EmailMessage`` only.

Headers are built by ``EmailMessage`` (its policy refuses line breaks in a header, so nothing typed can
add one; the subject is cleaned and cut by ``render``). A notification mail carries a plain-text part,
a simple HTML part and ``List-Unsubscribe`` with ``List-Unsubscribe-Post: List-Unsubscribe=One-Click``
(RFC 8058). ``SMTP_TLS``: ``starttls`` (default, port 587), ``ssl`` (implicit TLS, 465) or ``none``
(a relay on a trusted network); certificates are checked against the system store. Login only when
``SMTP_USERNAME`` is set. Host, port and sender come from the operator, never from users.
"""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from .. import config
from .transports import Message, TransportError

TIMEOUT = 30


def build(sender: str, address: str, message: Message) -> EmailMessage:
    mail = EmailMessage()
    mail["Subject"] = message.subject
    mail["From"] = sender
    mail["To"] = address
    mail["Date"] = formatdate(localtime=False)
    mail["Message-ID"] = make_msgid(domain=sender.rpartition("@")[2].strip("> ") or None)
    mail["Auto-Submitted"] = "auto-generated"
    if message.unsubscribe_url:
        mail["List-Unsubscribe"] = f"<{message.unsubscribe_url}>"
        mail["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    mail.set_content(message.text)
    if message.html:
        mail.add_alternative(message.html, subtype="html")
    return mail


def _connect(s: config.Settings) -> smtplib.SMTP:
    if s.smtp_tls == "ssl":
        context = ssl.create_default_context()
        return smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=TIMEOUT, context=context)
    smtp = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=TIMEOUT)
    if s.smtp_tls == "starttls":
        smtp.starttls(context=ssl.create_default_context())
    return smtp


class SmtpTransport:
    def send(self, address: str, message: Message) -> None:
        s = config.settings
        try:
            with _connect(s) as smtp:
                if s.smtp_username:
                    smtp.login(s.smtp_username, s.smtp_password)
                smtp.send_message(build(s.notify_mail_from, address, message))
        except (smtplib.SMTPException, OSError, ValueError) as exc:
            raise TransportError(f"SMTP: {type(exc).__name__}: {exc}"[:500]) from None
