"""One-click unsubscribe from notification mails (ADR 6 §8, RFC 8058): the only ``public`` notification
route. The signed token (``notify/unsubscribe.py``) switches one person's one channel off and does
nothing else. ``GET`` only shows a confirm button (mail scanners prefetch links); ``POST`` acts, which
is also what a mail client's one-click unsubscribe (``List-Unsubscribe-Post``) sends.
"""

from __future__ import annotations

import html

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse

from ... import db
from ...notify import unsubscribe
from ..deps import public

router = APIRouter(prefix="/notify", tags=["notifications"])

_PAGE = ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"><meta name=\"robots\" content=\"noindex\">"
         "<title>Notifications</title></head><body style=\"font-family:sans-serif;max-width:32rem;"
         "margin:4rem auto;line-height:1.5\">{body}</body></html>")
_ASK = ("<p>Stop notification messages on this channel?<br>Benachrichtigungen über diesen Kanal "
        "abbestellen?</p><form method=\"post\" action=\"?t={token}\"><button type=\"submit\">"
        "Stop / Abbestellen</button></form>")
_DONE = ("<p>Done: this channel sends no more notifications. You can switch it on again in the account "
         "settings.<br>Erledigt: über diesen Kanal kommen keine Benachrichtigungen mehr. In den "
         "Kontoeinstellungen kannst du ihn wieder einschalten.</p>")
_BAD = "<p>This link is not valid.<br>Dieser Link ist ungültig.</p>"


def _page(body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(_PAGE.format(body=body), status_code=status)


@router.get("/unsubscribe", dependencies=[Depends(public)])
def ask(t: str = Query(default="", max_length=200)) -> HTMLResponse:
    if unsubscribe.parse(t) is None:
        return _page(_BAD, 400)
    return _page(_ASK.format(token=html.escape(t, quote=True)))


@router.post("/unsubscribe", dependencies=[Depends(public)])
def unsubscribe_now(t: str = Query(default="", max_length=200)) -> HTMLResponse:
    with db.connection() as conn:
        done = unsubscribe.apply(conn, t)
    return _page(_DONE) if done else _page(_BAD, 400)
