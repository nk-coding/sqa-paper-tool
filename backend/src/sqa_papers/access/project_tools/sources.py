"""Project sources for agents (ADR 2 §10): list, read, search, upload code and data, cite project files, add
and refetch web links, write notes, publish HTML artefacts, set a table's row key, remove. Evidence tools
(``link_evidence``, ``add_claim_evidence``, ``replace_claim_evidence``, ``remove_claim_evidence``) take
source addresses ``src:<key>[@<version>]#<selector>`` and ``file:<path>#<selector>`` without new
parameters.

Open sources come whole (text, and the raw bytes on request); confidential ones only as capped excerpts
charged against the per-user per-source 24 h budget, never raw (``access.budget.source_caps_for``); their
versions' ``meta`` is charged against it too.
Images: open ones as the cited region in PNG (``image_base64``, scaled to ``MAX_IMAGE_SIDE``) with what
vision models said about it; confidential ones only as metadata and locator, never pixels and never
the vision descriptions (they are made from the pixels).
``search_sources`` follows the same rule per hit (:class:`SearchGate`): open sources' snippets as they
are; confidential ones only as capped snippets charged against the same budget, and confidential images
never (their only searchable text is the vision descriptions).
Every call that returns source content is audited with its ``source_id`` and characters. Agents never
mark a source confidential (parity: excluded).
"""

from __future__ import annotations

import base64

from ...sources import artefacts, model, resolve, search, service, web
from .. import budget, visibility
from ..common import AccessError, Viewer
from . import limits
from .common import Result, decode_b64, project, result, tool

MAX_RAW_BYTES = 25 * 1024 * 1024
MAX_IMAGE_SIDE = 2048
MAX_SEARCH_HITS = 50
CONFIDENTIAL_IMAGE = ("Confidential image: agents get its size and the cited rectangle only, no pixels and "
                      "no descriptions; a person checks it in the source viewer.")


@tool("list_sources", "projects:read",
      "The project's sources (evidence beyond papers: code, notes, data, web links; later images, HTML): "
      "key, kind, name, `detail` (where it is from, shown behind the name in brackets), project file path, "
      "head version (`version` = sha prefix, `seq` = v<n>), how many "
      "claims cite it (current / lost), and `confidential` (capped excerpts only).")
def list_sources(conn, viewer: Viewer) -> Result:
    _row, who = project(conn, viewer, manuscript=False)
    return result(who, {"sources": service.list_sources(conn, who), "kinds": resolve.kinds()})


@tool("get_source", "projects:read",
      "One source by key: its versions (newest first) and every evidence row citing it (claim, address, "
      "state current | lost, the previous version and selector when the cited span changed).")
def get_source(conn, viewer: Viewer, source: str) -> Result:
    _row, who = project(conn, viewer, manuscript=False)
    out = service.detail(conn, who, source)
    meter = _meta_meter(conn, viewer, service.get(conn, who, source))
    for version in out.get("versions") or []:
        meter.take(version, "meta")
    res = result(who, {"source": out})
    res.source_charges = [(str(out["id"]), meter.chars)]
    return res


def _meta_meter(conn, viewer: Viewer, row: dict, spent: int = 0) -> budget.Meter:
    """A confidential source's version ``meta`` (titles, columns, counts the resolver extracted) is source
    text: charged against the source's 24 h budget after the ``spent`` characters of this call (ADR 3
    §8). Open sources: counted, never withheld."""
    left = budget.source_remaining(conn, viewer, row)
    return budget.Meter(None if left is None else max(0, left - spent), budget.UNCAPPED.max_chars)


def _image_part(conn, viewer: Viewer, row: dict, who, out: dict, data: dict) -> int:
    """Pixels of an open image's cited region (PNG, base64); a confidential one gets none. Returns the
    characters sent (for the audit)."""
    if not visibility.whole_source_allowed(viewer, row):
        data.pop("vision", None)
        data["note"] = CONFIDENTIAL_IMAGE
        return 0
    got = service.image(conn, who, str(row["id"]), version=out["version"], selector=out["selector"],
                        max_side=MAX_IMAGE_SIDE)
    data.update(image_base64=base64.b64encode(got["png"]).decode(), image_mime="image/png",
                image_size={"width": got["width"], "height": got["height"]})
    return len(data["image_base64"])


def _capped(conn, viewer: Viewer, row: dict, out: dict) -> tuple[list[dict], bool, int]:
    if visibility.whole_source_allowed(viewer, row):
        return out["pieces"], False, len(out["text"] or "")
    kept, truncated, chars = budget.apply_caps(out["pieces"], budget.source_caps_for(conn, viewer, row))
    return kept, truncated, chars


@tool("read_source", "projects:read",
      "Read a source: the whole head version, or `selector` of `version` (sha prefix or v<n>; default the "
      "head). Selectors: code, notes and logs L10-L42 (notes also p:2); CSV/TSV row:3-7, col:f1, cell:4:f1; "
      "JSON key:/rq1/precision; web links p:<n> blocks, s:<n> sentences, sec:<n> sections of the extracted "
      "text (plain-text and code links also L10-L42; cite code by lines); HTML artefacts el:<id>; images "
      "rect:x0,y0,x1,y1 in pixels. Returns numbered `lines` (tables: "
      "line 0 = header, then row numbers) and the `address` to cite (src:<key>@<version>#<selector>). Data "
      "comes as a window (`offset`, `limit`: rows, JSON children or lines; `data.more`) with its structure "
      "in `data`; HTML artefacts also their citable `elements` (static text, what the checker judges). Open "
      "sources come whole (`include_raw`: the bytes as base64; images: the region as PNG in "
      "`image_base64`, at most 2048 px a side, and `vision` = what vision models said about it); "
      "confidential ones as capped excerpts against a 24 h budget, never raw, and images never as pixels.")
def read_source(conn, viewer: Viewer, source: str, selector: str | None = None, version: str | None = None,
                include_raw: bool = False, offset: int = 0, limit: int | None = None) -> Result:
    _row, who = project(conn, viewer, manuscript=False)
    row = service.get(conn, who, source)
    out = service.read(conn, who, source, version=version, selector=selector, offset=offset, limit=limit)
    lines, truncated, chars = _capped(conn, viewer, row, out)
    whole = visibility.whole_source_allowed(viewer, row)  # capped readers get the cut lines, no structure
    data = {k: v for k, v in out.items() if k not in ("pieces", "text") and (whole or k != "data")}
    data.update(lines=lines, truncated=truncated)
    data.update(resolve.for_kind(row["kind"]).extras(model.version(conn, row, version), whole=whole))
    meter = _meta_meter(conn, viewer, row, chars)
    meter.take(data, "meta")
    chars += meter.chars
    if row["kind"] == "image":
        chars += _image_part(conn, viewer, row, who, out, data)
    if truncated and viewer.external:
        data["note"] = "Excerpt capped (confidential source); narrow the selector."
    if include_raw:
        if not visibility.whole_source_allowed(viewer, row):
            raise AccessError("A confidential source never leaves whole: no raw bytes.", "forbidden", 403)
        _r, ver, raw = service.raw(conn, who, source, version)
        if len(raw) > MAX_RAW_BYTES:
            raise AccessError("the version is larger than 25 MB", "too_large", 413)
        data["raw_base64"] = base64.b64encode(raw).decode()
        chars += len(raw)
    res = result(who, data)
    res.source_charges = [(str(row["id"]), chars)]
    return res


class SearchGate:
    """What a token gets of search hits (ADR 2 §8, like ``search_papers`` for papers): hits in open
    sources as they are; hits in confidential ones as capped excerpts — per call at most
    ``EXTERNAL_MAX_SENTENCES`` snippets and ``EXTERNAL_MAX_CHARS`` characters over all confidential
    sources, each snippet charged against its source's per-user 24 h budget. A confidential source whose
    budget is used up gives no hits at all (so searching cannot probe it for free), and a confidential
    image never (its only text is what a vision model said about its pixels)."""

    def __init__(self, conn, viewer: Viewer) -> None:
        self.conn, self.viewer = conn, viewer
        self.caps: dict[str, budget.Caps] = {}     # confidential sources admitted: their caps
        self.charges: dict[str, int] = {}          # source id → characters returned
        self.count = self.chars = 0                # confidential snippets and characters so far
        self.truncated = False

    def admit(self, row: dict) -> bool:
        if visibility.whole_source_allowed(self.viewer, row):
            return True
        if row["kind"] == "image":
            return False
        try:
            self.caps[str(row["id"])] = budget.source_caps_for(self.conn, self.viewer, row)
        except AccessError:
            return False
        return True

    def take(self, hit: search.Hit) -> dict | None:
        sid, out = str(hit.source["id"]), hit.brief()
        caps = self.caps.get(sid)
        if caps is not None:
            left = min(caps.max_chars - self.chars, (caps.remaining or 0) - self.charges.get(sid, 0))
            if self.count >= caps.max_sentences or left <= 1:
                self.truncated = True
                return None
            if len(out["snippet"]) > left:
                out.update(snippet=out["snippet"][:left - 1] + "…", cut=True)
                self.truncated = True
            self.count += 1
            self.chars += len(out["snippet"])
        self.charges[sid] = self.charges.get(sid, 0) + len(out["snippet"])
        return out


@tool("search_sources", "projects:read",
      "Find the units of the project's sources (head versions) that contain all words of `query` (up to 8, "
      "case-insensitive): lines of code, notes and logs (selector L<n>), CSV/TSV data rows (row:<n>, the "
      "cells joined by ' | '), JSON scalar values (key:<pointer>, shown as '<pointer>: <value>'), sentences "
      "of web links (s:<n>; lines L<n> of code links), the innermost matching element of an HTML artefact "
      "(el:<id>, its static text) "
      "and what a vision model said about an image (whole image or rect:…). `kind` or `source` (a key) "
      "narrow the search; `limit` ≤ 50 (default 20). Each hit: `source` key, `kind`, `name`, `unit`, "
      "`selector`, the `address` to cite (src:<key>@<version>#<selector>) and a short `snippet`; read_source "
      "gives the whole unit. Confidential sources give hits only as capped snippets charged against their "
      "24 h budget (`truncated` when the caps cut hits), confidential images none.")
def search_sources(conn, viewer: Viewer, query: str, kind: str | None = None, source: str | None = None,
                   limit: int = search.MAX_HITS) -> Result:
    _row, who = project(conn, viewer, manuscript=False)
    words = search.words_of(query)
    if not words:
        raise AccessError("query is missing", "invalid", 422)
    if kind and kind not in model.KINDS:
        raise AccessError(f"kind must be one of {', '.join(model.KINDS)}", "invalid", 422)
    gate = SearchGate(conn, viewer)
    found = search.search(conn, who, words, limit=max(1, min(int(limit), MAX_SEARCH_HITS)),
                          kinds=[kind] if kind else None, source=source, admit=gate.admit)
    hits = [h for h in map(gate.take, found) if h is not None]
    data = {"query": query, "hits": hits, "truncated": gate.truncated}
    if gate.truncated and viewer.external:
        data["note"] = "Hits in confidential sources are capped; narrow the query or read_source a selector."
    res = result(who, data)
    res.source_charges = list(gate.charges.items())
    return res


@tool("upload_source", "projects:write",
      "Upload a file (`filename`, base64) as a source: code (UTF-8 text ≤ 2 MB) or, by extension, data "
      "(.csv/.tsv tables, .json, logs .log/.txt/.out; ≤ 25 MB here, larger tables through the REST upload "
      "or the project tree) or an image (`.png`, `.jpg`, `.webp` ≤ 20 MB and 50 Mpx; no SVG); a `.html` "
      "name makes an HTML artefact (see publish_artefact). With the `key` of an "
      "uploaded source it becomes that source's new version (evidence follows it: unchanged spans move, "
      "changed ones make their claims `changed`); otherwise a new source. `filename` is the short file name "
      "with its extension last (`AppConfig.kt`: it decides kind and syntax highlighting); repository, commit "
      "and folder go into `detail` (`shop@e581935/backend/config`), shown behind the name in brackets. "
      "Project files: use add_source "
      "or file:<path>#L… addresses instead.")
def upload_source(conn, viewer: Viewer, filename: str, content_base64: str, key: str | None = None,
                  detail: str | None = None) -> Result:
    _row, who = project(conn, viewer, "editor", manuscript=False)
    data = decode_b64(content_base64)
    if viewer.external:
        limits.check_uploads(conn, viewer.user_id, logged_already=False)
    return result(who, {"source": service.upload(conn, who, filename, data, key=key, detail=detail)})


@tool("publish_artefact", "projects:write",
      "Publish an HTML artefact (`html`: one self-contained UTF-8 HTML document ≤ 5 MB, e.g. an interactive "
      "result page; `title`). With the `key` of an HTML source it becomes that source's new version "
      "(evidence follows by element id). People view it in a sandboxed frame without network: inline "
      "scripts and styles run, but every external reference (listed in `external_refs`) is blocked, so "
      "embed images and fonts as data: URLs. Cite elements as src:<key>#el:<id>; the checker judges only "
      "their static text (text your scripts render cannot be judged), so give cited numbers an `id`.")
def publish_artefact(conn, viewer: Viewer, html: str, title: str | None = None,
                     key: str | None = None) -> Result:
    _row, who = project(conn, viewer, "editor", manuscript=False)
    if viewer.external:
        limits.check_uploads(conn, viewer.user_id, logged_already=False)
    return result(who, {"source": artefacts.publish(conn, who, html, title=title, key=key)})


@tool("add_source", "projects:write",
      "Add a source by reference: `project_file` (a project text file such as code/eval.py or a PNG, "
      "JPEG or WebP image, snapshotted now; later edits become new versions when it is cited again or the "
      "checker runs; citing "
      "file:<path>#L10-L42 does the same implicitly) or `url` (a web page: HTML, plain text, Markdown, CSV, "
      "JSON or code ≤ 10 MB, no PDFs: add those as papers). A link is fetched by the server's worker in the "
      "background, usually within seconds; only the URL leaves the house (http/https, public hosts only). "
      "The answer's `fetch.state` is queued; poll get_source until it is done (cite p:<n>, s:<n> or "
      "sec:<n> of its text, lines L10-L42 of code or plain text) or failed (`fetch.error`). A link the "
      "project has already answers that source "
      "(`existing`); use refetch_source for a new snapshot. Fetches count against the upload allowance.")
def add_source(conn, viewer: Viewer, project_file: str | None = None, url: str | None = None) -> Result:
    _row, who = project(conn, viewer, "editor", manuscript=False)
    if bool(project_file) == bool(url):
        raise AccessError("give exactly one of project_file or url", "invalid", 422)
    if url:
        return result(who, {"source": web.add_link(conn, who, url)})
    return result(who, {"source": service.add_project_file(conn, who, project_file)})


@tool("refetch_source", "projects:write",
      "Fetch a web link source again (`source`: its key) in the background. Different bytes make a new "
      "version and the evidence follows it: a cited passage found again unchanged keeps its claims as "
      "they are, a changed one marks them `changed`, a vanished one `lost`. Identical bytes only refresh "
      "the fetch date. Poll get_source for `fetch.state`. Counts against the upload allowance.")
def refetch_source(conn, viewer: Viewer, source: str) -> Result:
    _row, who = project(conn, viewer, "editor", manuscript=False)
    return result(who, {"source": web.refetch(conn, who, source)})


@tool("write_source_note", "projects:write",
      "Write a note (`text`: Markdown ≤ 200 kB, a decision or a rationale; `title`) as a source; with "
      "`source` (a note's key) it becomes that note's new version. Cite it by lines (L3-L5) or paragraphs "
      "(p:2). Notes are verified by people only: the checker never judges them.")
def write_source_note(conn, viewer: Viewer, text: str, title: str | None = None,
                      source: str | None = None) -> Result:
    _row, who = project(conn, viewer, "editor", manuscript=False)
    return result(who, {"source": service.write_note(conn, who, text, name=title, ident=source)})


@tool("remove_source", "projects:write",
      "Remove a source. Its key stays reserved; evidence citing it becomes lost, so those claims show as "
      "changed to the people who reviewed them.")
def remove_source(conn, viewer: Viewer, source: str) -> Result:
    _row, who = project(conn, viewer, "editor", manuscript=False)
    return result(who, service.remove(conn, who, source))


@tool("set_source_row_key", "projects:write",
      "Name the columns (`row_key`: list of header names; empty = none) that identify the rows of a CSV/TSV "
      "source across versions. Evidence on its rows then follows a new version by these keys (a row whose "
      "key is gone is lost); without a key, rows follow by their content. The columns must identify every "
      "row of the head version.")
def set_source_row_key(conn, viewer: Viewer, source: str, row_key: list[str] | None = None) -> Result:
    _row, who = project(conn, viewer, "editor", manuscript=False)
    return result(who, {"source": service.set_row_key(conn, who, source, row_key)})
