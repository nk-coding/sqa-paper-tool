"""Human verification of claims (docs/develop/claim-verification.md).

A claim links a sentence of the manuscript to evidence items. A person checks the link and marks it
``verified`` or ``rejected`` (with a note agents can read to fix it) or resets it to ``unverified``.
The state is shared by the project. With it the claim stores the **fingerprint** of what was
reviewed (ADR 3 §6): the anchored text and the sentence(s) around it, comments included, plus the
sorted evidence keys (paper items with the sha256 of the evidence file, source evidence with the hash
of the cited span), so a new PDF or source version that changes what is cited shows too. When the
current fingerprint differs (the sentence was rewritten, evidence added, removed or re-read from
another file), the claim is ``changed`` since its review — derived on every read, never stored. A
claim whose sentence was deleted (anchor orphaned) has no fingerprint and the derived status
``orphaned``: it is not counted as verified and cannot be reviewed until it is re-attached (its stored
state then applies again). A review names the fingerprint the person saw; when the claim moved on
since, the server answers 409 instead of recording a judgement of other text.

Only people verify: agent tokens, share-link guests and the project chat agent can read the states
and notes but never set them (guard ``test_verify_agents_can_read_but_never_set_verified.py``).
"""

from __future__ import annotations

import hashlib
import json
import re

from ..access.common import AccessError, jsonable
from ..notify import record as notify
from . import _ext, four_eyes, latex
from .project import Who

STATES = ("unverified", "verified", "rejected")
CHECK_VERDICTS = ("supports", "partly", "does_not_support", "cannot_judge")
DISAGREES = ("partly", "does_not_support")
MAX_NOTE = 5000


_COMMENT_END = re.compile(r"(?<!\\)(%[^\n]*?)[ \t]*\n[ \t]*")


def normalise(text: str) -> str:
    """LaTeX source as compared for "changed": comments kept (with the line break that ends each, so
    text moved into or out of a comment shows), ties and other whitespace runs collapsed (a reflow of
    the paragraph does not show)."""
    text = _COMMENT_END.sub(lambda m: m.group(1) + " \x00 ", (text or "").replace("~", " "))
    return " ".join(text.split())


def fingerprint(quote: str, evidence_keys: list[str], sentence: str) -> str:
    """sha256 over the anchored text, the sentence(s) enclosing it (``sentences``) and the sorted
    evidence keys (``<paper id>#<item key>=<file sha256>``; source evidence ``src:<source id>=<span
    sha256>`` or ``src:<source id>#<selector>=lost``). Macros defined elsewhere and ``\\input`` files
    are not covered (the validation report says so)."""
    body = "\n".join([normalise(quote), normalise(sentence), *sorted(set(evidence_keys))])
    return hashlib.sha256(body.encode()).hexdigest()[:32]


def evidence_keys(conn, claim_ids: list[str]) -> dict[str, list[str]]:
    """claim id → every evidence key, confidential ones included (the fingerprint covers all). A paper
    key names the evidence file by its sha256, so a new PDF version under the same item key changes
    the fingerprint (ADR 3 §6; ``=none`` when the file is gone)."""
    from ..sources import evidence as source_evidence

    if not claim_ids:
        return {}
    rows = conn.execute("SELECT e.claim_id, e.paper_id, e.item_key, f.sha256 FROM claim_evidence e "
                        "LEFT JOIN paper_files f ON f.id = e.file_id "
                        "WHERE e.claim_id = ANY(%s::uuid[])", (list(claim_ids),)).fetchall()
    out: dict[str, list[str]] = {}
    for r in rows:
        key = f"{r['paper_id']}#{r['item_key']}={r['sha256'] or 'none'}"
        out.setdefault(str(r["claim_id"]), []).append(key)
    for claim_id, keys in source_evidence.keys(conn, claim_ids).items():
        out.setdefault(claim_id, []).extend(keys)
    return out


def surroundings(conn, anchors: list[dict]) -> dict[str, dict]:
    """anchor id → ``{sentence, before, heading}``: the source text of the sentence(s) enclosing the
    anchored passage (``latex.context_finder``, widened to the passage, comments included), the
    sentences before it in its paragraph and the last heading before it in the file (the checker's
    context); each file is read once. Orphaned anchors are left out."""
    from . import project as P

    by_file: dict[str, list[dict]] = {}
    for a in anchors:
        if a and a.get("state") != "orphaned" and a.get("file_id") and a.get("start") is not None:
            by_file.setdefault(str(a["file_id"]), []).append(a)
    out: dict[str, dict] = {}
    for file_id, placed in by_file.items():
        text = P.read_text(conn, file_id)
        find = latex.context_finder(text)
        for a in placed:
            start, end = int(a["start"]), int(a.get("end") or a["start"])
            if 0 <= start <= end <= len(text):
                found = find(start, end)
                out[str(a["id"])] = {"sentence": text[slice(*found["sentence"])],
                                     "before": text[slice(*found["before"])], "heading": found["heading"]}
    return out


def sentences(conn, anchors: list[dict]) -> dict[str, str]:
    """anchor id → the source text of the sentence(s) enclosing the anchored passage (``surroundings``)."""
    return {k: v["sentence"] for k, v in surroundings(conn, anchors).items()}


def context_fingerprint(around: dict | None) -> str:
    """sha256 over the sentences before a claim in its paragraph (``surroundings``), which the checker
    reads as context: an edit there makes the claim due for a new check (not for a new review). The
    section heading is left out, so renaming a section does not re-check every claim in it."""
    return hashlib.sha256(normalise((around or {}).get("before") or "").encode()).hexdigest()[:16]


def current(conn, rows: list[dict], anchors: dict[str, dict],
            keys: dict[str, list[str]] | None = None) -> dict[str, tuple[str | None, str | None]]:
    """claim id → (its current fingerprint, its context fingerprint); ``(None, None)`` when orphaned.
    ``rows`` are claim rows, ``anchors`` their resolved anchors (API JSON) by anchor id; ``keys`` the
    evidence keys to use instead of the stored ones (an import computes the fingerprints the archive's
    ids gave)."""
    keys = evidence_keys(conn, [str(r["id"]) for r in rows]) if keys is None else keys
    around = surroundings(conn, list(anchors.values()))
    out: dict[str, tuple[str | None, str | None]] = {}
    for r in rows:
        a = anchors.get(str(r["anchor_id"])) or {}
        quote = a.get("quote") or ""
        if a.get("state") == "orphaned":
            out[str(r["id"])] = (None, None)
            continue
        here = around.get(str(a.get("id"))) or {"sentence": quote}
        out[str(r["id"])] = (fingerprint(quote, keys.get(str(r["id"]), []), here["sentence"]),
                             context_fingerprint(here))
    return out


def fingerprints(conn, rows: list[dict], anchors: dict[str, dict],
                 keys: dict[str, list[str]] | None = None) -> dict[str, str | None]:
    """claim id → its current fingerprint (None: orphaned) for claim ``rows`` whose resolved anchors
    (API JSON) ``anchors`` holds by anchor id (``keys``: see ``current``)."""
    return {k: fp for k, (fp, _ctx) in current(conn, rows, anchors, keys).items()}


def check_due(row: dict, fp: str | None, context_fp: str | None) -> bool:
    """The checker's last judgement no longer covers the claim: its passage, sentence or evidence changed
    (fingerprint), or the sentences before it it read as context did. A result stored before the context
    was recorded (no ``context_fp``) is judged by the fingerprint alone, so no old claim is re-checked
    for that. Orphaned claims (no fingerprint) wait."""
    if fp is None:
        return False
    stored = row.get("context_fp", (row.get("check_result") or {}).get("context_fp"))
    return row.get("check_fingerprint") != fp or (stored is not None and stored != context_fp)


def status_of(row: dict, current: str | None, orphaned: bool = False) -> str:
    """``unverified`` | ``verified`` | ``rejected`` | ``changed`` (reviewed, then changed) |
    ``orphaned`` (the sentence is gone: nothing to review until it is re-attached)."""
    if orphaned:
        return "orphaned"
    state = row.get("review_state") or "unverified"
    if state != "unverified" and current and row.get("review_fingerprint") != current:
        return "changed"
    return state


def _people(conn, ids: set) -> dict[str, dict]:
    ids = [str(i) for i in ids if i]
    if not ids:
        return {}
    rows = conn.execute("SELECT id, username, display_name FROM users WHERE id = ANY(%s::uuid[])",
                        (ids,)).fetchall()
    return {str(r["id"]): jsonable(dict(r)) for r in rows}


def _strip_text(res: dict) -> dict:
    """The checker's result without model text over paper text or pixels (rationale, the part it says it
    checked, quotes, what the vision model said about an image)."""
    out = {k: v for k, v in res.items() if k not in ("rationale", "checked")}
    out["items"] = [{k: v for k, v in i.items() if k != "rationale"} for i in res.get("items") or []]
    if "vision" in out:
        out["vision"] = [{k: v for k, v in i.items() if k not in ("description", "rationale")}
                         for i in out["vision"] or []]
    if out.get("decisive"):
        out["decisive"] = {k: v for k, v in out["decisive"].items() if k != "quote"}
    return out


QUOTE_RUN = 6  # words in a row a filtered rationale may not share with confidential evidence


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", latex.strip_cites(text or "").lower())


def quotes_none_of(text: str, secrets: list[str]) -> bool:
    """Whether ``text`` shares no run of ``QUOTE_RUN`` words with any of ``secrets`` (case, punctuation
    and LaTeX citations ignored; a shorter secret of three words or more counts when quoted whole): a
    checker rationale that passes quotes no confidential evidence."""
    words = _words(text)
    for secret in secrets:
        w = _words(secret)
        n = min(QUOTE_RUN, len(w))
        if n < 3:
            continue
        runs = {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}
        if runs & {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}:
            return False
    return True


def _filtered(res: dict, stripped: dict, claim_text: str, secrets: list[str]) -> dict:
    """``stripped`` with the checker's rationale (and the part it checked) back, for an agent token on a
    claim with confidential evidence, when they quote none of it (the part checked: only when it is the
    claim's own words)."""
    out = dict(stripped)
    if res.get("rationale") and quotes_none_of(res["rationale"], secrets):
        out["rationale"] = res["rationale"]
    checked = re.sub(r"\[cite:[^\]]*\]", " ", str(res.get("checked") or ""))
    if _words(checked) and " ".join(_words(checked)) in " ".join(_words(claim_text)):
        out["checked"] = res["checked"]
    return out


def _check_view(row: dict, now: tuple[str | None, str | None], external: bool, visible: set[str],
                text_ok: bool, secrets: list[str] | None = None, claim_text: str = "") -> dict | None:
    """The checker's result for a view: members everything; external callers only what concerns
    evidence they see (``visible``), and the rationale and decisive quote only when ``text_ok`` (agent
    tokens on claims without confidential evidence; never guests) and the result is current. An agent
    token on a claim with confidential evidence (``secrets``: that evidence's text) gets the rationale
    only when it quotes none of it (``quotes_none_of``), never the decisive quote; ``cites`` only with
    ``text_ok``."""
    res = row.get("check_result")
    if not res:
        return None
    out = {**res, "stale": check_due(row, *now),
           "checked_at": row.get("checked_at")}
    if not external:
        return out
    # A stale result may speak about evidence that has gone since (perhaps confidential): no text then.
    if text_ok and not out["stale"]:
        pass
    elif secrets is not None and not out["stale"]:
        out = _filtered(out, _strip_text(out), claim_text, secrets)
    else:
        out = _strip_text(out)
    out["items"] = [i for i in out.get("items") or [] if i.get("address") in visible]
    if "vision" in out:
        out["vision"] = [i for i in out["vision"] or [] if i.get("address") in visible]
    decisive = out.get("decisive") or {}
    out["decisive"] = decisive if decisive.get("address") in visible else None
    out["added"] = [a for a in res.get("added") or [] if a in visible]
    # The works the evidence cites (ADR 12 §8) are entries of its paper's reference list: paper text, so
    # only for tokens on claims without confidential evidence, never for guests.
    out["cites"] = [c for c in res.get("cites") or [] if c.get("address") in visible] if text_ok else []
    return _proposal_view(out, res, token=text_ok or secrets is not None)


PROPOSAL_FOR_TOKENS = ("address", "paper_id", "paper_ref", "item_key", "title", "page")


def _proposal_view(out: dict, res: dict, token: bool) -> dict:
    """The checker's proposal for external callers: agent tokens get where it is (they read the item
    through the paper tools, capped when confidential), never its text or rationale; guests nothing."""
    proposal = res.get("proposal")
    out["proposal"] = ({k: proposal.get(k) for k in PROPOSAL_FOR_TOKENS}
                       if proposal and token and not out["stale"] else None)
    if not token:
        out.pop("dismissed", None)
    return out


def _filterable(evidence: list[dict]) -> bool:
    """A claim with confidential evidence that is all paper text: only there can ``quotes_none_of`` tell
    whether the rationale quotes it (confidential sources, images above all, keep it back)."""
    secret = [e for e in evidence if e.get("confidential")]
    return bool(secret) and all(e.get("type", "paper") == "paper" for e in secret)


def confidential_texts(conn, claim_ids: list[str]) -> dict[str, list[str]]:
    """claim id → the text of its evidence from papers its project holds confidentially (for the filter
    of ``_filtered``; never returned to anyone)."""
    if not claim_ids:
        return {}
    rows = conn.execute(
        "SELECT e.claim_id, coalesce(i.text, e.quote) AS text FROM claim_evidence e "
        "JOIN claims c ON c.id = e.claim_id "
        "LEFT JOIN project_papers pp ON pp.project_id = c.project_id AND pp.paper_id = e.paper_id "
        "LEFT JOIN items i ON i.file_id = e.file_id AND i.key = e.item_key "
        "WHERE e.claim_id = ANY(%s::uuid[]) AND coalesce(pp.confidential, true)",
        (list(claim_ids),)).fetchall()
    out: dict[str, list[str]] = {i: [] for i in claim_ids}
    for r in rows:
        out[str(r["claim_id"])].append(r["text"] or "")
    return out


def decorate(conn, rows: list[dict], out: list[dict], *, external: bool = False, guest: bool = True) -> None:
    """Add ``review`` and ``check`` to the claim dicts ``out`` (same order as the DB ``rows``).

    Agent tokens (``external``, not ``guest``) get the checker's rationale for claims whose evidence
    is all non-confidential (they read those papers whole anyway and must learn why a link fails), and
    for claims with confidential evidence when it quotes none of that evidence (``quotes_none_of``);
    guests never get it: it is model text over paper text, and guests read no paper text (ADR 10,
    answer 2). Everyone sees every evidence item's address."""
    anchors = {str(r["anchor_id"]): c.get("anchor") or {} for r, c in zip(rows, out, strict=True)}
    now_of = current(conn, rows, anchors)
    secret = {} if guest or not external else confidential_texts(
        conn, [str(r["id"]) for r, c in zip(rows, out, strict=True) if _filterable(c.get("evidence") or [])])
    people = _people(conn, {r.get("reviewed_by") for r in rows})
    for row, claim in zip(rows, out, strict=True):
        orphaned = (claim.get("anchor") or {}).get("state") == "orphaned"
        now = now_of[str(row["id"])]
        fp = now[0]
        evidence = claim.get("evidence") or []
        visible = {e["address"] for e in evidence}
        text_ok = not guest and not any(e.get("confidential") for e in evidence)
        claim["fingerprint"] = fp
        claim["created_via"] = row.get("created_via") or "user"
        claim["review"] = jsonable({
            "state": row.get("review_state") or "unverified", "status": status_of(row, fp, orphaned),
            "note": row.get("review_note") or "", "by": people.get(str(row.get("reviewed_by"))),
            "at": row.get("reviewed_at"), "self": bool(row.get("review_self")),
            "rule": row.get("review_rule"),
            "original": row.get("review_original")})  # a copy's: reviewed in the original, never current
        quote, secrets = (claim.get("anchor") or {}).get("quote") or "", secret.get(str(row["id"]))
        claim["check"] = jsonable(_check_view(row, now, external, visible, text_ok, secrets, quote))
    _say_what_changed(conn, rows, out, anchors)


def _say_what_changed(conn, rows: list[dict], out: list[dict], anchors: dict[str, dict]) -> None:
    """``review.changed`` (``review_changes``) on every claim whose review the claim moved on from (the
    same for every caller: confidential evidence is listed like open evidence, ADR 10)."""
    from . import review_changes

    moved = [(r, c) for r, c in zip(rows, out, strict=True) if c["review"]["status"] == "changed"]
    found = review_changes.changes(conn, [r for r, _c in moved], anchors)
    for row, claim in moved:
        changed = found.get(str(row["id"])) or {"text": None, "evidence": None}
        claim["review"]["changed"] = changed


def require_person(who: Who) -> None:
    """Verification is a human judgement: signed-in members in the browser, never tokens, share-link
    visitors (signed in or not, ADR 3 §1) or the project chat agent (``Who.is_person``)."""
    if not who.is_person:
        raise AccessError("Only people verify claims; agents can read the states and notes.",
                          "forbidden", 403)
    who.require("commenter")


def current_fingerprint(conn, project_id: str, claim_row: dict) -> str | None:
    from . import anchored

    anchor = anchored.as_json(conn, project_id, [str(claim_row["anchor_id"])])
    return fingerprints(conn, [claim_row], anchor)[str(claim_row["id"])]


def require_seen(seen: str | None, current: str | None, what: str) -> None:
    """A verification or sign-off names the fingerprint the person saw (ADR 3 §6)."""
    if not seen:
        raise AccessError(f"name the fingerprint of the {what} you reviewed", "invalid", 422)
    if seen != current:
        raise AccessError(f"The {what} changed since you opened it; look at it again before deciding.",
                          "moved", 409)


def set_review(conn, who: Who, claim_id: str, state: str, note: str | None = None,
               seen: str | None = None) -> None:
    """Record a person's decision on the claim's current sentence and evidence. ``seen``: the claim
    fingerprint the person reviewed (required for ``verified``/``rejected``; 409 when it moved on)."""
    from . import claims

    require_person(who)
    if state not in STATES:
        raise AccessError(f"state must be one of {', '.join(STATES)}", "invalid", 422)
    row = claims.claim_row(conn, who.project_id, claim_id)
    fp = current_fingerprint(conn, who.project_id, row) if state != "unverified" else None
    if state != "unverified" and fp is None:
        raise AccessError("The claim's passage is orphaned; re-attach it first.", "conflict", 409)
    if state != "unverified":
        require_seen(seen, fp, "claim")
    rule, own = four_eyes.check_review(conn, who.project_id, row, who.user_id, state)
    text = str(note if note is not None else row.get("review_note") or "").rstrip()[:MAX_NOTE]
    if state == "verified" and note is None:
        text = ""  # a fixed claim's old rejection note is done with
    conn.execute(
        "UPDATE claims SET review_state = %s, review_note = %s, reviewed_by = %s, reviewed_at = now(), "
        "review_fingerprint = %s, review_self = %s, review_rule = %s WHERE id = %s",
        (state, text, who.user_id, fp, own, rule, row["id"]))
    seen = sorted(evidence_keys(conn, [str(row["id"])]).get(str(row["id"]), []))
    conn.execute("INSERT INTO claim_review_log (claim_id, state, note, fingerprint, user_id, evidence, "
                 "self_review, review_rule) VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s)",
                 (row["id"], state, text, fp, who.user_id, json.dumps(seen), own, rule))
    if state != "unverified":  # a person's judgement reaches the claim's creator
        notify.record(conn, who, "claim.reviewed", who.project_id,
                      notify.Target("claim", str(row["id"]), str(row["anchor_id"]), text,
                                    detail={"state": state}),
                      notify.hint([row["created_by"]]))
    _ext.publish(conn, who.project_id, "claims", {"claim_id": str(row["id"]), "review": state})


def history(conn, project_id: str, claim_id: str) -> list[dict]:
    from . import claims

    claims.claim_row(conn, project_id, claim_id)
    rows = conn.execute(
        "SELECT l.state, l.note, l.at, l.self_review, l.review_rule, u.id AS user_id, u.display_name, "
        "u.username FROM claim_review_log l "
        "LEFT JOIN users u ON u.id = l.user_id WHERE l.claim_id = %s ORDER BY l.at DESC, l.id DESC LIMIT 50",
        (str(claim_id),)).fetchall()
    return jsonable([dict(r) for r in rows])
