# ADR 2: Validation beyond papers: project sources and validation groups

Status: accepted (2026-12-14; proposed the same day, answers recorded below). Built in phases, see "Build plan".
*Since [ADR 10](0010-confidential-protects-the-pdf) (2026-12-20)* a confidential source keeps only its
content inside: share-link guests list it and see its evidence by address, git and reports carry it
by address (the report with "excerpt withheld (confidential)"); the tables below show the rule as
first decided.

> The author's earlier validation tool (files not provided yet) may refine this ADR: its report
> layout, its grouping and its states should be compared with the ones below before acceptance.

A claim (one manuscript sentence) can cite evidence of six new kinds besides paper items: **code**,
**data/results**, **web links**, **notes**, **images** and **HTML artefacts** provided by agents. All
of them live in a project-level **Sources** area. Each source is stored as immutable, content-hashed
**versions**, and evidence addresses a span of one version: `src:<key>@<version>#<selector>`. The
checker judges source evidence the way it judges paper evidence, over the snapshotted content. The
claim fingerprint covers the cited content, so a new version that changes a cited span marks the
claim `changed`. Claims also join named **validation groups**. A group has progress counts, a
person's **sign-off** (it turns `changed` when any member changes) and an exportable **validation
report**. Agents can create sources and groups and assign claims, but only people verify and sign off.

## Context

- Today evidence is only `<paper ref>#<item key>` (`claim_evidence`, PK `(claim_id, paper_id,
  item_key)`; [Claim verification](../claim-verification)). Many sentences of an empirical paper rest
  on something else: the evaluation script, a results CSV, a log, a vendor's web page, a plot, an
  interactive result page an agent built, or a decision recorded in a meeting. These sentences end up
  unsupported or get dismissed, and nothing tells the author when the code or the numbers change
  under them.
- A paper's claims fall into units the author is accountable for (an RQ, the threats to validity, the
  numbers of the evaluation). Today the Verify queue is flat, so there is no "RQ1 is done" and nothing
  to hand to reviewers or to add to a replication package.
- Constraints that carry over unchanged: nothing but identifiers and titles leaves the house; agent
  tokens get open material whole and confidential material only as capped excerpts; share-link guests
  never see confidential material; every claim cites a location carrying its version; VLM output never
  overwrites the text layer; closed by default; only people verify; agent parity; Apache-2.0.

## Decision

### 1. Source kinds

| Kind | Formats | Origins | Who judges |
|---|---|---|---|
| `code` | any UTF-8 text file ≤ 2 MB; language from the extension | upload, project file | checker + people |
| `data` | CSV/TSV ≤ 50 MB, JSON ≤ 20 MB, logs (`.log`, `.txt`, `.out`) ≤ 20 MB | upload, project file | checker (with a deterministic number check) + people |
| `web` | `text/html`, `text/plain`, `text/markdown`, `text/csv`, `application/json`, body ≤ 10 MB | URL, fetched at attach time | checker + people |
| `note` | Markdown ≤ 200 kB, written in the tool | note | **people only** (the checker answers `cannot_judge`) |
| `image` | PNG, JPEG, WebP ≤ 20 MB, ≤ 50 Mpx (no SVG in v1) | upload, project file | vision judge **only if `LLM_VISION_MODEL` is set**, else people only |
| `html` | one self-contained HTML document ≤ 5 MB | agent artefact (tool), upload | checker over its static text + people |

A **project file** source refers to a file of the project tree (for example `code/eval.py`, pushed by
git). The project file stays the editable thing; the source records versions of it. Bulk code goes
into the tree through git, and then its files are cited (see the `file:` alias below). The tool never
executes, imports, builds or language-serves an uploaded or fetched file.

### 2. Evidence addresses

Paper evidence keeps `<paper ref>#<item key>` with its `{page, rects}` locator. Source evidence uses
the same shape:

```
src:<key>@<version>#<selector>      stored and shown form
src:<key>#<selector>                input: the head version at attach time
file:<path>[@<version>]#<selector>  input alias: cites a project file (registers it as a source once)
```

- `<key>` is project-unique, derived from the name (`eval.py` → `eval-py`), with the item-key
  convention `-2`, `-3` for repeats. It is immutable and stays reserved after removal, like a paper's
  BibTeX key.
- `<version>` is the first 12 hex digits of the version's content sha256, so it checks itself. The UI
  also shows `v3` (the sequence number). `@v3` is accepted as input.
- No `#<selector>` cites the whole source.

| Selector | Kinds | Example | Locator (`locator` in API shapes) |
|---|---|---|---|
| `L<a>` / `L<a>-L<b>` | code, data (logs), note | `src:eval-py@3f2a9c1b04de#L10-L42` | `{kind: "lines", start, end}` |
| `row:<a>[-<b>]` (1-based data rows, header excluded) | data (CSV/TSV) | `src:results-csv@…#row:3-7` | `{kind: "rows", start, end}` |
| `col:<name\|n>` | data (CSV/TSV) | `#col:f1` | `{kind: "rows", cols: […]}` |
| `cell:<row>:<name\|n>` | data (CSV/TSV) | `#cell:4:f1` | `{kind: "rows", start, end, cols}` |
| `key:<JSON pointer>` (RFC 6901) | data (JSON) | `#key:/rq1/precision` | `{kind: "pointer", path}` |
| `p:<n>`, `s:<n>`, `sec:<n>` | web, note | `src:vendor-docs@…#s:14` | `{kind: "passage", start, end}` (offsets in the text layer) |
| `rect:<x0>,<y0>,<x1>,<y1>` (pixels, top-left origin, like PDF rects) | image | `src:fig-ablation@…#rect:120,40,380,220` | `{kind: "rect", rects: [[x0,y0,x1,y1]], unit: "px"}` |
| `el:<id>` | html | `src:rq1-explorer@…#el:table-summary` | `{kind: "element", id}` |

One parser (`sources/address.py`) serves the tools, the REST routes, the sidecar and the report. The
existing `evidence.split_address` sends `src:` and `file:` to it, so every evidence tool
(`link_evidence`, `add_claim_evidence`, `replace_claim_evidence`, `remove_claim_evidence`) takes
source addresses without new parameters.

### 3. Snapshots, versions and citable units

A **version** is immutable: the raw bytes in the blob store (`blobs.py`, generalised from `.pdf`
to any content type), their sha256, and for some kinds an extracted **text layer**. Resolving a
selector against a version gives `{text, locator, span_sha256}`. `span_sha256` hashes the
*normalised* cited content: line endings and trailing whitespace for text, cells joined canonically
for rows, canonical JSON (sorted keys) for pointers, collapsed whitespace for passages, and decoded
RGBA pixels of the region for images, so re-encoding the same picture changes nothing.

| Kind | Snapshot | New version when | Text layer (the truth) | Following a new version |
|---|---|---|---|---|
| code, project file | the file's text at that moment | the file's sha256 changed. The check sweeper snapshots cited project files when the project has been quiet for 8 s (the same debounce as the checker) | the lines themselves | line diff (diff-match-patch); a range follows if both ends map |
| code, upload | the bytes | re-upload under the same key | the lines | as above |
| data CSV/TSV | the bytes; `meta`: dialect, header, rows, columns | re-upload, or the project file changed | none stored; rows are parsed from the bytes on demand (limits below) | by the source's `row_key` column(s) if set, else by index; columns by header name |
| data JSON | the bytes | same | none; pointers resolve on demand | same pointer |
| data log | the bytes | same | the lines | line diff |
| web | the response body plus `meta`: final URL, status, content type, ETag, `fetched_at` | *Refetch* (person or tool) returns different bytes; identical bytes only update `fetched_at` | main text extracted with `lxml` (BSD, already a dependency): headings → `sec:`, blocks → `p:`, sentences → `s:` as in papers | quote relocation with the anchor scoring ([Anchors](../anchors#resolving): quote 50, prefix 20, suffix 20, the same thresholds) |
| note | the Markdown | every save (debounced 2 s) | paragraphs `p:`, lines `L` | line diff |
| image | the bytes; `meta`: width, height | re-upload, or the project file changed | **none** (VLM descriptions go to `source_vision`, never into the text layer) | same rect if the dimensions are equal, else lost |
| html | the document | re-publish under the same key | static text of every element with an `id` (scripts and styles dropped, nothing executed), plus the whole document's text | same `id` |

**Evidence follows the head.** When a source gets a new version, the `source_follow` job maps every
evidence row that cites the source onto the new version:

| Outcome | Stored | Effect on the claim |
|---|---|---|
| maps, same `span_sha256` | version and selector advance silently | none: the fingerprint is equal |
| maps, different content | version, selector and new `span_sha256`; `prev_version_id` and `prev_selector` keep the old ones for the diff | fingerprint differs → `changed`, and the checker re-judges the new content |
| does not map (lines deleted, row or element gone, image resized) | `state = 'lost'`, stays pinned to its last version | fingerprint differs → `changed`; the item is `cannot_judge` until a person re-attaches it |

A claim's evidence therefore always describes the current state of its sources, and the reviewer sees
what moved.

### 4. Data model

Migration numbers are assigned at merge; the outline below uses the next free ones.

```sql
-- NNN_sources.sql (next free number at build time)
CREATE TABLE sources (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    key             text NOT NULL,                  -- address id, never reused
    kind            text NOT NULL CHECK (kind IN ('code', 'data', 'web', 'note', 'image', 'html')),
    format          text NOT NULL,                  -- 'python', 'csv', 'json', 'log', 'png', 'markdown', ...
    name            text NOT NULL,                  -- file name, page title, note title
    origin          text NOT NULL CHECK (origin IN ('upload', 'project_file', 'url', 'artefact', 'note')),
    project_file_id uuid REFERENCES project_files(id) ON DELETE SET NULL,
    url             text,                           -- web: as entered (≤ 2048 chars)
    confidential    boolean NOT NULL,
    settings        jsonb NOT NULL DEFAULT '{}',    -- csv: delimiter, header, row_key
    head_version_id uuid,                           -- FK added below
    created_by      uuid REFERENCES users(id) ON DELETE SET NULL,
    created_via     text NOT NULL CHECK (created_via IN ('user', 'guest', 'token', 'agent', 'checker', 'git')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    removed_at      timestamptz,                    -- hidden; key reserved; cited versions kept
    UNIQUE (project_id, key)
);
CREATE TABLE source_versions (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id   uuid NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    seq         integer NOT NULL,
    sha256      text NOT NULL,                      -- of the bytes; the address version = first 12 hex
    size        bigint NOT NULL,
    mime        text NOT NULL,
    text_layer  jsonb,                              -- web/note/html units {key|id, text, start, end}; NULL otherwise
    meta        jsonb NOT NULL DEFAULT '{}',        -- web fetch facts, image size, data shape
    created_by  uuid REFERENCES users(id) ON DELETE SET NULL,
    created_via text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_id, seq), UNIQUE (source_id, sha256)
);
ALTER TABLE sources ADD FOREIGN KEY (head_version_id) REFERENCES source_versions(id);
-- VLM output, separate from the text layer (invariant): one row per region and model.
CREATE TABLE source_vision (
    version_id  uuid NOT NULL REFERENCES source_versions(id) ON DELETE CASCADE,
    region      text NOT NULL DEFAULT '',           -- '' whole image, else 'rect:x0,y0,x1,y1'
    model       text NOT NULL,
    description text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (version_id, region, model)
);
-- Source evidence beside claim_evidence (paper evidence untouched).
CREATE TABLE claim_source_evidence (
    claim_id        uuid NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    source_id       uuid NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    selector        text NOT NULL DEFAULT '',        -- '' = whole source; in terms of version_id
    version_id      uuid NOT NULL REFERENCES source_versions(id),
    span_sha256     text,                            -- normalised cited content at version_id
    state           text NOT NULL DEFAULT 'current' CHECK (state IN ('current', 'lost')),
    prev_version_id uuid REFERENCES source_versions(id),
    prev_selector   text,
    note            text NOT NULL DEFAULT '',
    added_by        uuid REFERENCES users(id) ON DELETE SET NULL,
    added_via       text NOT NULL DEFAULT 'user',
    added_at        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (claim_id, source_id, selector)
);
ALTER TABLE audit_log ADD COLUMN source_id uuid;
CREATE INDEX audit_log_source_budget_idx ON audit_log (token_id, source_id, at);

-- NNN_validation_groups.sql (next free number at build time)
CREATE TABLE validation_groups (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id          uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name                text NOT NULL,
    description         text NOT NULL DEFAULT '',
    position            integer NOT NULL,
    signoff_state       text NOT NULL DEFAULT 'none' CHECK (signoff_state IN ('none', 'signed')),
    signoff_fingerprint text,
    signoff_note        text NOT NULL DEFAULT '',
    signed_by           uuid REFERENCES users(id) ON DELETE SET NULL,
    signed_at           timestamptz,
    created_by          uuid REFERENCES users(id) ON DELETE SET NULL,
    created_via         text NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX validation_groups_name ON validation_groups (project_id, lower(name));
CREATE TABLE validation_group_log (               -- every sign-off and revoke
    id bigserial PRIMARY KEY, group_id uuid NOT NULL REFERENCES validation_groups(id) ON DELETE CASCADE,
    state text NOT NULL, note text NOT NULL DEFAULT '', fingerprint text, members jsonb NOT NULL,
    user_id uuid REFERENCES users(id) ON DELETE SET NULL, at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE claims ADD COLUMN group_id uuid REFERENCES validation_groups(id) ON DELETE SET NULL;
-- What a review saw (addresses with versions): for the report and the "changed" diff.
ALTER TABLE claim_review_log ADD COLUMN evidence jsonb;
```

`evidence.for_claims` returns the union of both evidence tables in one item shape, with
`{address, kind, source_key|paper_ref, version, locator, text, state, added_via}`. Deleting a group
leaves its claims ungrouped.

### 5. Fingerprints

| What | Fingerprint (derived on every read, never stored as a status) |
|---|---|
| Claim | `review.fingerprint(quote, keys)` as today. Paper keys stay `<paper id>#<item key>`; source keys are `src:<source id>=<span_sha256>` (built without the selector, so a span that only moved keeps its key; see "Built: sources core"), or `src:<source id>#<selector>=lost` for lost evidence. **A claim with paper evidence only gets the same hash as before**, so no existing review turns `changed`. |
| Group sign-off | sha256 over the sorted lines `<claim id> <claim fingerprint> <claim status>` of its members. A membership change, a sentence edit, evidence that changed or was lost, or a re-review of a member makes a signed group `changed`. |

`claim_review_log.evidence` and `validation_group_log.members` record what the fingerprint covered,
so the "changed" view can show a diff (for source evidence: `prev_version_id` to the head).

### 6. The checker

`link_check` keeps its loop, debounce, yielding and storage. What changes:

| Step | Change |
|---|---|
| Inputs | `_inputs` also reads source evidence through per-kind resolvers (`sources/resolve/<kind>.py`, one interface `resolve(version, selector) → {text, locator, span_sha256}`). It judges the snapshot only and never fetches. |
| Candidates | Each item is labelled with its kind for the judge: `[E3] (code, eval.py L10-L42)`, `[E4] (data, results.csv rows 3-7)`, `[E5] (web, docs.example.org, fetched 2026-12-14)`. Code comes with line numbers, rows as a small table with the header, pointers as pretty-printed JSON. Each item is capped at 4000 characters, and a longer span is judged as `cannot_judge` "span too long". |
| Prompt | `SYSTEM_PROMPT` names the kinds. For code: "judge what the code does as written; comments and names are not evidence of behaviour". For data: "numbers must match the cited cells". |
| Notes | never sent to the judge. A claim whose evidence is only notes gets `cannot_judge`, rationale "notes are verified by people". |
| Number check | `apply_number_check` stays. For `data` items a deterministic check runs first: every number of the sentence must match a cited cell or value, allowing for the sentence's rounding and % ↔ fraction (87.3 % ↔ 0.8731). A miss caps the verdict at `partly`. Result: `check_result.numbers = {matched, missing}`. |
| Images | without `LLM_VISION_MODEL`: image items have no text, so they are `cannot_judge` "images are verified by people". With it: the region (or the whole image) is cropped and sent with the sentence to the vision model (internal, behind the llm-proxy). Its label and description go to `check_result.vision[]` and to `source_vision`, never into a text layer. The claim's verdict is the best of the text verdict and the vision verdicts (`_RANK`); `contradicted` if any of them refutes. |
| HTML | static element text only. Text that the page's scripts render cannot be judged (`cannot_judge` for that item). |
| Fix step | unchanged: it searches only cited papers, never sources. |
| Due | unchanged rule (current fingerprint ≠ `check_fingerprint`). Because source spans are in the fingerprint, a version that changes a cited span makes the claim due by itself. |

### 7. Validation groups

| Aspect | Decision |
|---|---|
| Membership | `claims.group_id`: at most one group per claim, `NULL` = *Ungrouped*. Unsupported statements are not in groups. |
| Who manages | members (editor role) and agent tokens (`projects:write`): create, rename, describe, reorder, delete, assign claims. A git push may set `group` in `.sqa/claims.json` (by name, created if missing). |
| Progress | per group, computed with the queue counts (exact, as today): `total, unverified, verified, rejected, changed`, checker `supports / partly / does_not_support / cannot_judge`, `unsupported` (no evidence, or the checker says `does_not_support`), and the sign-off status. |
| Sign-off | **people only** (`review.require_person`, editor role). Allowed when the group has ≥ 1 claim and every member's status is `verified`; otherwise 409 with the blocking claims. Stores state, fingerprint, note, who and when, and logs it. Derived status: `none` / `signed` / `changed`. A person can revoke it. |
| Report | per group (or for all groups), formats `md`, `tex` (escaped, `\input`-able, no packages beyond `longtable` and `url`) and `html` (self-contained, inline CSS, no scripts), optionally as a zip with `evidence/` (cited code spans, rows, passages, image crops of open sources). Contents per group: name, description, sign-off (who, when, note, current or changed), counts. Per claim: sentence, file:line, review status with who, when and note, the checker's verdict and rationale, and every evidence item with its address and version, kind, name or title, URL with fetch date for web sources, BibTeX key for papers, and the cited excerpt. |

### 8. Visibility

The rules for papers apply to sources one-to-one (`access.visibility` gets `source_*` twins of its
paper helpers; one place decides).

| Who / where | Open source | Confidential source | Groups, progress, sign-off |
|---|---|---|---|
| member | everything | everything | read; manage (editor); sign off (editor) |
| agent token | whole: content, raw bytes, image, HTML | capped excerpts (`EXTERNAL_MAX_SENTENCES`/`_CHARS` per call; per-user per-source 24 h budget from `audit_log.source_id`); no raw bytes, no whole document, no image pixels; in claim views as address + locator only | read; manage; **never sign off** |
| share-link guest | viewer (read-only) | never: not listed, addresses answer 404 | read in the review margin (guests have no Verify view); no export |
| checker, vision judge | all, internal (behind the llm-proxy) | all, internal | n/a |
| project chat | all, internal (decided 2026-12-14): search, read, cite | all, internal | n/a |
| git (`.sqa/claims.json`) | evidence addresses and `group` names | left out (as confidential papers) | group names only |
| validation report, source zip | included | **left out**; the report says "n evidence items withheld (confidential)" | included |

The checker's rationale reaches tokens and the report only for claims whose evidence is all open,
the same rule as today.

**Default flag** (only members flip it; parity row *excluded*). Decided 2026-12-14: **every source
starts open**, whoever adds it; members mark one confidential. A project file stays open (flag
locked): the file is in the tree, git and zips anyway. (Proposed before: a person's upload starts
confidential, like a PDF without a public identifier.)

### 9. Security

**Fetching links** (`sources/fetch.py`, worker job `source_fetch`, never in the API request):

| Concern | Rule |
|---|---|
| What leaves the house | Only the URL: `GET` with a generic `User-Agent`, `Accept`, no cookies, no `Referer`, no `Authorization`, no body. Content of the project is never sent. A fetch happens only on an explicit *Add link* or *Refetch* by a member or a token, never by the checker, the chat, or on viewing. |
| Schemes, ports | `http`, `https`; ports 80 and 443 (`SOURCES_FETCH_PORTS` widens); no userinfo; URL ≤ 2048 chars. |
| SSRF | Resolve the name and refuse if *any* address is loopback, private (RFC 1918, `fc00::/7`), link-local (`169.254.0.0/16` incl. cloud metadata, `fe80::/10`), CGNAT `100.64.0.0/10`, multicast, unspecified or reserved, also inside IPv4-mapped, 6to4 and NAT64 forms. Refuse single-label names, `*.svc` and `*.cluster.local`. Connect to the vetted IP (Host and SNI from the name), so DNS rebinding fails. Redirects are followed by hand, at most 5, and every hop is vetted again. |
| Limits | 20 s total; body ≤ 10 MB counted after decompression (gzip bombs); allowed content types as in §1. A PDF is refused with "add it as a paper". Fetches count against the upload allowance (120 per user and hour). |
| Switches | `SOURCES_WEB_FETCH=true\|false` (admin), `SOURCES_FETCH_ALLOW` / `SOURCES_FETCH_DENY` host patterns, optional `SOURCES_FETCH_PROXY` (egress proxy). In Helm, the worker needs internet egress (as for metadata lookups); without it, adding a link answers "fetching is disabled on this server". |
| Rendering | Fetched HTML is **never rendered as HTML**. The viewer shows the extracted text layer; the raw body is a download only (`text/plain`, attachment). No tracking pixels, no requests from viewers' browsers. |

**HTML artefacts** (agent-provided pages):

| Concern | Rule |
|---|---|
| Upload | UTF-8, ≤ 5 MB, parsed with `lxml.html` (nothing executed). External references (`src`/`href` to http(s), `@import`, `url(http…)`) are listed in the answer as "blocked at view time". |
| Raw route | `GET …/sources/{id}/versions/{v}/raw` answers `text/plain; charset=utf-8`, `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox; default-src 'none'`, so it never runs as the app origin even when opened directly. |
| Viewer | The app fetches the text and renders `<iframe sandbox="allow-scripts" srcdoc="…" referrerpolicy="no-referrer" allow="">`: **never `allow-same-origin`** (scripts plus same-origin escape the sandbox), and no `allow-top-navigation`, `-popups`, `-forms`, `-modals` or `-downloads`. The opaque origin has no cookies or storage and no access to the parent. |
| No network | the viewer prepends `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:; connect-src 'none'; form-action 'none'; base-uri 'none'">`. A meta policy only adds restrictions, so the page cannot loosen it. A `srcdoc` frame also inherits the app's own policy. |
| Element choice | Citable ids come from the server's static extraction. Changed 2026-12-29: chosen by a click on the page, no longer from a list beside it; the frame may only name one of those ids ([The sandboxed viewer](../claim-verification#the-sandboxed-viewer), points 3 and 4). |

**Uploads and data**: never executed. Code is shown in read-only Monaco with highlighting only (no
language service) and served as a `text/plain` attachment. Parsers have limits: CSV field ≤ 1 MB,
≤ 2 M rows; JSON depth ≤ 64; images are decoded with Pillow (HPND/MIT-CMU, permissive; added to the
`licenses.py` allowlist) with its decompression-bomb guard. No archives in v1. Every token call that
returns source content is written to `audit_log` with `source_id` and its characters.

### 10. Agent tools and parity

New tools (`access/project_tools/sources.py`, `…/groups.py`), new and changed matrix rows:

| Area | Capability (UI) | Agent | Scope | Tools | Why |
|---|---|---|---|---|---|
| Sources | Sources list, versions, drift | tool | projects:read | `list_sources`, `get_source` | Orientation; confidential ones flagged. |
| Sources | Open a source in its viewer | tool | projects:read | `read_source` | By selector; open sources whole (also raw bytes, base64), confidential ones as capped, budgeted excerpts. |
| Sources | Upload code, data, images | tool | projects:write | `upload_source` | Base64 ≤ 25 MB, a new version when the key exists; rate-limited like other uploads. |
| Sources | Cite a project file | tool | projects:write | `add_source` | `{project_file: path}`; also implicit through `file:` addresses. |
| Sources | Add a web link, refetch | tool | projects:write | `add_source`, `refetch_source` | Only the URL leaves the house; fetched by the worker under the SSRF rules. |
| Sources | Notes | tool | projects:write | `write_source_note` | Project text; the checker never judges notes. |
| Sources | Publish an HTML artefact | tool | projects:write | `publish_artefact` | Self-contained page, shown sandboxed without network. |
| Sources | Remove a source | tool | projects:write | `remove_source` | Key stays reserved; citing evidence becomes lost (claims `changed`). |
| Sources | Mark a source confidential | excluded | – | – | Decides what agents get whole and what guests see, so only members set it (like papers). |
| Claims | Attach, replace or remove evidence | tool | projects:write | (unchanged tools) | Now also `src:` and `file:` addresses. |
| Validation | Groups and their progress | tool | projects:read | `list_validation_groups` | Counts as in Verify. |
| Validation | Create, rename, reorder, delete groups | tool | projects:write | `create_validation_group`, `update_validation_group`, `delete_validation_group` | Agents organise; people verify. |
| Validation | Assign claims to a group | tool | projects:write | `assign_claims_to_group` | Many claim ids at once; `null` ungroups. |
| Validation | Sign off a group | excluded | – | – | Only people verify and sign off (same guard family as `claims.verify`). |
| Validation | Export a validation report | tool | projects:read | `export_validation_report` | md/tex/html text, or the zip as base64; confidential items left out. |

`search_sources` (search the extracted text of sources, capped for confidential ones) follows in
phase 3 (built: [source search and project copies](#built-source-search-and-project-copies)).

### 11. UI

| Where | What |
|---|---|
| Project rail | **Sources** (lucide `Paperclip`) between Literature and Verify claims (*Claims* since 2026-12-20): a side panel (compact rows: kind icon, name, `v3` pill, *confidential* pill, *changed upstream* / *lost* pills; add menu: *Upload file*, *Add link*, *From project file*, *New note*) and a view `/projects/:id/sources/:key?v=&sel=` with the source's viewer. Guests: open sources, read-only. CLAUDE.md's rail list changes with it. |
| Viewers (`components/sources/`) | code and logs: read-only Monaco, select lines. CSV: a virtualised grid (`rowWindow`), select rows, column or cell. JSON: a tree, select a node. web: the extracted text in our own typography, with a header carrying the URL, fetch date and *Refetch*, select a passage. note: the Markdown editor, select paragraphs or lines. image: zoom and pan, draw a rectangle. html: the sandboxed frame, click an element on the page (since 2026-12-29; first an *Elements* list beside it). Every viewer has a version switcher and a diff between versions (Monaco diff for text, row diff for CSV, side by side for images). |
| Attach flow | (a) `EvidencePicker` (Verify key **A**, the editor's *Link claim…*) gets pill tabs *Papers \| Sources*. *Sources* lists sources, opens the viewer in pick mode, and *Attach* adds the selection. (b) A viewer's selection offers *Link to claim…* and drags into the editor like reader items (the payload is the address). |
| Verify view | Left: a group switch (*All*, each group, *Ungrouped*) and *Group by group*, which adds header rows of the same row height (name, count pills, sign-off pill; hover actions *Sign off*, *Export*). Key **G** assigns the current claim to a group. Multi-select (Shift/Ctrl) plus *Assign to group*. *Groups…* manages them (create, rename, reorder, delete). Right: `EvidencePane` shows `PdfViewer` for papers and the kind's viewer for sources, focused on the selector. For changed source evidence it shows the diff from `prev_version` to head. |
| Review margin | claim cards show a group pill and *Move to group*; the margin header shows per-group progress chips that filter. |
| Sign-off dialog | the counts and the blocking claims; a note; *Sign off* (people only, editor role). |

### 12. Migration of existing claims

Nothing changes for paper evidence: `claim_evidence` keeps its rows, PK and semantics, and the
fingerprint of a paper-only claim stays identical (guarded). Every existing claim starts
*Ungrouped*. `.sqa/claims.json` stays version 1. Source evidence appears as further `evidence` entries
with `src:` addresses, plus an optional `group` per claim; older importers ignore unknown addresses
(they are skipped today).

## Consequences

- One evidence model for everything an empirical paper rests on. Drift of code, numbers and web
  pages shows up as `changed`, exactly like a rewritten sentence.
- Two evidence tables instead of one. Every reader of evidence goes through `evidence.for_claims`;
  `sidecar`, `verify_queue`, the report and the tools must use it, never `claim_evidence` directly
  (guard).
- Storage grows with versions (content-addressed, so identical bytes are stored once). Versions are
  kept while cited or for 90 days after their last citation is gone.
- The worker gets outbound HTTP to arbitrary hosts. That is a new attack surface, contained by the
  fetch rules and the admin switch.
- A second judge path (vision) whose verdicts depend on configuration. Reports name the model.
- The rail gets an eighth item.

## Alternatives

| Alternative | Why not |
|---|---|
| Sources as papers (`sqa:` refs through the PDF pipeline) | GROBID, pages and PDF rects mean nothing for code, rows or pixels; one ingest per CSV version is absurd. |
| Sources as plain project files only | no web snapshots; no confidential flag (files reach guests, git and zips); no versions independent of live edits. Project files are one *origin* instead. |
| Make `claim_evidence.paper_id` nullable and add source columns | touches the PK and every paper code path; a separate table leaves paper evidence untouched. |
| Pin evidence to its version forever | drift stays invisible until someone looks, and every new version needs manual re-attaching. Following with content hashes shows exactly the spans that moved. |
| Version numbers instead of content hashes in addresses | not self-checking. The hash is the version and `v3` is shown beside it. |
| Render fetched pages as (sanitised) HTML | viewers' browsers would load remote resources, which leaks who looks and contradicts "nothing leaves"; the attack surface grows too. Extracted text is the truth. |
| Headless browser to extract script-rendered text of artefacts | executes untrusted code on the server. |
| Separate sandbox origin for artefacts as the default | needs a second host name and certificate per deployment. `srcdoc` without `allow-same-origin` gives an opaque origin with no setup (kept as hardening, open question 11). |
| Groups as tags (many per claim) | the author decided on one group per claim; progress and sign-off stay unambiguous. |
| Sign-off as stored state reset by triggers | can go stale. A derived fingerprint cannot, which is the reason claims use one. |
| Agents may sign off | contradicts "only people verify". |

## Decided by the user (2026-12-14)

| Question | Answer |
|---|---|
| Default confidentiality of a person's upload | **Open.** Every new source starts open (uploads, links, notes, artefacts, project files); members mark one confidential. This overrides the "people's uploads start confidential" proposal above. |
| Evidence when a source gets a new version | **Follow the latest version** (as proposed): unchanged span moves silently, changed span makes the claim `changed`. |
| Who signs off a group | **Editor role** (editor, owner), only when every claim in the group is verified. |
| Project chat and sources | **Yes, like papers**: chat tools search/read sources and cite `src:` addresses, confidential ones included (internal, behind the llm-proxy). |
| Refetch schedule for web links (2026-12-15) | **Manual only**: a page is fetched on *Add link* or *Refetch* by a member or a token, never on a schedule, so a URL leaves the house only when someone asks (§9). |

## Open questions

1. **The earlier validation tool**: which of its states, groupings and report sections to adopt.
2. ~~**Default confidentiality**~~: decided, every source starts open (see above).
3. **Sign-off**: editor role (proposed) or commenter like verify? Sign-off *with exceptions* (a note
   naming claims that are rejected on purpose)?
4. **Names in exported reports**: full names, initials, or none (anonymous submission)?
5. ~~**Refetch schedule**~~: decided, manual only (see above).
6. **Pinning**: should a person be able to pin evidence to one version (a release tag of the code)
   instead of following the head?
7. ~~**Project chat**~~: decided, yes, like papers (see above).
8. **Bibliography**: should web links become `@misc` entries and `cite_item` work for sources?
9. **Confidential images for tokens**: none (proposed), or one image like a single figure of a
   confidential paper?
10. **Script-rendered artefact text**: judge only static text (proposed), or accept an agent-supplied
    text per element, marked as agent-supplied?
11. **Separate artefact origin** (`ARTEFACT_ORIGIN`) as optional hardening?
12. **Bulk code**: git push plus `file:` citations (proposed), or zip uploads as source bundles?
13. **Checker fix step for sources** (for example finding the rows that hold a sentence's numbers)?
14. **SVG** images: refuse (proposed) or rasterise on upload?

## Built: groups, their UI and the report (G1, F2, R1)

Validation groups, the Verify and margin UI for them and the validation report are built as
described in [Claim verification](../claim-verification#validation-groups) (migration
`019_validation_groups.sql`). Where the build differs from or adds to the text above:

| Topic | Built |
|---|---|
| Group fingerprint | sha256 over the sorted lines, truncated to 32 hex digits like the claim fingerprint; an orphaned member contributes `-` as its claim fingerprint. |
| Sign-off refusal | `PUT …/validation-groups/{id}/signoff` answers 409 with `blocking: [{claim, fingerprint, status, path, sentence}]` (an empty group: `blocking: []`). |
| Revoke | `DELETE …/signoff`; logged as `revoked` with the members as they are then. |
| Managing | editor role for people and tokens, as decided; share-link guests (even with an editor link) only read groups. |
| Tool arguments | `create_validation_group(group, description)` and `update_validation_group(group, new_name, description, position)`: the tool registry's `call(name, …)` reserves the argument `name`. Every tool takes a group by id or by name. |
| Queue | `GET /verify?group=<id\|none>` and `list_claim_reviews(group=…)` limit items and counts; claims carry `group_id`. |
| `claim_review_log.evidence` | added here (`IF NOT EXISTS`); it stores the evidence keys the review's fingerprint covered (paper keys now, source keys once sources land). |
| Report scope | all groups in order, then an *Ungrouped* part when ungrouped claims exist. Reviewer names: display names (open question 4, until decided otherwise). Paper evidence carries the file version, page and the project's BibTeX key; source items render through `validation_report.source_entry` (the hook for S0). |
| Report formats | route `GET …/validation-groups/report?group=&format=md\|tex\|html\|zip`; members and tokens, guests 403. |
| Sidecar | `group` is written only for grouped claims; a pushed `null` ungroups, a missing key keeps the group. |
| Verify UI | the group switch is a select above the queue (*All groups*, each group with `verified/total`, *Ungrouped*); *Group by group* is remembered per browser; header rows fold on click/Enter. Multi-select: Ctrl/⌘-click toggles, Shift-click selects a range; G moves the selection (or the current claim), also into a new group. |
| Margin | a group filter (one menu with each group's progress and sign-off, not a row of chips: they did not fit a margin) sits in its own bar under the margin header; a picked group shows only its claims (comments and suggestions hide), the margin's counts follow it. The claims overview had a group filter too (folded into the Claims area's group switch, 2026-12-20). |

## Built: sources core (S0)

Code and note sources, their evidence, following, visibility, tools and the project chat's access are
built as described in [Claim verification → Sources](../claim-verification#sources) (migration
`018_sources.sql`). Where the build differs from or adds to the text above:

| Topic | Built |
|---|---|
| Fingerprint key | `src:<source id>=<span_sha256>` without the selector: with the selector in the key, a span that only moved (new lines, same text) would change the fingerprint, contradicting "moves silently". Lost evidence keeps `src:<source id>#<selector>=lost`. Paper-only claims keep their exact fingerprint (literal guard). |
| Following | runs inline in the transaction that makes the new version (upload, note save, project-file snapshot), not as a `source_follow` job: one source's rows are few, and the claim is never seen half-followed. |
| Line mapping | Python's `difflib` (`SequenceMatcher`, no autojunk) instead of diff-match-patch (no new dependency). Equal blocks map, and replaced blocks of equal length map line by line, so a span whose cited lines were edited in place follows (and shows `changed`) instead of turning lost. |
| Project-file snapshots | when the file is cited or added as a source, and at the start of every checker run of the project (`link_check.check_project`, already debounced), not a separate sweeper. A binary project file cannot be a code source (422). |
| Note versions | every save (`PUT …/sources/{source}/note`, `write_source_note` with `source`) makes a version; the debounce belongs to the editor (F1). |
| Budget | `audit_log.source_id` with an index on `(user_id, source_id, at)`: the budget is per user, like papers' (the ADR's sketch said `token_id`). |
| REST | the source routes serve people only (`tokens_ok=False`); agent tokens use the tools, which carry the caps and the audit. Writes need the editor role; guests read open sources only. The raw route always answers `text/plain` (code and notes are text; other kinds bring their own rules). |
| Tool arguments | `upload_source(filename, content_base64, key)` and `write_source_note(text, title, source)`: the registry's `call(name, …)` reserves `name`. `upload_source` with `key` makes a new version of that upload; without it a new source (its key derived from the file name, `-2`, `-3` on clashes). `read_source` answers numbered `lines`, not one text. |
| Removing evidence by address | `DELETE /claims/{claim_id}/evidence?address=` (members) beside the tool `remove_claim_evidence`; a source address matches the item at whatever version it is now. |
| Chat search | the project chat has `search_sources` (all words, line by line, up to 20 hits); the agent tool and the search over every kind came in phase 3 ([below](#built-source-search-and-project-copies)). |
| Later | the kinds data, web, image and HTML came with S1–S4 (their "Built" sections below), the frontend with F1, copying sources with a project copy in phase 3 ([below](#built-source-search-and-project-copies)). |

## Built: sources frontend (F1)

The Sources rail item, panel, source view, viewer framework (code and note viewers, text diff), the
attach flow and source evidence in Verify, claim cards and hovers are built as described in
[Claim verification → Frontend](../claim-verification#frontend) and the guide page
[Sources](../../guide/sources). Where the build differs from or adds to the text above:

| Topic | Built |
|---|---|
| Route | `/p/:projectId/sources/:sourceKey?v=&sel=&diff=` (the app's project prefix is `/p/`, guests `/s/:token/…`); `diff` names the older version compared, `v` takes the 12 hex digits or `v3`. |
| *Changed upstream* pill | counts current evidence a newer version changed (`citations.changed`, `prev_version_id` set; added to the list shape), so it means "cited spans changed", not "the project file differs from the last snapshot" (snapshots are taken on citing and before each check anyway). |
| *Add link* | in the menu from the start, disabled with a tooltip until `GET /api/source-kinds` (new, signed-in people) lists `web`; it then posts `{url}` to `POST …/sources`, the shape S2 is expected to add. |
| Viewer contract | `registry.ts`: `registerSourceViewer(kind, {viewer, diff?})`; props `SourceViewerProps` (`api`, `source`, `version`, `head`, `selector`, `mode` `view`, `pick` or `focus`, `editable`), event `select(selector)`. A kind without a viewer opens in the read-only text viewer; the Monaco text diff is every kind's default diff (S1–S4 register theirs). |
| Notes | edited from the raw bytes of the head (not the normalised lines), saved 2 s after the last change and at once before a selection is cited; the address of a selection in an editable note names no version (the head when attached). Older versions are read-only. |
| Selections | the selection bar is always shown (selecting never shifts the text under the pointer) and also holds the chips of the spans claims cite. |
| Drop into the editor | a source span inserts nothing (sources have no `\cite`, open question 8): it joins the claim covering the drop place, else a new claim on the sentence there gets it. |
| Verify | source evidence shows in its viewer in `focus` mode (read-only) at the evidence's version; changed evidence opens as the diff `prev_version` → version with *Now* beside it. |

## Built: HTML artefacts (S4)

The `html` kind, `publish_artefact` and the inert routes are built as described in
[Claim verification → HTML artefacts](../claim-verification#html-artefacts) (no migration). The
sandboxed viewer follows in phase 3; its rules and guard are written down there. Where the build
differs from or adds to the text above:

| Topic | Built |
|---|---|
| Citable elements | every element with an `id` an address can carry, **plus generated keys** `<tag>.<n>` for headings, paragraphs, list items, table rows, figures and the like without an id, so a page without ids can still be cited. A generated key follows by a sequence match of tag and text (like lines in code); an id by the same id. At most 10 000 elements per version. |
| Dropped before extraction | `script`, `style` as decided, also `template`, `noscript`, `head`, `iframe`, `object`, `embed` (none of them is static text a reader sees). |
| Text layer | the static text is derived from the bytes on demand (cached by hash); `text_layer` stores the elements as offsets `{id, tag, start, end, generated?}` into it, not their text. The whole page's locator is `{kind: "document", chars}`. |
| External references | besides `src`/`href` to http(s), `@import` and `url(http…)`: protocol-relative `//` URLs, `srcset`, `poster`, `data`, `action`, `ping`, … and a meta refresh. Listed (≤ 50, with the count) in the answer to `publish_artefact` and to an upload, and in the viewer's payload; the version's `meta` keeps only the count, so a confidential page's URLs do not reach tokens. |
| Upload | a `.html` / `.htm` file name makes an `html` source (origin `upload`); a new version of an existing source keeps its kind. `upload_source` takes them too. `publish_artefact(html, title, key)` (the registry reserves `name`); with `key` of any html source it makes a new version. Publishing counts against the upload allowance. |
| Viewer payload | `GET …/sources/{source}/document` (JSON, `nosniff`, sandbox CSP; people, guests for open sources, closed to tokens) carries `srcdoc` with the §9 policy **already inserted by the server**: `srcdoc` is always `<!DOCTYPE html>` plus the policy's meta at offset 0, then the page unchanged (our doctype gives standards mode, the parser ignores a later one of the page). The server never parses the page to place the meta "after its doctype and comments": HTML ends a comment at `<!-->` or `--!>`, so `<!--><script>…</script>--><!doctype html>` would run the script before a policy placed there. Plus the elements and the blocked references. The viewer checks the policy before rendering instead of prepending it. |
| Navigation | a `srcdoc` frame with `allow-scripts` can still navigate itself (link click, `location`), which no meta policy governs, and the app sends no policy of its own today ("inherits the app's own policy" above has nothing to inherit). The viewer's stream adds `Content-Security-Policy: frame-src 'self'` to the SPA document (nginx and Vite), checked by its guard. |
| Checker | an element without static text is `cannot_judge` "no static text: text the page's scripts render is not judged" (generic resolver hook `empty_reason`), without asking the model. |
| `read_source` | also `elements` (`key, selector, tag, generated, chars`, and `text` ≤ 300 characters only when the source comes whole). |
| Report | the evidence line names `element #<key>, static text` (or `whole page, static text`); the excerpt keeps line breaks (table rows). |
| Not yet | `ARTEFACT_ORIGIN` (open question 11). Built since: the sandboxed viewer and its guard `htmlArtefactFrameIsSandboxedWithoutSameOriginOrNetwork.test.ts` (V1 below); `search_sources` over element text (phase 3 below). |

## Built: web link sources (S2)

Web links are built as described in [Claim verification → Sources](../claim-verification#sources)
(no migration: the fetch state lives in `sources.settings.fetch`). Where the build differs from or adds
to the text above:

| Topic | Built |
|---|---|
| Tools and routes | `add_source` takes `url` beside `project_file` (exactly one); `refetch_source(source)`. People: `POST …/sources/links` `{url}` (201) and `POST …/sources/{source}/refetch` (202). Both answer at once with `fetch.state` `queued`; the worker's `source_fetch` job does the rest, callers poll `get_source` / `GET …/sources/{source}`. A link the project already has answers that source (`existing: true`), and a queued or running fetch is not queued twice. |
| Static checks first | scheme, port, userinfo, length, names and allow/deny patterns are checked in the request (422 with the reason); name resolution, address vetting and the fetch only in the worker. A refused or failed fetch is recorded (`fetch.state = failed`, `error`, `code`: `refused`, `pdf`, `unsupported`, `too_large`, `timeout`, `http`, `failed`, `disabled`) and not retried. |
| Names refused | besides single-label names, `*.svc` and `*.cluster.local` also `localhost`, `*.local`, `*.internal` (all would fail the address vetting anyway). |
| Embedded addresses | IPv4-mapped, IPv4-compatible and NAT64 (`64:ff9b::/96`, `64:ff9b:1::/48`) forms are judged by the IPv4 address inside alone, so a public NAT64 address passes (IPv6-only clusters with DNS64); 6to4 and Teredo by the inside and the outside. `fec0::/10` (site-local) is refused too. |
| Pinning | an httpcore network backend connects the vetted IP and refuses any other host; the URL keeps the name, so `Host`, SNI and the certificate check use it. With `SOURCES_FETCH_PROXY` (http/https proxies) names and addresses are vetted the same way, then the proxy connects by name: pinning through a `CONNECT` tunnel would break SNI, and the proxy is the egress point that enforces its own rules. |
| Decompression | `Accept-Encoding: gzip, deflate`, decoded here with a bounded output (zlib `max_length`), so a gzip bomb stops at 10 MB instead of being inflated; other encodings are refused. |
| `SOURCES_FETCH_PORTS` | widens 80/443 by the listed ports, never narrows. `SOURCES_WEB_FETCH` defaults to `true` (like `METADATA_LOOKUPS`). |
| Allowance | counted per user for members and tokens alike: token uploads (`audit_log`) plus the user's `source_fetch` jobs of the last hour, 120 together; uploads count the fetches too. |
| Formats | `application/xhtml+xml` counts as HTML, `text/x-markdown` as Markdown; a `text/plain` answer whose path ends in `.md`, `.csv` or `.json` keeps that format. A PDF is recognised by its type or its `%PDF-` bytes. |
| Text layer | blocks `{key: p:<n>, start, end, text, level?, sentences}` joined by a blank line; sections are numbered flat (`sec:1`, `sec:2`, … in page order) and run to the next heading of the same or a higher level. CSV fetched as a web page becomes one block per record and JSON one block per pretty-printed line (the data kind, S1, cites rows and pointers). |
| Locator | `{kind: "passage", unit, first, last, start, end, sentences}`: `start`/`end` are offsets in the layer's text as the ADR says, `first`/`last` the unit numbers, `sentences` the first and last sentence inside (what capped excerpts number). |
| Relocation | the quote with 32 characters of context (`ydocs.textquote`, the anchors' scoring) maps onto the units it covers by at least half of each; a section follows by its whole text, else by its heading, and must land on a heading. |
| Viewer data | `GET …/content` without a selector adds `layer` (`title`, `format`, `blocks` with sentences, `sections`) for the web viewer (F1, phase 3); tools never return it (a confidential page would come whole). |
| Checker, report, chat | evidence items carry `url` and `fetched_at` (the report's web fields); the checker labels items `(web, <host>, fetched <date>, <selector>)`; the project chat's `search_sources` also searches web sentences. Nothing of this fetches. |

## Built: image sources (S3)

Image sources, the rect resolver, pixel span hashes and the vision judge are built as described in
[Claim verification → Sources](../claim-verification#sources) and [→ The checker](../claim-verification#the-checker)
(no migration: `source_vision` came with S0). Where the build differs from or adds to the text above:

| Topic | Built |
|---|---|
| Pillow | now a direct dependency (it came only with the Docling extra). `licenses.py` has no allowlist to add it to: it flags GPL/AGPL metadata, and Pillow declares `MIT-CMU`, so it passes; [Licensing](../licensing) names it. Only the PNG, JPEG and WebP decoders are used (`Image.open(…, formats=…)`); Pillow's bomb guard stays on, and the 20 MB / 50 Mpx limits are checked on the header before any pixel is decoded (`sources/pixels.py`). |
| Which kind | by the file name through S4's resolver hook (`extensions`, `kind_for_name`): `.png`, `.jpg`, `.jpeg`, `.webp`, and `.svg` too, so SVG is refused with a reason instead of becoming code (open question 14: refused). A binary project file no kind names is refused (422), never code; an image under another name is refused as binary by the code kind. |
| Coordinates | pixels of the picture as people see it: the EXIF orientation is applied, as browsers do. Fractions widen to whole pixels; a rect outside the image is 422. The canonical selector is `rect:x0,y0,x1,y1` with integers. |
| Span hash | sha256 over `rgba <w> <h>` and the region's RGBA bytes. A whole-image citation (no selector) follows any new version (a resize then shows `changed`); a rect follows only at equal dimensions, else it is lost. |
| Locator | `{kind: "rect", rects: [[x0, y0, x1, y1]], unit: "px", image: {width, height}}`, the whole image as the full frame. `meta`: `width`, `height`, `frames` (animations: the first frame). |
| Vision judge | one request per cited image item through `llm.vision_completion` (shared with figure descriptions, which therefore also answer offline under `LLM_PROVIDER=mock`). The model answers `{description, label, rationale}`; the description, written without regard to the sentence, goes to `source_vision` per version, region and model (the newest answer replaces that row), the verdict to `check_result.vision[]`. The offline mock names the region's mean colour. A failed vision call is listed with `error`; if nothing answered the claim is `cannot_judge` "The vision model gave no answer." The vision requests run inside each claim's judgement, not as a separate phase of the run, so a run with image evidence switches between the chat and the vision model per such claim. |
| Confidential images for tokens | open question 9 decided as proposed: none. `read_source` gives a confidential image's `locator`, `meta` and address only, with no pixels, no raw bytes and no vision descriptions (they are made from the pixels). Open images: the region as PNG (`image_base64`, at most 2048 px a side) and `vision`. |
| REST | `GET …/sources/{source}/image?version=&selector=&max_side=` for the viewer (people and guests, open images for guests): the bytes as uploaded (Pillow-identified `image/png\|jpeg\|webp`) or a PNG crop/scale; `nosniff`, CSP sandbox, inline. The raw route stays a `text/plain` attachment, named with the image's extension. |
| Report | md/tex: the rect and a note (size, position: an image has no text); html embeds the crop of open images as a `data:` PNG (≤ 1200 px a side); the zip adds `evidence/<n>-<address>.png`. |
| Project chat | `read_source` on an image returns the stored vision descriptions of the region (the image has no text). |
| Not yet | the image viewer (F1/phase 3: zoom and pan, draw a rect, version switcher, side-by-side diff), using the image route and `locator.image`: built in phase 3, see [Built: image and data viewers (V2)](#built-image-and-data-viewers-v2). |

## Built: data sources (S1)

The kind `data` (CSV/TSV, JSON, logs) and the deterministic number check are built as described in
[Claim verification → Sources](../claim-verification#sources) (no migration: `sources.settings` and
`source_versions.meta` from `018_sources.sql` hold what data needs). Where the build differs from or
adds to the text above:

| Topic | Built |
|---|---|
| Kind by extension | the data resolver's `extensions` for S4's `resolve.kind_for_name(name)`: `.csv`, `.tsv`/`.tab`, `.json`, `.log`, `.txt`, `.out` make a `data` source (uploads and, new, project files too), `.html`/`.htm` an HTML artefact, `.png`/`.jpg`/`.webp` an image (S3), anything else `code`. So `.json` and `.txt` files, `code` before S1, are data now. A data project file may be binary in the tree (text files over 8 MB are stored as blobs). |
| Sizes | per format as in §1; the REST upload takes up to 50 MB for data files (25 MB otherwise), the tool `upload_source` stays at 25 MB of base64 (larger tables come through the project tree or the browser). |
| CSV dialect | the delimiter is sniffed (`, ; \| tab`) from the first lines (TSV: tab); the first row is always the header; blank lines are no rows; cells are trimmed. `settings.delimiter` / `settings.header` are not built. |
| Rows without `row_key` | follow by a row diff over the rows' content (like lines of code), not by index: an inserted row moves the citation silently, a row edited in place maps and shows `changed`, a deleted row is lost. Long tables diff only the middle between the common prefix and suffix (≤ 100 000 rows each with `difflib`, a larger middle with a bounded greedy alignment). |
| `row_key` | set by `PUT …/sources/{source}/settings {row_key: [names]}` and the tool `set_source_row_key` (new parity row `sources.row_key`, tool, editor role): the columns must exist and identify every row of the head (422 otherwise). Rows then follow by key; a key missing or repeated in the new version is lost; a key column missing from either header falls back to the row diff. Changing the key affects later follows only. |
| Locators | rows: `{kind: "rows", start, end}` always (also for `col:` and the whole table), plus `cols` (1-based numbers) and `names` for column selections. Pointers `{kind: "pointer", path}`; `key:` alone is the whole document (stored as no selector). |
| Columns | follow by header name, also when cited by number (`cell:3:3` becomes `cell:3:2` when the column moves); a number beyond the columns reads as a name (`col:2021`). |
| Span text | a small table (header line, rows `a \| b`), pretty JSON, lines; cut after 16 000 characters (`… (n more rows)`) while `span_sha256` covers the whole span. Row spans hash the cells only (no row numbers), JSON spans canonical JSON. |
| Reading | `read_source` and `GET …/content` answer windows (`offset`, `limit`; tables 100 rows, JSON 200 children, logs 500 lines by default, at most 5000) with their structure in `data` (shapes in Claim verification); tokens reading a confidential source get the capped `lines` and no `data`. The resolver interface gained `view()` and `follow_in()` (follow with the source row); `evidence.span_of` now passes the version's `mime` and `meta`. |
| Number check | `sources/number_check.py` (pure). The sign is ignored; fraction → percent applies when the cited value is ≤ 1 and the sentence writes a percent or decimals (*F1 of 87.3* ↔ `0.873`), percent → fraction when the cited value carries `%`. Years, numbers glued to letters and part references (*Table 3*, `\ref{…}`) are skipped. It runs after the judge answers and before `verify.apply_number_check`, which counts the matched numbers as found and is skipped when every chosen item is data. `check_result.numbers` is stored whenever both sides hold numbers, also when nothing was capped; the rationale names a missing number with its closest cited value. The check is not shown to the judge. |
| Prompt | the judge's system prompt names data items and "for data, numbers must match the cited cells"; rows reach it as a table with a `row` column. |
| Report | data excerpts keep their lines like code (md quotes each line, HTML a pre-wrapped block, LaTeX `\newline`); `\|`, `<`, `>` are escaped for LaTeX (`\textbar{}` …), since OT1 prints other glyphs. |
| Built since | the CSV and JSON viewers ([V2](#built-image-and-data-viewers-v2)); `search_sources` over rows, JSON values and log lines ([phase 3](#built-source-search-and-project-copies)). |

## Built: image and data viewers (V2)

Phase 3's viewers for `image` and `data` are built as described in
[Claim verification → Frontend](../claim-verification#frontend) and the guide's
[Data](../../guide/sources#data) and [Images](../../guide/sources#images). No backend change: they use the
S1/S3 routes as built. Where the build differs from or adds to the text above:

| Topic | Built |
|---|---|
| Row selectors | the server's spelling, `row:3` / `row:3-7` (the brief said `rows:`); `col:` and `cell:` name a column by its header unless the name would not read back as that column through `table.column` (empty, padded, all digits, or a repeat of an earlier name), then by its 1-based number. |
| CSV grid | `rowWindow` with 24 px rows; rows load in blocks of 200 (`content?offset=&limit=`) as they come into view; tables over 100 000 rows are shown in pages of 100 000 (a virtual list of 2 M rows would exceed the height browsers lay out). Selecting: row number (Shift: a range from the last one), header, cell; arrows/Page/Home/End move a cursor, Enter or Space select, Esc clears; a footer shows the clicked cell's whole value. |
| Row key | the *Row key* popover in the grid's bar (editors, the head, `view` mode) with a checkbox per column, *Save* and *Follow by content* (`row_key: null`); others see the key as a pill. The server's 422 (a key that repeats) is shown in the popover. |
| JSON | a tree of windows of 200 children (*n more entries* loads the next); a cited pointer opens its ancestors and loads further windows (of 1000) until it is listed; the chosen node pretty-printed beside the tree (not in the compact picker). The whole document has no row: clearing the selection cites it. |
| Logs | read from the version's raw bytes in one request and split as `resolve/logfile.py` splits them (BOM dropped, any line ending, trailing whitespace stripped), because the content route answers at most 5000 lines a call. |
| Data diff | CSV/TSV: a row diff of the first 20 000 rows of each version (LCS over row contents between the common head and tail, removed+added pairs shown as changed rows with *old → new* cells compared by column name, equal runs folded to two rows of context); it diffs by content even when a `row_key` is set. JSON (indented with `JSON.stringify`) and logs: the Monaco text diff, which now takes an optional `load`/`format`. |
| Image | zoom 0.1×fit … 32×, around the pointer; *Select area* / *Pan* switch plus middle-button pan; arrows nudge the rect (Shift ×10, Alt resizes), Esc clears, `+ − 0 1` zoom. Images over 2048 px a side show a `max_side=2048` PNG until the zoom needs more pixels, then the original bytes on top. Focus starts on the cited rect with 40 % margin (at most 8×). |
| Vision | `content.vision` for the selected region (the whole image without a selection) beside the image in view and focus mode, under *Vision model* with a *model output* pill; nothing is shown when the list is empty (no vision model, or no check asked yet). |
| Image diff | side by side, each canvas starting on its cited rect (previous amber, current blue), panned and zoomed independently; different dimensions show the note that the rectangle is lost. The `selector` crops of the image route are not used (framing the full images shows the same and keeps the context). |
| Not built | a synchronised zoom between the two sides of an image diff; multi-cell ranges (the grammar has none); a jump-to-row field for paged tables. |

## Built: viewers for web links and HTML artefacts (V1)

The `web` and `html` viewers are built as described in [Claim verification → Frontend](../claim-verification#frontend)
and [→ The sandboxed viewer](../claim-verification#the-sandboxed-viewer) (frontend only, no API change).
Where the build differs from or adds to the text above:

| Topic | Built |
|---|---|
| Frame | `<iframe sandbox="allow-scripts" referrerpolicy="no-referrer" allow="" :srcdoc>` from `GET …/document`, rendered only when `frame_csp` equals the ADR literal and the srcdoc starts with exactly `<!DOCTYPE html>` plus its meta (a plain prefix comparison, no pattern over the page; `lib/sources/artefact.ts`, which the guard also compares with `FRAME_CSP` of `sources/artefacts.py`). No `message` listener, no `src`, no raw route. |
| Navigation | refused by the SPA's `frame-src 'self'` (checked in Chromium for a link click and `location = …`); the frame is then left on the browser's error page, so the viewer has a *Reload* button that re-keys the frame. Nothing tells the viewer the page tried to leave (no channel back, by design). |
| Elements list | removed on 2026-12-29 (it repeated the page as rows of keys nobody read). Cited elements are marked on the page and a click on the page picks one, over one port that our own script opens before the page's scripts run; the rows above saying *no `message` listener* and *no channel back* describe the first build. |
| HTML diff | the default text diff over the static text (what the checker judges), not a side-by-side rendering of two pages. |
| Web selection | a drag gives the sentences it touches (`s:a-b`) when both ends lie in sentences, else the blocks (`p:a-b`); a click on a block `p:n`; a heading's **#** button its section `sec:n`. The ADR's "select a passage" names no unit; these are the units the resolver numbers. |
| Fetch state | `WebFetchBar` polls `GET …/sources/{source}` every 2 s while `fetch.state` is queued or fetching, then the source view reloads (a new head shows at once). A link without any version shows the same bar in the source view instead of "no such version". Failures are named by `code` (i18n), the server's message as a tooltip. *Refetch* is offered to editors on the head in the source view. |
| Web diff | blocks compared by their text (common prefix and suffix, then an LCS; a middle beyond 4 M cells is shown as removed then added), not Monaco's line diff; a sentence citation marks its block. |
| Not yet | the image and data viewers (V2); an e2e spec for these viewers (checked by vitest and a manual Playwright run). |

## Built: source search and project copies

The agent tool `search_sources` (the phase-3 item of §10), one search for it and the project chat, and
copying sources with a project copy, as described in [Claim verification → Sources](../claim-verification#sources)
(no migration). Where the build differs from or adds to the text above:

| Topic | Built |
|---|---|
| One search | `sources/search.py` over the resolvers' new hook `search_units(version)`; the chat's `search_sources` uses it too, so it now finds data and HTML. All words of the query (≤ 8, case-insensitive substrings) in one unit of a head version; older versions are not searched. |
| Units and selectors | code, note and log lines `L<n>`; CSV/TSV data rows `row:<n>` (cells joined by ` \| `, the header not repeated, so a column name does not match every row); JSON scalar values `key:<pointer>`, searched as `<pointer>: <value>` (key names are found); web sentences `s:<n>`; HTML: the innermost matching element `el:<id>` (a container whose descendant matched is dropped); images: the stored vision descriptions only (whole or `rect:…`), nothing when none is stored. |
| Hit shape | `{source, kind, name, path, format, confidential, version, seq, unit, selector, address, snippet}`; `snippet` ≤ 240 characters around the first word; `read_source` gives the unit whole. Tool arguments `query`, `kind`, `source`, `limit` (default 20, ≤ 50). |
| Confidential sources | **capped, not left out** (the ADR's own wording in §10, and `search_papers` does the same for confidential papers): per call at most `EXTERNAL_MAX_SENTENCES` snippets and `EXTERNAL_MAX_CHARS` characters over all confidential sources, each charged to the source's per-user 24 h budget (`audit_log.source_id`, shared with `read_source`). A source whose budget is spent is not searched at all, so every hit, even an address, costs budget and searching cannot probe a confidential source for free. Confidential images are never searched: their only text is the vision descriptions, which tokens never get (S3). The chat stays uncapped (internal). Parity row `sources.search`. |
| Project copies | `sources/copying.py`: every source (removed ones too) with all versions (same `seq` and hash; the blob is shared, the store is content-addressed and deletes nothing), `settings`, confidential flag, notes and `source_vision`; project-file sources point at the copy's file of the same path; a web source keeps versions and fetch facts, and a fetch queued or running for the original becomes `failed` in the copy (nothing is queued). `claim_source_evidence` of the copied claims is copied on the new ids. |
| Review state of copies | Copies did not carry the review at all before (only the pre-verification `status`/`verdict` columns), against the guide's "status is copied". Now the review (state, note, who, when) and the checker's result are copied for every claim; since fingerprints name source ids, a review or check whose fingerprint matched the original's current one moves to the copy's (verified stays verified), a stale one stays stale (`changed` stays `changed`). The review log is not copied. Superseded by [ADR 3 §7](./0003-untrusted-editors): copies keep the original's review as "verified in the original", not current. |
| Groups in copies (2026-12-15) | `writing/group_copying.py`: every group with name, description, position and sign-off; each copied claim joins the copy of its group. The group fingerprint names claim ids, so a sign-off current in the original (and whose members were all copied) gets the copy's fingerprint and stays `signed`; any other keeps the original's and shows `changed`. The sign-off log is not copied. Superseded by ADR 3 §7: the copy's group starts unsigned and shows the original's sign-off. Guard `test_a_project_copy_keeps_its_validation_groups_and_shows_sign_offs_as_from_the_original.py`. |

## Build plan

Phase 1 sets the shared seams. After it, the streams in phase 2 touch disjoint modules and can run in
parallel. Each stream ships its tools, parity rows, docs and guards in the same commit (agent
parity).

| Phase | Stream | Scope | Depends on |
|---|---|---|---|
| 0 | – | accept this ADR; collect fixtures from the earlier tool | – |
| 1 | S0 sources core | migration `NNN_sources`; `sources/` package (model, `address.py`, resolver interface, versions, blob store generalised); `claim_source_evidence`; `evidence.for_claims` union; fingerprint extension; visibility twins and budget; kinds **code** (upload + project file) and **note**; `source_follow`; base tools (`list_sources`, `get_source`, `read_source`, `upload_source`, `add_source`, `write_source_note`, `remove_source`) | – |
| 1 | G1 groups core | migration `NNN_validation_groups`; groups CRUD, `claims.group_id`, progress counts, sign-off with its fingerprint and log; group tools; sidecar `group` | – (independent of sources) |
| 2 | S1 data | CSV/TSV/JSON/log resolvers, `row_key`, deterministic number check | S0 |
| 2 | S2 web | `fetch.py` (SSRF, limits, switches), extraction, quote relocation, `refetch_source` | S0 |
| 2 | S3 images | rect resolver, pixel span hashes, the vision judge behind `LLM_VISION_MODEL`, `source_vision` | S0 |
| 2 | S4 HTML artefacts | `publish_artefact`, static extraction, inert raw route | S0 |
| 2 | F1 frontend sources | rail item, panel, source view, viewer framework, code and note viewers, version diff, attach flow | S0 API shapes (from this ADR) |
| 2 | F2 frontend groups | Verify grouping, header rows, sign-off dialog, margin chips, *Groups…* | G1 |
| 2 | R1 report | md/tex/html and zip export, `export_validation_report` | G1; source excerpts from S0 resolvers |
| 3 | per kind | viewers for CSV, JSON, web, image, sandboxed HTML (each joins S1–S4) | F1 |
| 3 | – | `search_sources`; docs ([Claim verification](../claim-verification), [Data model](../data-model), guide pages, `docs/agents/mcp.md`, CLAUDE.md rail and invariants); e2e | all |

Guards (named as the repo names them):

- `test_a_paper_only_claim_keeps_its_fingerprint_after_sources_land.py`
- `test_a_new_source_version_marks_citing_claims_changed_only_when_the_span_changed.py`
- `test_lost_source_evidence_turns_the_claim_changed_and_cannot_judge.py`
- `test_link_fetch_refuses_private_loopback_metadata_and_rebinding_addresses.py` (redirect hops included)
- `test_link_fetch_sends_only_the_url.py` (no cookies, referer, auth or body)
- `test_confidential_sources_reach_tokens_only_as_capped_budgeted_excerpts.py`
- `test_guests_list_confidential_sources_but_never_read_their_content.py` (since ADR 10)
- `test_the_checker_never_judges_notes_or_images_without_a_vision_model.py`
- `test_vision_output_is_stored_beside_the_text_layer_never_over_it.py`
- `test_html_artefacts_are_served_only_as_inert_attachments.py`
- `htmlArtefactFrameIsSandboxedWithoutSameOriginOrNetwork.test.ts`
- `test_agents_can_group_claims_but_never_sign_off_a_group.py`
- `test_a_signed_off_group_shows_changed_when_a_member_claim_changes.py`
- `test_validation_report_lists_claims_evidence_and_reviewers_and_withholds_confidential_excerpts.py`
- `test_every_evidence_reader_goes_through_for_claims.py`
- the existing parity guards, extended by the rows in §10.
