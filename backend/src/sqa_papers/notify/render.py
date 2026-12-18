"""External messages from notifications (ADR 6 §7): who, what, where, the text, and a link.

The text is the review item's own (comment, reply, suggestion as the recipient may see it, claim,
review note), stored on the event at record time and cut at 1,000 characters here; never paper content.
Every link is built from ``PUBLIC_BASE_URL`` and ids, never from stored text. Names, titles, paths and
texts are escaped for each format: HTML for the mail's HTML part, Markdown and link syntax for
Rocket.Chat (``@`` and ``#`` are made inert, so a quoted mention pings nobody in the chat); the subject is
stripped of control characters and cut to 120 characters (headers are built by ``EmailMessage`` only).
A bundle shows its first :data:`MAX_ITEMS` updates and summarises the rest.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from urllib.parse import quote

from .. import config
from .phrases import phrase
from .record import BODY_CHARS
from .transports import Message

MAX_ITEMS = 10
SUBJECT_CHARS = 120
_CONTROL = re.compile(r"[\x00-\x1f\x7f  ]+")
_MARKDOWN = re.compile(r"([\\`*_~\[\]()<>#|])")


@dataclass(frozen=True)
class Item:
    line: str            # "Anna replied to a comment"
    where: str           # "in sections/intro.tex" or ""
    text: str            # the review text, cut
    link: str
    project: str         # the project's title
    actor: str


def base_url() -> str:
    return config.settings.public_base_url.rstrip("/")


def target_link(project_id: str, target_type: str, target_id: str) -> str:
    p, t = quote(str(project_id)), quote(str(target_id))
    if target_type == "group":
        return f"{base_url()}/p/{p}/verify?group={t}"
    if target_type == "project":
        return f"{base_url()}/p/{p}?projectSettings=danger"
    return f"{base_url()}/p/{p}/files?{quote(target_type)}={t}"


def settings_link(extra: str = "") -> str:
    return f"{base_url()}/?settings=notifications{extra}"


def one_line(value: str, limit: int = SUBJECT_CHARS) -> str:
    flat = " ".join(_CONTROL.sub(" ", value or "").split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


def _actor(row: dict, lang: str) -> str:
    name = one_line(row["actor_label"] or "", 80) or phrase(lang, "someone")
    return phrase(lang, "via_agent", name=name) if row["via"] == "token" else name


def _line(row: dict, lang: str, actor: str) -> str:
    detail = row.get("detail") or {}
    key = "mention" if row["reason"] == "mention" else row["kind"]
    state = phrase(lang, detail["state"]) if detail.get("state") else ""
    date = str(detail.get("due_at") or "")[:10]
    return phrase(lang, key, actor=actor, state=state, name=one_line(str(detail.get("name") or ""), 80),
                  date=date)


def _text(body: str | None, lang: str) -> str:
    body = (body or "").strip()
    return body if len(body) <= BODY_CHARS else body[:BODY_CHARS].rstrip() + " " + phrase(lang, "more_text")


def item(row: dict, lang: str, digest: bool = False) -> Item:
    """One notification row (joined with its event and project) as a message item; a digest across
    projects names the project in the item's place."""
    actor = _actor(row, lang)
    project = one_line(row["project_title"] or "", 200)
    path = one_line(row.get("file_path") or "", 200)
    place = " · ".join(p for p in ((project if digest else ""), path) if p)
    return Item(line=_line(row, lang, actor), where=phrase(lang, "in", path=place) if place else "",
                text=_text(row.get("body"), lang),
                link=target_link(row["project_id"], row["target_type"], row["target_id"]),
                project=project, actor=actor)


def _summary(rest: list[Item], lang: str) -> str:
    names = list(dict.fromkeys(i.actor for i in rest))
    if len(names) <= 2:
        return phrase(lang, "more_few", names=", ".join(names), n=len(rest))
    return phrase(lang, "more", names=", ".join(names[:2]), others=len(names) - 2, n=len(rest))


def _subject(items: list[Item], lang: str, digest: bool) -> str:
    if digest:
        return one_line(phrase(lang, "subject_digest", n=len(items)))
    if len(items) == 1:
        return one_line(phrase(lang, "subject_one", project=items[0].project, line=items[0].line))
    return one_line(phrase(lang, "subject_many", project=items[0].project, n=len(items)))


def _plain(items: list[Item], lang: str, subject: str, unsubscribe: str | None) -> str:
    out = [subject, ""]
    for i in items[:MAX_ITEMS]:
        out.append(f"{i.line} {i.where}".rstrip() + (":" if i.text else ""))
        out += [f"> {t}" for t in i.text.splitlines()]
        out += [f"{phrase(lang, 'open')}: {i.link}", ""]
    if len(items) > MAX_ITEMS:
        out += [_summary(items[MAX_ITEMS:], lang), ""]
    out += ["-- ", f"{phrase(lang, 'footer')}: {settings_link()}"]
    if unsubscribe:
        out.append(f"{phrase(lang, 'unsubscribe')}: {unsubscribe}")
    return "\n".join(out) + "\n"


def _e(value: str) -> str:
    return html.escape(value, quote=True)


def _html(items: list[Item], lang: str, subject: str, unsubscribe: str | None) -> str:
    parts = [f"<p><strong>{_e(subject)}</strong></p>"]
    for i in items[:MAX_ITEMS]:
        parts.append(f"<p>{_e(i.line)} {_e(i.where)}</p>")
        if i.text:
            parts.append("<blockquote style=\"margin:0 0 0 8px;padding-left:8px;border-left:2px solid #ccc\">"
                         + "<br>".join(_e(t) for t in i.text.splitlines()) + "</blockquote>")
        parts.append(f"<p><a href=\"{_e(i.link)}\">{_e(phrase(lang, 'open'))}</a></p>")
    if len(items) > MAX_ITEMS:
        parts.append(f"<p>{_e(_summary(items[MAX_ITEMS:], lang))}</p>")
    foot = f"<a href=\"{_e(settings_link())}\">{_e(phrase(lang, 'footer'))}</a>"
    if unsubscribe:
        foot += f" · <a href=\"{_e(unsubscribe)}\">{_e(phrase(lang, 'unsubscribe'))}</a>"
    return ("<!DOCTYPE html><html><body style=\"font-family:sans-serif;font-size:14px\">"
            + "".join(parts) + f"<hr><p style=\"color:#666\">{foot}</p></body></html>")


def md_escape(value: str) -> str:
    """Rocket.Chat Markdown: syntax characters escaped, mentions and channel names made inert."""
    return _MARKDOWN.sub(r"\\\1", value).replace("@", "@⁠")


def _markdown(items: list[Item], lang: str, subject: str) -> str:
    out = [f"*{md_escape(subject)}*"]
    for i in items[:MAX_ITEMS]:
        out.append(f"{md_escape(i.line)} {md_escape(i.where)}".rstrip())
        out += [f"> {md_escape(t)}" for t in i.text.splitlines()]
        out.append(f"[{md_escape(phrase(lang, 'open'))}]({i.link})")
    if len(items) > MAX_ITEMS:
        out.append(md_escape(_summary(items[MAX_ITEMS:], lang)))
    out.append(f"[{md_escape(phrase(lang, 'footer'))}]({settings_link()})")
    return "\n".join(out)


def bundle(rows: list[dict], lang: str, digest: bool, unsubscribe: str | None = None) -> Message:
    """The message for a bundle of notification rows (oldest first)."""
    items = [item(r, lang, digest) for r in rows]
    subject = _subject(items, lang, digest)
    return Message(subject=subject, text=_plain(items, lang, subject, unsubscribe),
                   html=_html(items, lang, subject, unsubscribe), markdown=_markdown(items, lang, subject),
                   unsubscribe_url=unsubscribe)


def confirmation(channel: str, lang: str, secret: str) -> Message:
    """A mail confirmation link or a Rocket.Chat code (the only message an unverified address gets)."""
    if channel == "mail":
        link = settings_link(f"&confirm={quote(secret)}")
        text = f"{phrase(lang, 'confirm_mail')}\n\n{link}\n"
        body = f"<p>{_e(phrase(lang, 'confirm_mail'))}</p><p><a href=\"{_e(link)}\">{_e(link)}</a></p>"
        return Message(subject=phrase(lang, "confirm_mail_subject"), text=text,
                       html=f"<!DOCTYPE html><html><body>{body}</body></html>")
    text = phrase(lang, "confirm_code", code=secret)
    return Message(subject=phrase(lang, "confirm_code_subject"), text=text, markdown=md_escape(text))
