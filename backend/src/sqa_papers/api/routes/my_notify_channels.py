"""The caller's notification channels below ``/me`` (ADR 6 §5, docs/develop/notifications.md).

Session only (``current_user``): agent tokens and share-link guests never reach them. Nothing here
sends: a confirmation is queued for the worker, which alone holds the SMTP and Rocket.Chat secrets.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ... import db
from ...notify import channels
from ..deps import User, current_user

router = APIRouter(prefix="/me", tags=["me"])

Channel = Literal["mail", "rocketchat"]


class ChannelBody(BaseModel):
    address: str | None = Field(default=None, max_length=254)
    cadence: Literal["soon", "hourly", "daily", "off"] | None = None
    daily_hour: int | None = Field(default=None, ge=0, le=23)
    timezone: str | None = Field(default=None, max_length=64)
    language: Literal["de", "en"] | None = None


class SecretBody(BaseModel):
    secret: str = Field(min_length=1, max_length=200)


def _run(fn, *args):
    """``fn(conn, *args)`` in one transaction that commits even when it refuses (a wrong code counts)."""
    error = None
    with db.connection() as conn:
        try:
            result = fn(conn, *args)
        except channels.ChannelError as exc:
            error = exc
    if error is not None:
        raise HTTPException(error.status, error.detail)
    return result


@router.get("/notify-channels")
def list_channels(user: User = Depends(current_user)) -> dict:
    return {"channels": _run(channels.view, user.id)}


@router.put("/notify-channels/{channel}")
def save_channel(channel: Channel, body: ChannelBody, user: User = Depends(current_user)) -> dict:
    """Save address, cadence, digest hour, time zone and language; a new typed address gets its
    confirmation (a link by mail, a code by Rocket.Chat) when the channel is enabled here."""
    return _run(channels.update, user.id, channel, body.model_dump())


@router.post("/notify-channels/{channel}/confirmation")
def resend_confirmation(channel: Channel, user: User = Depends(current_user)) -> dict:
    """Send the confirmation again (at most 5 a day)."""
    _run(channels.request_confirmation, user.id, channel)
    return {"queued": True}


@router.post("/notify-channels/mail/confirm")
def confirm_mail(body: SecretBody, user: User = Depends(current_user)) -> dict:
    """The link from the confirmation mail, opened while signed in as its owner."""
    return _run(channels.confirm_mail, user.id, body.secret)


@router.post("/notify-channels/rocketchat/verify")
def verify_rocketchat(body: SecretBody, user: User = Depends(current_user)) -> dict:
    """The 6-digit code the bot sent (at most 5 attempts, 15 minutes)."""
    return _run(channels.verify_code, user.id, body.secret)
