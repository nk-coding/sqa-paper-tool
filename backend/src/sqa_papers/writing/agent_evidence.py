"""Evidence the project chat agent links to the text it proposes (``propose_edit`` with ``evidence``).

The agent never writes text directly, so it cannot link a sentence that does not exist yet. It names
the evidence per sentence of its replacement (``[{sentence, address}]``, stored on the suggestion);
when a person accepts the suggestion, each sentence becomes a claim with that evidence, attributed
to the agent (``created_via`` / ``added_via`` = ``agent``, ``created_by`` = the chat's owner). The
accepted text is also recorded as agent-written (``statements.record``) so literature statements
the agent left without evidence show up as unsupported.
"""

from __future__ import annotations

import logging

from ..access.common import AccessError
from ..sources.address import is_source_address
from . import claims, statements
from .project import Who

log = logging.getLogger(__name__)

MAX_LINKS = 30


def validate(replacement: str, links: list[dict] | None) -> list[dict]:
    """``[{sentence, address}]`` whose sentences occur in the replacement and addresses look like ref#key
    (or a source address ``src:…`` / ``file:…``)."""
    out = []
    for link in (links or [])[:MAX_LINKS]:
        sentence = str((link or {}).get("sentence") or "").strip()
        address = str((link or {}).get("address") or "").strip()
        if not sentence or ("#" not in address and not is_source_address(address)):
            raise AccessError("evidence entries need `sentence` (text of the replacement) and `address` "
                              "(ref#key)", "invalid", 422)
        if sentence not in (replacement or ""):
            raise AccessError(f"evidence sentence does not occur in the replacement: {sentence[:80]!r}",
                              "invalid", 422)
        out.append({"sentence": sentence, "address": address})
    return out


def _agent(who: Who, row: dict) -> Who:
    return Who(project_id=who.project_id, role=who.role,
               user_id=str(row["created_by"]) if row.get("created_by") else who.user_id, origin="agent")


def on_accept(conn, who: Who, row: dict, file_id: str, start: int) -> int:
    """Link the accepted suggestion's evidence and record its sentences; returns the links made."""
    if row.get("author_kind") != "agent":
        return 0
    agent = _agent(who, row)
    replacement = row.get("replacement") or ""
    statements.record(conn, agent, file_id, [(start, start + len(replacement))])
    made = 0
    for link in row.get("evidence") or []:
        at = replacement.find(link.get("sentence") or "")
        if at < 0:
            continue
        s, e = start + at, start + at + len(link["sentence"])
        try:
            with conn.transaction():  # one bad address must not undo the accept
                claim = claims.covering(conn, who.project_id, file_id, s, e) or str(
                    claims.create(conn, agent, file_id=file_id, start=s, end=e)["id"])
                claims.add_evidence(conn, agent, claim, link["address"], None)
                made += 1
        except AccessError as exc:
            log.info("agent evidence %s not linked: %s", link.get("address"), exc.detail)
    return made
