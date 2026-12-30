"""The link checker (internal agent): judges whether a claim's evidence supports its sentence.

Per claim it reads the anchored sentence (cite commands stripped), its context (section heading, the
sentences before it in its paragraph, the whole sentence when the claim is part of one: for reading,
never judged) and the text of every evidence item (sentences, captions; confidential papers included —
this is internal, behind the llm-proxy) and asks the judge for ``supports | partly | does_not_support |
cannot_judge`` with a short rationale and the decisive item. When the link does not hold, no person
verified it and the claim cites papers of the project, it looks for better evidence in them
(``access.verify``) and attaches what supports the sentence — as its own change
(``claim_evidence.added_via = 'checker'``, no user). It never removes evidence, and it never touches a
link a person verified (it records its doubt there). When the link is only ``partly`` and no item supports
the sentence alone, an item that supports part of it is judged together with the linked evidence; if the
two support the sentence, the item becomes ``check_result.proposal`` (the decisive shape plus rationale):
people and agents add it with one click or call, or dismiss it (:func:`dismiss_proposal`, the address
goes to ``check_result.dismissed`` and is never proposed or attached again). The checker never adds a
proposal itself.

An evidence sentence that itself cites other work ("[34] showed X") is shown to the judge with a CITES
line naming those works, and the result lists them as ``check_result.cites``
(``references.cited_works``: marker, "Smith et al., 2020", title, the project paper it is, if any). It is
a hint for the reviewer (ADR 12 §8): the verdict rules do not change.

Source evidence (ADR 2) is judged over the snapshot it cites: code with its line numbers, data rows as a
small table with row numbers, JSON values pretty-printed (each item at most ``MAX_ITEM_CHARS``), HTML
artefacts by the static text of the cited element (an element only the page's scripts fill is
``cannot_judge``); notes never reach the judge (people verify them) and lost spans have nothing to
judge. The deterministic number check (``sources.number_check``, over cited data and the text of the
chosen items) caps a ``supports`` at ``partly`` when a number of the sentence matches no cited value at
the sentence's own precision (``check_result.numbers`` = ``{matched, missing}``, ``capped_by: numbers``
when the cap and not the judge made it ``partly``). Images
have no text: only with ``LLM_VISION_MODEL`` the vision judge (``sources.vision``) gets the cited region
and the sentence; its verdicts join the text verdict (the best wins, ``contradicted`` when any refutes)
and are listed in ``check_result.vision``. Without a vision model image evidence is ``cannot_judge``
"images are verified by people". Before a project's run the cited project files are snapshotted, so a
file edited since makes a new version whose changed spans make their claims due.

The result goes to ``claims.check_result`` with the fingerprint it judged (``review.fingerprint``);
the claim's ``status`` follows it. Checks run debounced in the worker (``check_worker``: sweeper →
``claim_check`` job, yielding to interactive chat turns before each model call) and on demand
(``POST …/claims/{id}/check``, the ``request_claim_check`` agent tool).
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

from psycopg.types.json import Jsonb

from .. import db, jobs, llm, llm_priority, papers
from ..access import references, verify
from ..access.common import AccessError
from ..config import settings
from ..sources import names, number_check
from . import _ext, anchored, claims, evidence, latex, refs, review

log = logging.getLogger(__name__)

JOB = "claim_check"
MAX_PER_RUN = 40      # claims checked per job; the rest makes the project due again
MAX_FIX_PAPERS = 3    # cited papers searched for better evidence
MAX_ITEM_CHARS = 4000  # one source span the judge reads; longer ones are cannot_judge "span too long"
_LABEL = {"supported": "supports", "partially": "partly", "refuted": "does_not_support",
          "not_found": "does_not_support"}
_STATUS = {"supports": "supported", "partly": "partial", "does_not_support": "unsupported",
           "cannot_judge": "unchecked"}
_RANK = ("supports", "partly", "does_not_support", "cannot_judge")

SYSTEM_PROMPT = """VERIFY_JUDGE
You check one link in a scientific manuscript: a sentence the author wrote and the evidence items
(sentences, figure or table captions of the cited papers; spans of the project's code with line
numbers; data: table rows with their header, JSON values, log lines; the static text of elements of
HTML pages) linked to it as its support. Use ONLY these items, no outside knowledge. For code, judge
what the code does as written;
comments and names are not evidence of behaviour. For data, numbers must match the cited cells.
Answer with one JSON object and nothing else:
{"label": "supported" | "partially" | "refuted" | "not_found",
 "checked": "<the words of the claim you judged, verbatim>",
 "evidence": ["<item key>", ...],
 "rationale": "<one or two sentences: which part which item (by key) states, which part none states>"}
- supported: the items state what the checked part says (paraphrase is fine; numbers must match).
- partially: some of it is stated, other parts are missing, weaker or narrower.
- refuted: the items state the opposite of the checked part. A detail the claim does not mention, or one
  about something else, is missing information, not a contradiction; when you answer refuted, the
  rationale names the item and the words of the claim it contradicts and says why they cannot both hold.
- not_found: the items do not address it.
In the rationale refer to items by their key and paraphrase them; do not copy their sentences.
List the decisive item first. Keys exactly as given in brackets, at most 3.
The user message may give, before the CLAIM, the SECTION it stands in, the CONTEXT before it in its
paragraph and the whole SENTENCE when the claim is only part of it. Use them only to understand the
claim (what "it", "this" or "they" refers to, which method or field is meant); judge the CLAIM alone:
the evidence must support the claim, not the context.
Citations appear as [cite: <keys>] markers where they stand. A citation supports only the words it is
attached to: the term, name or clause right before the marker (back to the previous marker or clause
boundary) and a general explanation of that term that directly follows it (e.g. after a colon). When
the claim contains a marker, judge only that part. What the authors add of their own — their tool or
setting, what they apply the cited work to, specifics such as "here ...", "in our case ...", "we ..." —
is context and need not appear in the evidence. Without a marker, judge the whole claim. Name the part
you judged in "checked".
Example: "To show that NOTE can be used to evaluate architectural methods, we apply chaos engineering
[cite: k10]: it injects production faults into a running system and checks an invariant, here
convergence." The citation supports "chaos engineering [cite: k10]: it injects production faults into
a running system and checks an invariant"; that the authors use it to evaluate NOTE and that their
invariant is convergence is their own and not judged.
A candidate may be followed by a CITES line: the works its own sentence cites ("[34] = Smith et al.,
2020, <title>"). It may only report what that work found. That is for the reader to know; judge the
candidate's words as usual, the CITES line does not change the label."""


def _candidate(i: dict) -> str:
    if i.get("type") == "source":
        what = i.get("path") or names.full(i.get("name"), i.get("detail"))
        where = f"{what} {i.get('label') or i.get('selector') or 'whole'}"
        if i.get("url"):  # web: "(web, docs.example.org, fetched 2026-12-14, s:3)"
            where = (f"{urlsplit(i['url']).hostname}, fetched {str(i.get('fetched_at') or '?')[:10]}, "
                     f"{i.get('selector') or 'whole page'}")
        return f"[{i['key']}] ({i['kind']}, {where})\n{i['judge_text']}"
    line = f"[{i['key']}] (p. {(i.get('locator') or {}).get('page', '?')}) {i['judge_text']}"
    cites = "; ".join(f"{c['marker']} = {c['name']}" + (f", {c['title']}" if c.get("title") else "")
                      for c in i.get("cites") or [])
    return f"{line}\nCITES: {cites}" if cites else line


MAX_CONTEXT_CHARS = 600  # context before the claim the judge reads (its end, nearest the claim)


def context_lines(text: str, context: dict | None) -> list[str]:
    """The lines before the CLAIM: section heading, the sentences before it in its paragraph and the
    whole sentence when the claim is only part of it — context for reading, never judged."""
    context = context or {}
    heading = latex.strip_cites(context.get("heading") or "")
    before = latex.strip_cites(context.get("before") or "")
    if len(before) > MAX_CONTEXT_CHARS:
        before = before[-MAX_CONTEXT_CHARS:].split(" ", 1)[-1]  # cut at a word
    sentence = latex.mark_cites(context.get("sentence") or "")
    lines = [f"SECTION: {heading}"] if heading else []
    if before:
        lines.append(f"CONTEXT (not judged): {before}")
    if sentence and sentence != text:
        lines.append(f"SENTENCE (the claim is part of it; the rest is context): {sentence}")
    return lines


def _prompt(text: str, items: list[dict], context: dict | None = None) -> list[dict]:
    """The judge's messages; the CLAIM line shows ``context["claim"]`` (the passage with its citations as
    ``[cite: key]`` markers) when given, else ``text``."""
    lines = [_candidate(i) for i in items]
    text = (context or {}).get("claim") or text
    head = "".join(f"{line}\n" for line in context_lines(text, context))
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{head}CLAIM: {text}\n\nCANDIDATES:\n" + "\n".join(lines)}]


NOTES_BY_PEOPLE = "notes are verified by people"
IMAGES_BY_PEOPLE = "images are verified by people (no vision model is configured)"
_REASONS = {"lost": "lost: the cited passage is gone from its paper's analysis or its source; re-attach it",
            "long": "span too long", "people": NOTES_BY_PEOPLE}
_VISION = "vision"  # not a reason: the item goes to the vision judge (sources.vision)


def _judge_text(e: dict) -> tuple[str, str]:
    """(what the judge reads, why it reads nothing): source spans by their resolver, notes never, lost
    evidence (paper or source) never."""
    if e.get("state") == "lost":
        return "", _REASONS["lost"]
    if e.get("type") != "source":
        return (e.get("text") or ""), ""
    from ..sources import resolve

    resolver = resolve.for_kind(e["kind"])
    if resolver.vision:
        from ..sources import vision

        return "", (_VISION if vision.model() else IMAGES_BY_PEOPLE)
    if not resolver.judged:
        return "", _REASONS["people"]
    loc = e.get("locator") or {}
    out = resolver.judge_text(resolve.Span(e.get("selector") or "", e.get("text") or "", loc, "", ""))
    if not out.strip() and resolver.empty_reason:
        return "", resolver.empty_reason  # e.g. an HTML element its page's scripts fill
    return ("", _REASONS["long"]) if len(out) > MAX_ITEM_CHARS else (out, "")


def _decisive(ev: dict, quote: str | None = None) -> dict:
    loc = ev.get("locator") or {}
    quote = quote if quote is not None else ev.get("text")
    if ev.get("type") == "source":
        return {"address": ev["address"], "source_id": str(ev["source_id"]), "source_key": ev["source_key"],
                "selector": ev.get("selector"), "kind": ev.get("kind"),
                "title": names.full(ev.get("name"), ev.get("detail")),
                "locator": loc, "quote": quote}
    return {"address": ev["address"], "paper_id": str(ev["paper_id"]), "paper_ref": ev["paper_ref"],
            "item_key": ev["item_key"], "title": ev.get("title"), "page": loc.get("page"),
            "rects": loc.get("rects") or [], "quote": quote}


def _no_usable(items: list[dict], listed: list[dict]) -> str:
    reasons = {i.get("reason") for i in listed}
    if not items:
        return "No evidence is linked."
    if reasons == {NOTES_BY_PEOPLE}:
        return "The evidence is notes only; notes are verified by people."
    if reasons == {IMAGES_BY_PEOPLE}:
        return "The evidence is images only; images are verified by people (no vision model is configured)."
    if reasons == {NOTES_BY_PEOPLE, IMAGES_BY_PEOPLE}:
        return "The evidence is notes and images only; people verify them."
    if _REASONS["lost"] in reasons:
        return "Cited evidence is lost; re-attach it to the current analysis or version."
    return "The linked evidence has no text to compare."


def _usable(items: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """(items the judge reads, keyed E1…; every item listed with the reason it is not read; image items
    for the vision judge)."""
    usable, listed, pictures = [], [], []
    for n, e in enumerate(items, 1):
        read, reason = _judge_text(e)
        if reason == _VISION:
            pictures.append({**e, "key": f"E{n}"})
            reason = ""
        listed.append({"address": e["address"], "relevant": False, **({"reason": reason} if reason else {})})
        if read.strip():
            usable.append({**e, "key": f"E{n}", "judge_text": read})
    return usable, listed, pictures


def judge(text: str, items: list[dict], background: bool = False, context: dict | None = None) -> dict:
    """``{verdict, contradicted, rationale, decisive, items[, vision]}`` for a sentence and its evidence:
    the text judge over the readable items and, with ``LLM_VISION_MODEL``, the vision judge over each
    image; the verdict is the best of them, ``contradicted`` when any refutes (ADR 2 §6). ``context``
    (``review.surroundings``: heading, sentences before, whole sentence) is for reading only."""
    usable, listed, pictures = _usable(items)
    if not text.strip():
        return {"verdict": "cannot_judge", "rationale": "The sentence is empty.", "decisive": None,
                "items": listed}
    if not usable and not pictures:
        return {"verdict": "cannot_judge", "rationale": _no_usable(items, listed), "decisive": None,
                "items": listed}
    out = _judge_texts(text, usable, listed, background, context) if usable else None
    if not pictures:
        return out
    from ..sources import vision

    return _with_vision(out, vision.judge(text, pictures, background), pictures, listed)


def _judge_texts(text: str, usable: list[dict], listed: list[dict], background: bool,
                 context: dict | None = None) -> dict:
    if background:
        llm_priority.yield_to_turns()
    raw = llm.chat_completion(_prompt(text, usable, context), model=settings.llm_model, json_object=True,
                              max_tokens=600)
    by_key = {e["key"]: e for e in usable}
    verdict = verify.parse_verdict(raw, set(by_key))
    chosen = [by_key[k] for k in verdict["evidence"]]
    verdict, numbers = _numbers_checked(verdict, checked_scope(verdict.get("checked"), text), usable, chosen)
    relevant = {e["address"] for e in chosen}
    return {"verdict": _LABEL.get(verdict["label"], "does_not_support"),
            "contradicted": verdict["label"] == "refuted", "rationale": verdict.get("rationale") or "",
            **({"checked": verdict["checked"]} if verdict.get("checked") else {}),
            "decisive": _decisive(chosen[0]) if chosen else None,
            "items": [{**i, "relevant": i["address"] in relevant} for i in listed],
            **({"numbers": {k: numbers[k] for k in ("matched", "missing")}} if numbers else {}),
            **({"capped_by": "numbers"} if verdict.get("capped_by") else {})}


def _flat(text: str) -> str:
    """Lower case, citation markers and the space before punctuation dropped, whitespace collapsed."""
    return re.sub(r"\s+([.,;:!?])", r"\1", " ".join(_CITE_MARK.sub(" ", text or "").split())).lower()


_CITE_MARK = re.compile(r"\[cite:[^\]]*\]")


def checked_scope(checked: str | None, text: str) -> str:
    """What the number check compares: the part of the claim the judge says it checked (what its
    citation supports) when that is really a part of the claim, else the whole claim — numbers the
    authors add of their own are not the cited work's."""
    part = _flat(checked or "")
    return part if part and part in _flat(text) else text


def _numbers_checked(verdict: dict, text: str, usable: list[dict],
                     chosen: list[dict]) -> tuple[dict, dict | None]:
    """Number checks on a verdict: the deterministic one (ADR 2 §6) over the cited data spans first,
    then ``verify.apply_number_check`` over the chosen items' text, unless they are all data (checked
    already); numbers the data matched count as found there. The report (``{matched, missing}``) covers
    both, so a reviewer sees a number the evidence lacks apart from the judge's rationale."""
    spans = [e.get("text") or "" for e in usable if e.get("type") == "source" and e.get("kind") == "data"]
    numbers = number_check.check(text, spans) if spans else None
    capped = number_check.apply(verdict, numbers)
    if capped is not verdict:
        capped = {**capped, "capped_by": "numbers"}
    if numbers and all(e.get("kind") == "data" for e in chosen):
        return capped, numbers
    found = tuple(numbers["matched"]) if numbers else ()
    chosen_text = " ".join(e.get("text") or "" for e in chosen)
    return (verify.apply_number_check(capped, text, chosen_text, found),
            verify.number_report(text, chosen_text, found) or numbers)


def _with_vision(out: dict | None, seen: list[dict], pictures: list[dict], listed: list[dict]) -> dict:
    """The text verdict (``out``, None without readable items) joined with the vision verdicts."""
    answered = [{**v, "verdict": _LABEL[v["label"]]} for v in seen if not v.get("error")]
    vision = [{k: v.get(k) for k in ("address", "region", "model", "label", "description", "rationale",
                                     "error")} for v in seen]
    for v in vision:
        v["label"] = _LABEL.get(v["label"]) if v.get("label") else None
    candidates = ([("text", out)] if out else []) + [("vision", v) for v in answered]
    if not candidates:
        return {"verdict": "cannot_judge", "rationale": "The vision model gave no answer.", "decisive": None,
                "items": listed, "vision": vision}
    source, best = min(candidates, key=lambda c: _RANK.index(c[1]["verdict"]))
    by_address = {p["address"]: p for p in pictures}
    relevant = {v["address"] for v in answered if v["label"] != "not_found"}
    items = out["items"] if out else listed
    result = {"verdict": best["verdict"], "vision": vision,
              "contradicted": bool(out and out.get("contradicted")) or any(v["label"] == "refuted"
                                                                          for v in answered),
              "items": [{**i, "relevant": i["relevant"] or i["address"] in relevant} for i in items],
              **({"numbers": out["numbers"]} if out and out.get("numbers") else {}),
              **({"capped_by": out["capped_by"]} if out and out.get("capped_by") else {}),
              **({"checked": out["checked"]} if out and out.get("checked") else {})}
    if source == "text":
        return {**result, "rationale": out["rationale"], "decisive": out["decisive"]}
    rationale = f"Vision model {best['model']}: {best['rationale']}".strip()
    return {**result, "rationale": rationale,
            "decisive": _decisive(by_address[best["address"]], best["description"])}


def _cited_papers(conn, project_id: str, row: dict) -> list[dict]:
    keyed = refs.keys_to_papers(conn, project_id, list(row["cite_keys"] or []))
    found = (papers.get(conn, i) for i in dict.fromkeys(keyed.values()))
    return [p for p in found if p and p["state"] == "ready" and p.get("current_file_id")][:MAX_FIX_PAPERS]


Hit = tuple[dict, dict]  # (paper, verify evidence with the judge's rationale)


def find_better(text: str, cited: list[dict], have: set[str], background: bool,
                found: dict[str, list[dict]] | None = None) -> tuple[Hit | None, Hit | None]:
    """(an item of a cited paper that supports the sentence alone, the first that supports part of it),
    neither linked yet nor in ``have``. ``found`` (paper id → search hits, :func:`search_cited`) spares
    the searches."""
    partial: Hit | None = None
    for paper in cited:
        if background:
            llm_priority.yield_to_turns()
        hits = (found or {}).get(str(paper["id"]))
        try:
            res = verify.verify(dict(paper), str(paper["current_file_id"]), text, candidates=hits)
        except Exception:  # noqa: BLE001 - a failed search only means no fix
            log.warning("evidence search for a claim failed in %s", paper["ref"], exc_info=True)
            continue
        hits = [e for e in res.get("evidence") or [] if e["address"] not in have]
        if not hits:
            continue
        hit = (paper, {**hits[0], "rationale": res.get("rationale") or ""})
        if res.get("label") == "supported":
            return hit, partial
        if res.get("label") == "partially" and partial is None:
            partial = hit
    return None, partial


def _as_item(paper: dict, hit: dict) -> dict:
    """A verify hit in the shape of linked paper evidence (``evidence.for_claims``)."""
    return {"type": "paper", "address": hit["address"], "paper_id": str(paper["id"]),
            "paper_ref": paper["ref"], "item_key": hit["key"], "title": paper.get("title"), "state": "ok",
            "text": hit.get("quote"),
            "locator": {"page": hit.get("page"), "rects": hit.get("rects") or []}}


def propose(text: str, items: list[dict], partial: Hit, background: bool,
            context: dict | None) -> dict | None:
    """The part-supporting item as a proposal when, judged together with the linked evidence, the
    sentence is supported (``decisive`` shape plus the judge's rationale); else None."""
    item = _as_item(*partial)
    try:
        together = judge(text, [*items, item], background, context)
    except Exception:  # noqa: BLE001 - no proposal then
        log.warning("judging a proposal for %s failed", item["address"], exc_info=True)
        return None
    if together["verdict"] != "supports":
        return None
    return {**_decisive(item), "rationale": together.get("rationale") or ""}


def _inputs(project_id: str, claim_id: str) -> dict | None:
    """What the check judges, read in one short transaction (None: orphaned or gone)."""
    with db.connection() as conn:
        try:
            row = claims.claim_row(conn, project_id, claim_id)
        except AccessError:
            return None
        anchor = anchored.resolve(conn, str(row["anchor_id"]))
        if anchor.get("state") == "orphaned":
            return None
        items = evidence.for_claims(conn, [str(row["id"])]).get(str(row["id"]), [])
        quote = anchor.get("quote") or ""
        around = review.surroundings(conn, [anchor]).get(str(anchor.get("id"))) or {"sentence": quote}
        cites = references.cited_works(conn, project_id, items)  # ADR 12 §8: named, never judged on
        items = [{**e, "cites": [c for c in cites if c["address"] == e.get("address")]} for e in items]
        return {"row": row, "quote": quote, "items": items, "cites": cites, "sentence": around["sentence"],
                "context": around,
                "keys": review.evidence_keys(conn, [str(row["id"])]).get(str(row["id"]), []),
                "cited": _cited_papers(conn, project_id, row)}


def _apply_fix(project_id: str, claim_id: str, result: dict, found: tuple[dict, dict]) -> str | None:
    paper, hit = found
    with db.connection() as conn:
        try:
            added = evidence.attach(conn, claim_id, str(paper["id"]), hit["key"], via="checker")
        except AccessError:
            return None
        prefix = f"{added['paper_id']}#{added['item_key']}="  # the key names the file (review.evidence_keys)
        keys = review.evidence_keys(conn, [str(claim_id)])[str(claim_id)]
        key = next(k for k in keys if k.startswith(prefix))
    item = {"address": added["address"], "paper_id": added["paper_id"], "paper_ref": added["paper_ref"],
            "item_key": added["item_key"], "title": paper.get("title"),
            "locator": {"page": hit.get("page"), "rects": hit.get("rects")}, "text": hit.get("quote")}
    result.update(verdict="supports", contradicted=False, decisive=_decisive(item),
                  rationale=(hit["rationale"] + " The checker linked this evidence.").strip(),
                  previous=result.get("verdict"))
    result["items"] = [*result["items"], {"address": added["address"], "relevant": True}]
    return key


def judge_claim(project_id: str, claim_id: str, *, background: bool = False) -> dict | None:
    """First step of a check: the judge's verdict on the linked evidence (chat model only)."""
    data = _inputs(project_id, claim_id)
    if data is None:
        return None
    text = latex.strip_cites(data["quote"])
    context = {**data["context"], "claim": latex.mark_cites(data["quote"])}  # the cites where they stand
    try:
        result = judge(text, data["items"], background, context)
    except Exception as exc:  # noqa: BLE001 - recorded on the claim
        log.warning("link check of claim %s failed", claim_id, exc_info=True)
        result = {"verdict": "cannot_judge", "rationale": "", "decisive": None, "items": [],
                  "error": f"{type(exc).__name__}: {exc}"}
    if data["cites"]:
        result["cites"] = data["cites"]  # the works the evidence itself cites: a hint, not a verdict
    # A person's "verified" stands: the checker records its doubt but does not change that link.
    fixable = data["row"].get("review_state") != "verified"
    wants_fix = (result["verdict"] != "supports" and bool(data["cited"]) and fixable
                 and not result.get("error"))
    return {"id": claim_id, "data": data, "text": text, "result": result, "wants_fix": wants_fix,
            "context": context}


def search_cited(judged: list[dict], background: bool) -> dict[str, dict[str, list[dict]]]:
    """Second step for the claims that want a fix: search their cited papers, all queries embedded in
    one request first, so a run asks the server for chat, then embeddings, then reranks, then chat
    again instead of switching models for every claim (docs/develop/llm-calls.md)."""
    todo = [j for j in judged if j["wants_fix"]]
    if not todo:
        return {}
    if background:
        llm_priority.yield_to_turns()
    llm.embed_queries([j["text"] for j in todo])
    out: dict[str, dict[str, list[dict]]] = {}
    for j in todo:
        out[j["id"]] = {str(p["id"]): hits for p in j["data"]["cited"]
                        if (hits := _search(p, j["text"])) is not None}
    return out


def _search(paper: dict, text: str) -> list[dict] | None:
    """Candidates of one cited paper; ``None`` on failure (``find_better`` then searches itself)."""
    try:
        with db.connection() as conn:
            return verify.search_candidates(conn, str(paper["current_file_id"]), text)
    except Exception:  # noqa: BLE001 - a failed search only means no prefetched candidates
        log.warning("evidence search for a claim failed in %s", paper["ref"], exc_info=True)
        return None


def finish_claim(project_id: str, judged: dict, background: bool,
                 found: dict[str, list[dict]] | None = None) -> dict:
    """Last step: look for better evidence when the link does not hold, then store the result."""
    data, text, result = judged["data"], judged["text"], judged["result"]
    keys, added = list(data["keys"]), []
    dismissed = list((data["row"].get("check_result") or {}).get("dismissed") or [])
    if judged["wants_fix"]:
        have = {e["address"] for e in data["items"]} | set(dismissed)
        better, partial = find_better(text, data["cited"], have, background, found)
        key = _apply_fix(project_id, judged["id"], result, better) if better else None
        if key:
            keys.append(key)
            added.append(result["decisive"]["address"])
        elif partial and result["verdict"] == "partly":
            result["proposal"] = propose(text, data["items"], partial, background, judged.get("context"))
    if dismissed:
        result["dismissed"] = dismissed
    result.update(added=added, checked_at=datetime.now(UTC).isoformat(), sentence=text,
                  context_fp=review.context_fingerprint(data["context"]))
    _store(project_id, judged["id"], result, review.fingerprint(data["quote"], keys, data["sentence"]))
    return result


def check_claim(project_id: str, claim_id: str, *, background: bool = False) -> dict | None:
    """Judge the claim now and store the result (model calls run without a pooled connection)."""
    judged = judge_claim(project_id, claim_id, background=background)
    return None if judged is None else finish_claim(project_id, judged, background)


def _store(project_id: str, claim_id: str, result: dict, fp: str) -> None:
    with db.connection() as conn:
        conn.execute(
            "UPDATE claims SET check_result = %s, check_fingerprint = %s, checked_at = now(), status = %s, "
            "verified_at = now() WHERE id = %s",
            (Jsonb(result), fp, "error" if result.get("error") else _STATUS[result["verdict"]],
             str(claim_id)))
        _ext.publish(conn, project_id, "claims", {"claim_id": str(claim_id), "check": result["verdict"]})


def dismiss_proposal(conn, who, claim_id: str) -> dict:
    """Drop the checker's proposal of a claim; its address is never proposed or attached again. Share-link
    guests never see proposals, so they cannot dismiss one."""
    if who.share_link_id:
        raise AccessError("Share-link guests do not see the checker's proposals", "forbidden", 403)
    row = claims.claim_row(conn, who.project_id, claim_id)
    res = dict(row.get("check_result") or {})
    proposal = res.get("proposal")
    if not proposal:
        raise AccessError("The checker proposes no evidence for this claim", "not_found", 404)
    res.update(proposal=None, dismissed=[*(res.get("dismissed") or []), proposal["address"]])
    conn.execute("UPDATE claims SET check_result = %s WHERE id = %s", (Jsonb(res), str(claim_id)))
    _ext.publish(conn, who.project_id, "claims", {"claim_id": str(claim_id)})
    return {"claim": str(claim_id), "dismissed": proposal["address"]}


def due_claims(conn, project_id: str) -> list[str]:
    """Claims whose passage, sentence, context or evidence changed since their last check (orphans
    wait; ``review.check_due``)."""
    rows = conn.execute("SELECT id, anchor_id, check_fingerprint, check_result->'context_fp' AS context_fp "
                        "FROM claims WHERE project_id = %s AND deleted_at IS NULL ORDER BY created_at, id",
                        (str(project_id),)).fetchall()
    anchors = anchored.as_json(conn, project_id, [str(r["anchor_id"]) for r in rows])
    now = review.current(conn, rows, anchors)
    return [str(r["id"]) for r in rows if review.check_due(r, *now[str(r["id"])])]


def _announce(project_id: str, claim_ids: list[str]) -> None:
    """Tell the views the checker is on these claims now: they reload them and show "re-checking…"
    until the verdict's own event arrives."""
    with db.connection() as conn:
        for claim_id in claim_ids:
            _ext.publish(conn, project_id, "claims", {"claim_id": str(claim_id), "check": "running"})


def check_project(project_id: str, claim_ids: list[str] | None = None, *, background: bool = True) -> dict:
    """Check the given claims (always) or every due claim of the project."""
    from ..sources import project_files

    project_files.snapshot_project(project_id)  # cited project files edited since: new versions follow
    with db.connection() as conn:
        todo = list(dict.fromkeys(claim_ids)) if claim_ids else due_claims(conn, project_id)
    _announce(project_id, todo[:MAX_PER_RUN])
    # In phases, so the run's model requests come grouped by model: all judgements (chat), then the
    # searches for better evidence (embeddings, reranks), then their verdicts (chat).
    judged = [j for j in (judge_claim(project_id, c, background=background) for c in todo[:MAX_PER_RUN])
              if j is not None]
    found = search_cited(judged, background)
    done = [finish_claim(project_id, j, background, found.get(j["id"])) for j in judged]
    if len(todo) > MAX_PER_RUN:
        with db.connection() as conn:  # the rest: due again at the next sweep
            conn.execute("UPDATE projects SET claims_changed_at = now() WHERE id = %s", (str(project_id),))
    return {"checked": len(done), "remaining": max(0, len(todo) - MAX_PER_RUN)}


def enqueue(project_id: str, claim_ids: list[str] | None = None, conn=None) -> int | None:
    """Queue a check job; a project sweep is not queued twice (an explicit claim list always is)."""
    payload = {"project_id": str(project_id), "claim_ids": [str(c) for c in claim_ids or []]}
    if not claim_ids:
        sql = ("SELECT id FROM jobs WHERE kind = %s AND status = 'queued' AND payload->>'project_id' = %s "
               "AND coalesce(jsonb_array_length(payload->'claim_ids'), 0) = 0 LIMIT 1")
        if conn is not None:
            found = conn.execute(sql, (JOB, str(project_id))).fetchone()
        else:
            with db.connection() as c:
                found = c.execute(sql, (JOB, str(project_id))).fetchone()
        if found:
            return None
    return jobs.enqueue(JOB, payload, conn=conn)


# ── debounced sweeps (the worker's ``check_worker`` thread calls ``sweep_once``) ──

DEBOUNCE = 8.0
MAX_DELAY = 60.0

_CHANGED = "greatest(p.updated_at, coalesce(p.claims_changed_at, p.updated_at))"
_SWEPT = "coalesce(p.claims_checked_at, '-infinity'::timestamptz)"
_CLAIM_SQL = f"""
UPDATE projects SET claims_checked_at = now()
WHERE id = (
    SELECT p.id FROM projects p
    WHERE {_CHANGED} > {_SWEPT} AND p.deleted_at IS NULL
      AND ({_CHANGED} <= now() - make_interval(secs => %(debounce)s)
           OR coalesce(p.claims_checked_at, p.created_at) <= now() - make_interval(secs => %(max)s))
      AND EXISTS (SELECT 1 FROM claims c WHERE c.project_id = p.id AND c.deleted_at IS NULL)
    ORDER BY {_CHANGED} LIMIT 1 FOR UPDATE SKIP LOCKED)
RETURNING id
"""


def sweep_once(debounce: float = DEBOUNCE, max_delay: float = MAX_DELAY) -> list[str]:
    """Queue a check for every due project (see ``check_worker``); returns their ids."""
    out: list[str] = []
    while len(out) < 50:
        with db.connection() as conn:
            row = conn.execute(_CLAIM_SQL, {"debounce": debounce, "max": max_delay}).fetchone()
            if row is None:
                break
            enqueue(str(row["id"]), conn=conn)
            out.append(str(row["id"]))
    return out


@jobs.handler(JOB, model="chat")
def _handle(payload: dict) -> dict:
    return check_project(payload["project_id"], payload.get("claim_ids") or None, background=True)
