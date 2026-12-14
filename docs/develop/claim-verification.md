# Claim verification

A **claim** links a sentence of the manuscript to evidence items (`<paper ref>#<item key>`). This page
covers how people verify those links, how the internal checker judges them first, and how sentences
agents write without evidence are found. User view: [Verifying claims](../guide/verifying-claims);
agent view: [Linking evidence while writing](../agents/mcp#linking-evidence-while-writing).
Migration `013_claim_verification.sql`; code in `backend/src/sqa_papers/writing/`.
Evidence beyond papers (code, data, web links, notes, images, HTML artefacts) is decided in
[ADR 2](./decisions/0002-validation-sources-and-groups); its validation groups, sign-off and report
are built (below, migration `019_validation_groups.sql`).

## Data model

| Where | What |
|---|---|
| `claims.review_state` | `unverified` \| `verified` \| `rejected`, with `review_note`, `reviewed_by`, `reviewed_at` and `review_fingerprint` (what was reviewed) |
| `claim_review_log` | every decision (state, note, fingerprint, user, time) |
| `claims.check_result`, `check_fingerprint`, `checked_at` | the checker's last judgement and the fingerprint it judged |
| `claims.created_via`, `claim_evidence.added_via` | who made the link: `user`, `guest`, `token`, `agent` (project chat), `checker`, `git` |
| `projects.claims_changed_at`, `claims_checked_at` | the checker's debounce |
| `written_statements` | sentences agents wrote (anchored), classified `pending` → `literature` \| `other`, or `dismissed` by a person |
| `suggestions.evidence` | `[{sentence, address}]` the project chat attaches to a proposed edit |
| `claim_review_log.evidence` | the evidence keys a review's fingerprint covered |
| `claims.group_id` | the claim's validation group (`NULL` = ungrouped; deleting a group ungroups) |
| `validation_groups` | per project: name (unique, case-insensitive), description, `position`, the stored sign-off (`signoff_state` `none`\|`signed`, `signoff_fingerprint`, note, who, when), `created_via` |
| `validation_group_log` | every sign-off and revoke with the members its fingerprint covered |

## Fingerprint and "changed since verified"

`review.fingerprint(quote, evidence_keys)` = sha256 over the anchored sentence — LaTeX comments
dropped, `~` and whitespace runs collapsed — and the sorted evidence keys `<paper id>#<item key>`
(confidential ones included). A review stores the fingerprint of that moment. On every read
(`claims.list_claims` → `review.decorate`) the current fingerprint is computed from the resolved
anchor; a reviewed claim whose fingerprint differs has the derived status **`changed`**. Nothing is
stored for it, so it cannot go stale: rewording the sentence, re-attaching it to other text, adding
or removing evidence all show, a reflow of the paragraph does not.

An orphaned anchor (the sentence was deleted) has no fingerprint: the claim's derived status is
**`orphaned`**, whatever its stored state. It is not counted as verified (`counts.done`), it matches
only the filters `orphaned` and `open` (not `verified`, `disagrees` or `unsupported`: the only useful
action is to re-attach it), `set_review` answers 409 for anything but `unverified`, and the views
offer *Re-attach* instead of Verify/Reject (Verify mode, review margin, claims overview; location
"text deleted"). The stored state is kept: re-attached to the same wording the old review holds
again, to another one it shows as `changed`. Agents see `orphaned` with a hint to `reattach_claim`.
Re-attach from the Verify mode switches to the editor and holds the annotations store until the
file's editor has placed its annotations (`reattachInEditor.ts`), so the switch never drops the
pending re-attach (guards `test_verify_an_orphaned_claim_is_never_counted_as_verified.py`,
`anOrphanedClaimIsReattachedNotVerified.test.ts`).

Why a fingerprint and not timestamps: `updated_at` changes for things that do not change what was
reviewed (notes, checker runs, kind), and a sentence edit does not touch the claim row at all (the
text lives in the Yjs document; anchors follow it).

## Only people verify

`review.require_person(who)` accepts only `Who.origin == "user"` with a user and no token, from the
commenter role up: agent tokens (REST route included), share-link guests and the project chat agent
(origin `agent`) get 403. No agent tool and no chat tool calls `set_review` or dismisses a statement
(guard `test_verify_agents_can_read_but_never_set_verified.py`, which also scans `access/` and
`chat/`). Agents read states and notes through `list_claim_reviews`. Parity: row `claims.verify`
in [Agent parity](./agent-parity).

## The checker

`link_check.check_claim(project_id, claim_id)`:

1. Reads the anchored sentence (`latex.strip_cites`) and the text of every evidence item (sentences,
   captions; confidential papers included — internal, behind the llm-proxy) in one short transaction.
2. Asks the judge (system prompt with the `VERIFY_JUDGE` marker, so the offline mock answers by word
   overlap) with the items as numbered candidates; `access.verify.parse_verdict` drops invented keys
   and `apply_number_check` downgrades `supported` when a number of the sentence is missing. Labels
   map to `supports` / `partly` / `does_not_support` (`refuted` sets `contradicted`); no usable text
   → `cannot_judge`. The first evidence key named is the **decisive** item (address, page, rects).
3. **Fix**: when the verdict is not `supports`, no person verified the claim and it cites papers of
   the project (at most 3), `access.verify.verify` searches each for a supporting sentence; the first
   one not linked yet is attached with `added_via = 'checker'` (no user), the verdict becomes
   `supports` with `previous` kept. The checker never removes evidence.
4. Stores `check_result`, `check_fingerprint` (of the sentence it read plus the keys after its own
   additions, so its fix does not make the claim due again) and maps the verdict onto the claim's
   `status` (`supported` / `partial` / `unsupported` / `unchecked`, `error` on a failed call).

Model calls run without a pooled connection held.

**When it runs.** `claims.changed()` (every claim/evidence change) sets `projects.claims_changed_at`;
document updates set `projects.updated_at`. The worker imports `writing.check_worker`, whose thread
calls `link_check.sweep_once()` every 3 s: one `UPDATE … FOR UPDATE SKIP LOCKED` claims a project
whose last change is newer than its last sweep and older than 8 s (or whose last sweep is 60 s old
while changes keep coming) and queues a `claim_check` job (deduplicated per project). The job checks
only claims whose current fingerprint differs from `check_fingerprint` (at most 40 per job; the rest
makes the project due again), then classifies pending agent sentences. It works in phases so its
model requests come grouped by model: first the judge for every due claim, then, for the claims
whose link does not hold, one embedding request for all their sentences and the searches in the
cited papers, then the verdicts on what was found ([model calls and switches](./llm-calls)). Before
every model call it calls `llm_priority.yield_to_turns()`, so a streaming chat turn goes first. On demand: `POST
…/claims/{id}/check` (members, synchronous) and `request_claim_check` (agents, queued).

## Unsupported statements

`statements.record_diff` runs after every token write (`edit_project_file`, `write_project_file`)
and `agent_evidence.on_accept` after a person accepts a project-chat suggestion: the sentences the
new text touches (`latex.boundaries`, at most 200, at least 5 words, no `\begin`/`\end`/comments) are
anchored and stored as `pending`. The check job classifies them: a sentence with a cite is literature;
the rest goes to the model in batches of 40 (`STATEMENT_CLASSIFIER`), and when the model gives no
usable answer (the mock never does) a phrase heuristic decides (`et al.`, "prior work", "has been
shown", …, not "We …"). A `literature` statement is **unsupported** while no claim with evidence
covers at least half of it (computed on read). People dismiss it (`POST …/statements/{id}/dismiss`);
agents fix it with `link_evidence`.

## The project chat links its own evidence

`propose_edit` takes `evidence: [{sentence, address}]` — sentences must occur in the replacement
(`agent_evidence.validate`). On accept each sentence becomes a claim (or joins the claim covering it)
with the evidence, `created_via = added_via = 'agent'`, `created_by` = the chat owner. One bad
address is logged and skipped (savepoint), it never undoes the accept.

## Visibility

Every claim view — `GET /claims`, `GET /verify`, `list_project_claims`, `list_claim_reviews`, the
tools' answers — comes from `claims.list_claims` with the caller's view `claims.views(who)`
(decision 2026-12-11, `Who.hides_confidential` / `access.visibility`):

| Caller | Confidential evidence | Item text and evidence notes | Checker rationale and decisive quote |
|---|---|---|---|
| member | yes | yes | yes |
| agent token | yes: link, cite, see, remove | text of open papers only (confidential ones as address + locator); no notes (free text that may quote any paper) | only for claims whose evidence is all open, and only while the result is current |
| share-link guest | never (not listed, attach/remove answer 404) | no | never |

Why tokens get the rationale: the external agent works with the checker — it must learn why a link
fails to fix it — and for open papers it may read the whole paper anyway. The rationale is model text
written over all of a claim's evidence, so a claim with confidential evidence (or a stale result that
may describe evidence that has gone since) keeps it back. Confidential item text reaches tokens only
through the capped, budgeted paper tools; the simple, consistent choice for claim views is address +
locator, not a second capped channel. The checker's decisive item and `added` addresses appear only
when that evidence is in the caller's view. The legacy `verdict` of the manual verify (quotes from any
cited paper) and the internal checker route stay members-only.

## Verify queue

`verify_queue.queue` merges claims and unsupported statements, sorts them in reading order
(`doc_order`: the main file from the top, `\input`/`\include`/`\subfile` targets at their place,
recursively; files never reached after it by path; orphans last) and adds a few source lines around
each sentence. Filters (`open`, `unverified`, `changed`, `orphaned`, `rejected`, `verified`,
`disagrees`, `unsupported`, `all`) have the same rule on server and client (`lib/annotations/review.ts`
`matchesFilter`).

### Large queues

Listing claims reads their anchors, evidence and review state in bulk (`claims.list_claims`: one
query each; `anchored.as_json` resolves only the anchors asked for, not every comment's of the
project), and the contexts split each file into lines once. `GET /verify?ids=…` (and
`list_claim_reviews(ids=…)`, at most 200) returns only the named claims and statements, in reading
order, with the counts of the whole queue: the counts stay exact, because "changed since verified"
depends on every claim's current sentence. There is no paging: 1000 claims are one load of about
2 MB when the mode opens; afterwards the page asks only for what changed.

In the browser (`useVerifyQueue`, `lib/annotations/verifyQueueUpdates.ts`) a `claims` event names
its claim (or statement); a burst is collected (250 ms debounce, at most 1 s) and fetched in one
`ids` request, and the items are replaced in place. A new item, an event without an id (`*`) or
counts that no longer add up (`counts.all` ≠ the items held, e.g. a statement covered by new
evidence) reload the queue. One request at a time. The list (`QueueList.vue`, `lib/rowWindow.ts`)
renders only the rows in view plus eight each side; every row has one height (the sentence always
takes two lines), spacer rows above and below keep the scroll height, the current row is scrolled
to by its index, and Home/End reach the ends of the whole queue.

## Validation groups

`writing/groups.py`; routes `api/routes/project_validation_groups.py`; tools
`access/project_tools/groups.py`.

- **Progress** (`groups.progress`) is computed from `claims.list_claims` on every read, in the
  caller's claim view like the queue's counts: `total`, review statuses (`unverified`, `verified`,
  `rejected`, `changed`), the checker's current verdict (`supports`, `partly`, `does_not_support`,
  `cannot_judge`, or `pending` while none is current) and `unsupported` (no evidence, or the checker
  says `does_not_support`). `GET /verify?group=<id|none>` and `list_claim_reviews(group=…)` limit the
  queue (items and counts) to one group.
- **Sign-off**: `PUT …/validation-groups/{id}/signoff {note}` needs a person (`review.require_person`:
  no token, guest or chat agent) with the editor role, a group with at least one claim and every
  member `verified`; otherwise 409 with `blocking: [{claim, fingerprint, status, path, sentence}]`.
  It stores `groups.fingerprint(members)` — sha256 (first 32 hex, like the claim fingerprint) over
  the sorted lines `<claim id> <claim fingerprint> <claim status>` — and logs it.
  `DELETE …/signoff` revokes (logged too). The status `none` / `signed` / `changed` is derived on
  every read: a member joining or leaving, a rewritten sentence, new or removed evidence, or a new
  review changes the fingerprint. Nothing is reset by triggers, so it cannot go stale.
- **Managing** (create, rename, describe, move with `position`, delete, `POST …/assign {claims,
  group_id}`): editor role, people and agent tokens; share-link guests read only. Events: `groups`
  (managing, sign-off) and `claims` for the moved claims (no new check: the link is the same).
- **Git**: `.sqa/claims.json` names a grouped claim's group (`"group": "RQ1"`); a pushed name joins
  that group (created with `created_via = 'git'`), `null` ungroups, a missing key keeps the group.
- Agents never sign off: no tool calls `groups.sign_off` / `groups.revoke` (scanned with
  `set_review` in `test_verify_agents_can_read_but_never_set_verified.py`); parity row
  `validation.signoff` is excluded.

## Validation report

`writing/validation_report.py` collects, `writing/report_formats.py` renders (`md`, `tex`, `html`,
`zip`); `GET …/validation-groups/report?group=&format=` (members and agent tokens; share-link guests
403) and the tool `export_validation_report` (text, or the zip as base64). One group, or every group
in order plus an *Ungrouped* part when there are ungrouped claims. The report leaves the house, so it
follows the external rules whoever exports: evidence the project holds confidentially is left out and
counted (`n evidence items withheld (confidential)`), and the checker's rationale appears only for
claims whose evidence is all open and whose check is current. Reviewers and signers appear by display
name (ADR 2 open question 4). LaTeX is a fragment for `\input` (escaped; `longtable` and `url` only),
HTML one page with inline CSS and no scripts; the zip adds `evidence/<n>-<address>.txt` with each
cited excerpt. Source evidence (`src:` addresses, ADR 2) goes through `validation_report.source_entry`,
the hook the sources stream fills.

## Frontend

- `views/project/VerifyView.vue` (rail section `verify`, `components/verify/*`): queue, sentence in
  context, evidence with `PdfViewer` (focus via the pdf store's `openAt` with the evidence locator),
  keyboard (`keyAction`).
- Editor: `annotations/editor/decorations.ts` adds per claim line a glyph-margin mark
  `annot-vmark is-<state>` (lucide icon as CSS mask, colour from `markerLook`; several claims on a
  line show the most urgent) and the hover (trusted markdown with `command:` links to
  `sqa.claim.verify|reject|open`, registered once per page with `monaco.editor.registerCommand`).
  Claim underlines turn solid when verified and wavy when rejected.
- Review margin and claims overview: `parts/ReviewControls.vue` in `ClaimRow`.
- Validation groups: `lib/annotations/groups.ts` (pure: header rows, scope, sign-off rules),
  `lib/annotations/groupsStore.ts` (shared store, reloads on `groups` and `claims` events),
  `components/verify/groups/*` (group bar, header row, *Groups…*, sign-off dialog, assign popover,
  pills), `components/verify/useVerifyGroups.ts` (group by group, selection, key G); the margin's
  chips (`margin/MarginGroupChips.vue`, `reviewMargin.group`) and the group pill and *Move to group*
  in `ClaimRow`.

## Guards

`test_verify_a_changed_sentence_or_evidence_shows_as_changed_since_verified.py`,
`test_verify_agents_can_read_but_never_set_verified.py`,
`test_verify_queue_shows_callers_only_the_evidence_their_claims_view_allows.py`,
`test_verify_the_checker_runs_after_linking_and_stores_verdicts.py`,
`test_verify_agent_written_sentences_get_evidence_or_are_flagged.py`,
`test_verify_queue_updates_the_named_claims_and_keeps_counts_exact.py`,
`test_agents_can_group_claims_but_never_sign_off_a_group.py`,
`test_a_signed_off_group_shows_changed_when_a_member_claim_changes.py`,
`test_validation_report_lists_claims_evidence_and_reviewers_without_confidential_items.py`,
`test_a_claims_validation_group_travels_through_git_by_name.py`, vitest
`verifyGroupsClaimsUnderHeaderRowsAndSignsOffOnlyVerifiedGroups.test.ts`,
`test_verify_an_orphaned_claim_is_never_counted_as_verified.py`, vitest
`anOrphanedClaimIsReattachedNotVerified.test.ts`,
`verifyModeMarksStatesAndWalksTheQueueByKeyboard.test.ts`,
`verifyQueueRendersOnlyTheRowsInViewAndUpdatesItemsInPlace.test.ts`,
`aMarkIsScrolledIntoViewUntilItSettlesOrTheReaderTakesOver.test.ts` and
`annotationDecorationsMapAnchorsOntoMonacoRanges.test.ts`, e2e
`writing-verify-mode-walks-claims-by-keyboard.spec.ts` and
`long-pdfs-margins-and-queues-render-only-what-is-in-view.spec.ts`.
