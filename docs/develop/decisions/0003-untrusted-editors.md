# ADR 3: Untrusted editors: roles, sharing and verification

Status: proposed (2026-12-15). The policy answers below were decided by the user the same day; the
design details await review. Containment of hostile content is [ADR 4](0004-one-pod-per-hostile-job).
Section 1 is built; its outcome is described in [Accounts and sign-in](../auth#who-is-external).
*Since [ADR 10](0010-confidential-protects-the-pdf) (2026-12-20)* the confidential flag protects only a
paper's PDF and full text: what §1 and §3 say guests and clones may not see of a confidential paper
(its existence, entry and evidence) is visible to them now; the un-flag confirmation names only what
then opens (agent tokens read it whole).

## Context

A security review on 2026-12-15 (report kept outside the repository, it holds exploit details)
assumed that people who are not fully trusted sometimes get write access to one project: the editor
role, an editor share link, or a `projects:write` / `git` token. It asked what such a person can do
beyond editing that one project. No cross-project object access by id was found, but:

- **Guests:** a signed-in non-member who opens a share link counts as a member for confidential
  material and for "only people verify" (`writing/project.py` `Who.is_external` ignores
  `share_link_id`).
- **Paper store:** papers are rows shared across projects. Any holder can replace a paper's PDF and
  metadata for all holders. An upload is bound to an existing row by a DOI, arXiv id or title found
  in the PDF, so confidential drafts can land on a row someone else holds.
- **Verification integrity:** verification and sign-off can be made to attest to something else:
  - the evidence file can change under a verified claim;
  - a sign-off ignores the group's name and description;
  - the Markdown report emits user text raw;
  - deleting a claim or group sheds its review log.
- **Excerpt budget:** the token budget for confidential papers can be switched off (a NUL in an
  argument makes the audit insert fail silently) or outlasted (a rolling 24 h window).
- **Roles and links:** editors mint editor share links that survive their removal, viewers copy a
  project and own its confidential papers in the copy, and anyone can enumerate the user directory
  and add people to projects without consent.

## Decision

### 1. One definition of "external"

A caller is external when it is a token, **or comes through a share link**, or is anonymous. The
rule lives in one function, used by `Who`, `access.common.Viewer`, the sources service and every
route that hides confidential material. A share-link visitor who is signed in keeps their name for
attribution but never gains member rights. `review.require_person` refuses share links. A guard test
"a signed-in stranger with a share link is a guest" runs every guest rule with a session as well as
anonymously.

### 2. Papers: each project owns its rows; only identical files share analysis

*Decided: reuse identical PDFs only.*

Built: [Data model → Projects hold the papers](../data-model#projects-hold-the-papers-audit) and
[Ingest](../ingest) (migration 020).

- A project's papers, their metadata and their files are its own rows. No write from one project
  changes what another sees.
- The **analysis of a file** (items, text layer, chunks, embeddings, crops) is keyed by the file's
  sha256 and reused when another project uploads byte-identical bytes. That reveals nothing: the
  uploader already holds the file.
- Adding a paper by DOI, arXiv id or title creates the project's own row from the public metadata
  lookup. It never brings another project's PDF.
- Identifiers and titles found inside an uploaded PDF only fill that project's own row (as
  suggestions); they never bind the upload to an existing row. Placeholder DOIs
  (`10.1145/nnnnnnn…`) are ignored.
- An upload without a confirmed public identifier still starts confidential (decision 2026-12-11).
- Generated BibTeX escapes or brace-balances every value.
- Migration: every existing shared row is split into one row per holding project, each keeping its
  metadata as last seen; files and analysis stay shared by sha256.

This retires the reuse lookup, title aliases across projects, `_split_off` and the existence oracle.

### 3. Un-flagging confidential: editors, confirmed and audited

*Decided: editors keep the right.* The dialog names what becomes visible (git clones, zips,
share-link guests, agent tokens whole). Every flip, either way, is written to `audit_log` and to the
project history, and shows in the owner's project settings as a recent change. Tokens still cannot
flip it.

Built: [Data model → The confidential flag](../data-model#the-confidential-flag).

### 4. Share links

*Decided: owner-only edit links.*

- Only owners create links with role `editor`; editors may create viewer and commenter links.
- Every link expires by default after 30 days and can be renewed.
- Removing or demoting a member revokes the links they created.
- The list shows each link's creator.

Built: [Accounts → Share links](../auth#share-links) (30 days is also the longest validity a creator can choose).

### 5. Four-eyes: a project setting

*Decided: the owner chooses per project.* `review_rule`:

| Value | Verify | Sign off a group |
|---|---|---|
| `relaxed` | anyone with the role | anyone with the role |
| `non_author_signoff` | anyone; own claims marked "self-verified" | someone who neither verified nor last edited any of its claims |
| `strict` | not the claim's author or last editor | not any verifier of its claims |

The validation report states the rule that applied, and always marks self-verification and
self-sign-off. Author and last editor come from server-side attribution (section 9), never from
display names.

Built: [Claim verification → Four-eyes](../claim-verification#four-eyes) (new projects
`non_author_signoff`, existing ones `relaxed`).

### 6. Verification binds to what was seen

These need no decision, only building:

- **Evidence keys** carry the evidence file's sha256 (paper items) as source spans already do. A new
  PDF version marks citing claims changed.
- **Verify and sign-off requests** send the fingerprint the person saw; the server answers 409 when
  it moved on.
- **The group fingerprint** covers its name and description.
- **The claim fingerprint** covers the enclosing sentence (`latex.sentence_around`) and the raw text
  including comments, not only the anchored span. The report notes that macros defined elsewhere
  are not covered.
- **Claims and groups are soft-deleted**, and their review and sign-off logs stay. Deleting a claim
  needs editor.
- **The Markdown report** escapes every interpolated value and puts the sign-off line before the
  description.
- **The checker's `status`** is written only by the checker job; `PATCH /claims` no longer accepts
  it.

Built: migration 022 and its data step; described in
[Claim verification](../claim-verification#fingerprint-and-changed-since-verified).

### 7. Project copies: owners only

*Decided: owners only.*

- Papers and sources confidential in the original stay confidential in the copy and **cannot be
  un-flagged there** (`project_papers.confidential_locked`).
- Reviews and sign-offs are carried as "verified in the original by X on D", shown as not current
  until someone re-verifies in the copy.

Built: [Data model → The confidential flag](../data-model#the-confidential-flag) (sources lock too).

### 8. Token budget for confidential papers

*Decided: lifetime cap per paper.*

- **Caps:** the 24 h rate stays. A lifetime cap per user and paper is added (25 % of the paper's
  text; the owner can reset it, and the reset is audited).
- **What counts:** captions, tables, equations, figure descriptions, `verify_claim` rationale and
  dropped-evidence text, and confidential sources' `meta` all count against the budget.
- **Fail closed:** the audit row and the budget charge are part of the tool call's transaction. If
  the row cannot be written, the call fails. `detail` is sanitised (NUL, surrogates) and capped.
- **Arguments:** REST tool arguments are validated against the tool signature, as MCP does.
- **Refusals:** scope refusals and unknown tools are audited too.

Built: lifetime cap, owner reset and field-by-field charging in `access/budget.py`
(docs/develop/agent-api.md "Exposure limits").

### 9. Attribution

- Every comment, suggestion, decision and resolution records the token or share link it came
  through. Token suggestions are `author_kind = agent` on every path, REST included.
- The UI and the report mark guests ("Name (guest)") and refuse a guest name equal to a member's
  display name. `GET /members` gives guests names only.
- Awareness identity (name, colour) is stamped by the server per socket; a peer can only update its
  own client id.
- Git history records the authenticated pusher per pushed range and shows the git author as
  unverified. Version labels refuse newlines and control characters.

Built (server side): [Accounts and sign-in → Who is external](../auth#who-is-external),
[Live editing → Presence](../live-editing#presence), [Git bridge](../git-bridge#history-restore-versions).

### 10. Guests may trigger work, under per-link quotas

*Decided: guests with quotas.* A link may start at most 20 compiles and 5 model checks per hour,
counted per link (all holders of the link share it). Members and tokens keep their own limits.
Synchronous model calls (`/check`, `/verify`, `/suggest-evidence`) get a per-user rate limit as well.

Built: [Accounts → Guest quotas](../auth#guest-quotas-and-model-call-limits) (members: 60 synchronous model calls an hour).

### 11. Members join by invitation; search stays as it is

*Decided: invitations.* Adding someone creates an invitation they accept or decline; the project
appears in their list only after accepting.

Member search stays as it is, matching anywhere in user and display names (revised by the user the same day). The institute's
directory lists every user anyway, so hiding names here would only make adding people harder. It
still returns only username and display name, to owners.

Built: `project_invitations` (migration 025, `projects/invitations.py`, routes `api/routes/invitations.py`);
`PUT /members` changes roles only; the search matches prefixes of the user name or a display-name word and
skips invited users; tokens neither invite nor answer (agent parity `project.invitations`). See
docs/develop/auth.md#invitations.

### 12. Fixes that need no decision

Built alongside, with their guard tests:

- **Origin check:** a middleware requires `Origin` to match `PUBLIC_BASE_URL` for unsafe methods
  and websocket handshakes that carry the session cookie; `strict_content_type=True` is set
  explicitly.
- **Headers on every response:** `frame-ancestors 'self'`, `object-src 'none'`, `base-uri 'self'`,
  `nosniff` (nginx).
- **draw.io:** served under a `sandbox` CSP.
- **Exported diagram SVG:** sanitised before it touches the DOM.
- **The bib hover:** escapes the file path.
- **Request bodies:** a small default body limit, raised only on upload routes and `/git/`;
  `limit_req` on `/api/auth/`.
- **Login limiter:** trusted-proxy configuration for the real client address; atomic check-and-count.
- **Log redaction:** nginx redacts share tokens in every path, including under a base path and in
  `/api/share/`.
- **Regex timeouts:** the search globs, the chat's `search_project`, the artefact preamble and the
  three quadratic source regexes become linear or run under the `regex` module's timeout.
- **HTML artefacts:** they get the doctype and CSP prepended unconditionally (the policy can no
  longer be skipped); later they are served from their own route with a real CSP header.
- **Git:** take the lock after receiving the pack; no gzip inflation for receive-pack;
  `receive.maxInputSize`; a per-repository quota; a small upload-pack buffer.
- **Storage:** one per-project byte and file quota in the store; streamed zips; blob garbage
  collection; `purge_expired` scheduled.
  Built (Git, Storage): docs/develop/git-bridge.md "Request bodies", docs/develop/data-model.md
  "Storage quotas and housekeeping".
- **Chat:** an allow-listed model; per-user turn limits; agent-authored replacements are withheld
  from external callers until a member accepts. Built: docs/develop/writing-agents.md ("Limits",
  "Suggestions").
- **Production refuses to start** with an empty or default `SECRET_PEPPER`; `/api/docs` is off
  outside development; the first-OIDC-admin rule applies only while no admin exists.
- **Report export:** looks up papers only within the report's project.

Built (web, auth, deployment): Origin check, headers, draw.io sandbox, SVG sanitising, bib hover,
request bodies and `limit_req`, login limiter, log redaction, pepper/docs/first-admin, report export
(docs/develop/auth.md, deployment.md, drawio.md).

## Consequences

- **Cross-project caching:** two projects working on the same paper share only its analysis, and
  only if they upload the same file. Metadata corrections are no longer shared; each project fixes
  its own.
- **Migration:** splitting shared rows touches `papers`, `project_papers`, `paper_aliases`,
  `claim_evidence` and the bib keys. It needs a migration with a guard test that every holder keeps
  its evidence.
- **Existing verifications:** evidence keys gain a file hash, so the fingerprint of every claim with
  paper evidence changes once. The migration recomputes stored fingerprints with the new formula
  instead of marking every claim changed.
- **Workflow:** invitations and owner-only edit links add a step for owners.

## Alternatives

| Question | Not chosen | Why |
|---|---|---|
| Four-eyes | sign-off by a non-author only; strict everywhere; marking only | the user prefers the owner to choose per project |
| Un-flag | owner only | editors keep the right; the audit and the owner's view make it visible |
| Papers | fork on write; shared rows with checks | sharing by DOI still hands one project's upload to another |
| Copy | editors copy with sticky flags; drop confidential papers from copies | the user chose owners only |
| Guest load | members only | the user prefers guests to keep compiling, with quotas |
| Member search | exact username or e-mail only | the user list is public in the connected directory anyway; the existing search keeps adding people easy |

## Open questions

- Default `review_rule` for new projects (proposal: `non_author_signoff`) and for existing ones
  (proposal: `relaxed`, so nothing changes until the owner chooses).
- Quota numbers: link compiles/checks per hour, lifetime excerpt share (25 %), link expiry (30 days).
- Whether an expired edit link keeps its git remote URL working for read-only fetches.
