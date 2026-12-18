"""How a rendered message leaves the house (ADR 6 §8): one small interface, ``send(address, message)``,
which returns or raises :class:`TransportError`.

A channel is *available* when the operator switched it on (``NOTIFY_MAIL_ENABLED``,
``NOTIFY_ROCKETCHAT_ENABLED``, both off by default) and it has a way out: its server when one is
configured, otherwise, with ``APP_ENV`` development or test, the ``log`` transport, which writes the
message to the log and keeps it in :data:`SENT` (the transport of development and the tests). Only the
worker sends; the API only asks :func:`available` to tell the account section what this server offers.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

from .. import config

log = logging.getLogger(__name__)

CHANNELS = ("mail", "rocketchat")


@dataclass(frozen=True)
class Message:
    """One rendered message: ``subject`` and ``text`` for every channel, ``html`` for mail, ``markdown``
    (escaped) for Rocket.Chat, and the signed one-click unsubscribe link for mail headers."""

    subject: str
    text: str
    html: str = ""
    markdown: str = ""
    unsubscribe_url: str | None = None


class TransportError(Exception):
    """The message did not go out; the delivery is retried with backoff."""


class Transport(Protocol):
    def send(self, address: str, message: Message) -> None: ...


SENT: list[tuple[str, str, Message]] = []  # (channel, address, message) of the log transport
SENT_KEPT = 200


class LogTransport:
    def __init__(self, channel: str) -> None:
        self.channel = channel

    def send(self, address: str, message: Message) -> None:
        log.info("notification (%s) to %s: %s\n%s", self.channel, address, message.subject, message.text)
        SENT.append((self.channel, address, message))
        del SENT[:-SENT_KEPT]


def enabled(channel: str) -> bool:
    s = config.settings
    return {"mail": s.notify_mail_enabled, "rocketchat": s.notify_rocketchat_enabled}.get(channel, False)


def _server(channel: str) -> Transport | None:
    """The configured server's transport (phase 3), None without one."""
    return None


def for_channel(channel: str) -> Transport | None:
    """The transport that sends on ``channel`` now, None when the channel is not available."""
    if not enabled(channel):
        return None
    server = _server(channel)
    if server is not None:
        return server
    if config.settings.app_env in ("development", "test"):
        return LogTransport(channel)
    return None


def available(channel: str) -> bool:
    return for_channel(channel) is not None
