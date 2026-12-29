# Claim verification

A **claim** links a sentence of the manuscript to evidence items (`<paper ref>#<item key>`, or a span
of a project source, `src:<key>@<version>#<selector>`; see [Sources](#sources)). This page
covers how people verify those links, how the internal checker judges them first, and how sentences
agents write without evidence are found. User view: [Verifying claims](../guide/verifying-claims);
agent view: [Linking evidence while writing](../agents/mcp#linking-evidence-while-writing).
Migration `013_claim_verification.sql`; code in `backend/src/sqa_papers/writing/`.
Evidence beyond papers (code, data, web links, notes, images, HTML artefacts) is decided in
[ADR 2](./decisions/0002-validation-sources-and-groups); its validation groups, sign-off and report
are built (below, migration `019_validation_groups.sql`), and so are code, note, web link, HTML
artefact and image sources ([Sources](#sources), migration `018_sources.sql`); data sources follow.

## Data model

| Where | What |
|---|---|
| `claims.review_state` | `unverified` \| `verified` \| `rejected`, with `review_note`, `reviewed_by`, `reviewed_at` and `review_fingerprint` (what was reviewed) |
| `claim_review_log` | every decision (state, note, fingerprint, user, time) |
| `claims.check_result`, `check_fingerprint`, `checked_at` | the checker's last judgement and the fingerprint it judged |
| `claims.created_via`, `claim_evidence.added_via` | who made the link: `user`, `guest`, `token`, `agent` (project chat), `checker`, `git` |
| `claim_evidence.quote`, `locator`, `state` | the text and locator of the paper item at attach time; `current` \| `lost` (a re-analysis of the file dropped the sentence: key `lost:<old key>`, pinned to the quote; [Ingest → Re-analysing a file](./ingest#re-analysing-a-file)) |
| `projects.claims_changed_at`, `claims_checked_at` | the checker's debounce |
| `written_statements` | needs-evidence marks (migration `038`): the anchored passage, `note`, who set it (`written_via` `user` \| `token` \| `agent`, `user_id`, `token_id`) |
| `suggestions.evidence` | `[{sentence, address}]` the project chat attaches to a proposed edit |
| `claim_review_log.evidence` | the evidence keys a review's fingerprint covered |
| `claims.deleted_at`, `deleted_by`; `validation_groups.deleted_at`, `deleted_by` | soft deletion (migration `022`): the row and its review or sign-off log stay, every reader skips it |
| `sources`, `source_versions`, `claim_source_evidence` | project sources, their immutable versions and the spans claims cite ([Sources](#sources)) |
| `claims.group_id` | the claim's validation group (`NULL` = ungrouped; deleting a group ungroups) |
| `validation_groups` | per project: name (unique, case-insensitive), description, `position`, the stored sign-off (`signoff_state` `none`\|`signed`, `signoff_fingerprint`, note, who, when), `created_via` |
| `validation_group_log` | every sign-off and revoke with the members its fingerprint covered |
| `projects.review_rule` | the four-eyes rule: `relaxed` \| `non_author_signoff` \| `strict` ([Four-eyes](#four-eyes)) |
| `claims.last_edited_by`, `last_edited_via`, `last_edited_at`, `edited_quote` | the claim's last editor and the sha256 of its passage at that edit |
| `claims.review_self`, `review_rule`; `claim_review_log.self_review`, `review_rule` | a review by the claim's author or a last editor, and the rule it was made under |
| `validation_groups.signoff_self`, `signoff_rule`; `validation_group_log.self_signoff`, `review_rule` | a sign-off by someone who wrote, last edited or verified a member claim, and its rule |
| `file_editors` | who wrote to a text file, kept when its update log is compacted |

## Fingerprint and "changed since verified"

`review.fingerprint(quote, evidence_keys, sentence)` = sha256 over the anchored text, the sentence(s)
enclosing it (`review.sentences`: `latex.sentence_around`, widened to the anchored span; each file is
read once and its boundaries bisected) and the sorted evidence keys (confidential ones included). Text
is compared with its LaTeX comments **kept** (the line break that ends a comment is kept too, so words
moved into or out of a comment show); `~` and other whitespace runs are collapsed. A paper evidence key
is `<paper id>#<item key>=<sha256 of the evidence file>` (`=none` when the file is gone), so a new PDF
version under the same address changes it (ADR 3 §6, guard
`test_a_new_pdf_version_under_a_cited_item_marks_the_verified_claim_changed.py`). A review stores the
fingerprint of that moment. On every read (`claims.list_claims` → `review.decorate` →
`review.fingerprints`) the current fingerprint is computed from the resolved anchor; a reviewed claim
whose fingerprint differs has the derived status **`changed`**. Nothing is stored for it, so it cannot
go stale: rewording the sentence or the words around the anchored span ("It is not the case that …"),
editing a comment inside it, re-attaching it to other text, adding or removing evidence, or relinking
an item from a new PDF version all show; a reflow of the paragraph does not. Not covered: macros
defined elsewhere and `\input` files (the validation report says so).

**Reviews bind to what was seen.** `PUT …/claims/{id}/review {state, note, fingerprint}` names the
claim fingerprint the person saw (`claim.fingerprint` of the list they read): 422 without it for
`verified` / `rejected`, **409 `moved`** when the claim changed in between (nothing is recorded; the
browser reloads the item and the person looks again). Resetting to `unverified` needs none
(`review.require_seen`, guard
`test_a_review_names_the_fingerprint_it_saw_and_is_refused_when_the_claim_moved_on.py`).

**Deleting** a claim needs the editor role (REST and `delete_claim`) and is soft (`claims.soft_delete`):
the claim leaves every view, its row, anchor and `claim_review_log` stay, so deleting and re-creating
cannot shed a rejection; a git push's `deleted` ids are soft-deleted the same way, and a pushed id of a
deleted claim creates a fresh claim (guard
`test_a_deleted_claim_keeps_its_review_log_and_only_editors_delete_claims.py`).

**Migration 022** changed the formula. Its data step (`migrations/022_verification_binds_to_what_was_seen.py`,
run by `db.run_migrations` after the SQL files) recomputes every stored `review_fingerprint`,
`check_fingerprint` and sign-off fingerprint that matched the old formula, so existing verifications
and sign-offs stay current and no check is due again; one that was already stale stays `changed`
(guard `test_existing_verifications_survive_the_fingerprint_change.py`, which pins the frozen old
formula with the literal of migration 013). The old formula names the evidence's paper row, and
migration 020 (applied before, as every SQL file runs before the data steps) had moved the evidence of
all holders of a shared paper but the first to a clone. So the step evaluates the old formula with the
id of the row a clone was split from (`paper_split_clones`, written by 020) and then drops that table:
it served only this comparison, and keeping it would leave a link from one project's rows to another's
(ADR 3 §2). Every holder's verified claims and signed groups stay current (guard
`test_a_split_paper_keeps_every_holders_verifications_current.py`).

**What changed** (`writing/review_changes.py`, 2026-12-20). A `changed` claim carries
`review.changed = {text, evidence}`: the review log row its review wrote keeps the evidence keys the
person saw (`claim_review_log.evidence`), so `text` is whether the fingerprint over today's passage and
sentence with those *reviewed* keys differs from the reviewed one, and `evidence` lists every item
`added`, `removed` or cited in a `new_version` since (`{address, change}`; a new PDF under a cited item,
a changed source span). Reviews from before the log kept keys say `null` (unknown). Share-link guests
see only evidence in their view and nothing removed. The claim stays `changed` and uncounted either
way — the reviewer never saw the new evidence — but an evidence-only change is re-confirmed in one step:
*Still verified* / *Still rejected* re-sends the same state and note on the new fingerprint (review
margin, Verify, phone). The queue's counts tell the two apart: `verified` (and `done`) count current
verified reviews; `reviewed_verified` / `reviewed_rejected` count people's stored states whatever
changed since; `changed_evidence_only` counts the `changed` claims whose text is as reviewed (guards
`test_a_changed_review_says_whether_the_text_or_only_the_evidence_changed.py`,
`aChangedReviewSaysWhatChangedAndKeepsAnEvidenceOnlyChangeInOneStep.test.ts`).

An orphaned anchor (the sentence was deleted) has no fingerprint: the claim's derived status is
**`orphaned`**, whatever its stored state. It is not counted as verified (`counts.done`), it matches
only the filters `orphaned` and `open` (not `verified`, `disagrees` or `unsupported`: the only useful
action is to re-attach it), `set_review` answers 409 for anything but `unverified`, and the views
offer *Re-attach* instead of Verify/Reject (the Claims area, Review panel; location
"text deleted"). The stored state is kept: re-attached to the same wording the old review holds
again, to another one it shows as `changed`. Agents see `orphaned` with a hint to `reattach_claim`.
Re-attach from the Verify mode switches to the editor and holds the annotations store until the
file's editor has placed its annotations (`reattachInEditor.ts`), so the switch never drops the
pending re-attach (guards `test_verify_an_orphaned_claim_is_never_counted_as_verified.py`,
`anOrphanedClaimIsReattachedNotVerified.test.ts`).

Source evidence adds its own keys to the same sorted list: `src:<source id>=<span sha256>` for a
current span (the hash of the cited text, so a span that only moved to other lines keeps the key) and
`src:<source id>#<selector>=lost` for a span that could not be followed. Lost paper evidence keeps the
paper key form with its key `lost:<old key>`, so losing it changes the fingerprint, and a re-analysis
that moves evidence to a new key of the same text moves the stored fingerprints with it. A claim with paper evidence
only keeps its keys, and so its fingerprint, while sources land or other claims cite them (guard
`test_a_paper_only_claim_keeps_its_fingerprint_after_sources_land.py`, which also pins the formula with
a literal fingerprint).

Why a fingerprint and not timestamps: `updated_at` changes for things that do not change what was
reviewed (notes, checker runs, kind), and a sentence edit does not touch the claim row at all (the
text lives in the Yjs document; anchors follow it).

## Only people verify

`review.require_person(who)` accepts only `Who.is_person` (a signed-in member: not external in the
sense of `access.common.is_external`, origin `user`), from the commenter role up: agent tokens (REST
route included), share-link guests — also a signed-in account that came through a link — and the
project chat agent (origin `agent`) get 403 ([Accounts and sign-in](./auth#who-is-external)). No agent tool and no chat tool calls `set_review`
(guard `test_verify_agents_can_read_but_never_set_verified.py`, which also scans `access/` and
`chat/`). Agents read states and notes through `list_claim_reviews`. Parity: row `claims.verify`
in [Agent parity](./agent-parity).

## Four-eyes

The owner chooses per project how independent verification and sign-off must be (ADR 3 §5; project
settings → *Review*, `PUT /api/projects/{id}/review-rule`, owner in person only: no token, no share
link; parity row `project.review_rule` is excluded). `writing/four_eyes.py`:

| `review_rule` | Verify | Sign off a group |
|---|---|---|
| `relaxed` | anyone with the role | anyone with the role |
| `non_author_signoff` | anyone; own claims marked self-verified | someone who neither verified nor last edited any of its claims |
| `strict` | not the claim's author or a last editor | not anyone who verified or last edited one of its claims |

`strict` keeps the `non_author_signoff` sign-off condition (a last editor may not sign off either), so
each rule is at least as strict as the one before. The verify rule applies to `verified`; rejecting or
resetting one's own claim stays open. A refusal is 403 with code `review_rule`.

**Defaults.** Projects created after migration 023 start `non_author_signoff`; projects that existed
before keep `relaxed`, so nothing changes until their owner chooses (the ADR's proposal). Copies take
the default of a new project.

**Attribution** is server-side, never by display name. The author is `claims.created_by` (an agent
token acts as its owner; the project chat as the person chatting; a git push as the authenticated
pusher). The last editor is `claims.last_edited_by`, set by `four_eyes.record_edit` on every change of
the claim through the app, a tool or a push (only when the push changed it). The sentence itself is
edited in the documents, so the claim also stores the sha256 of its passage at that edit
(`edited_quote`); when the passage differs now, everyone who wrote to its file since
(`ydoc_updates`, and `file_editors`, which compaction fills) counts as a last editor too. That is
coarse on purpose: someone who edited elsewhere in the same file after the passage changed counts as
well. Per-edit attribution is not kept beyond that.

**Marking.** Under every rule a review by the claim's author or a last editor is stored as
`review_self` (API `review.self`), a sign-off by someone who wrote, last edited or verified a member
claim as `signoff_self` (API `signoff.self`), each with the rule in force. The validation report states
the project's rule at its top and marks every self-verification and self-sign-off.

## The checker

`link_check.check_claim(project_id, claim_id)`:

1. Reads the anchored passage (`latex.strip_cites`), its **context** and the text of every evidence
   item (sentences, captions; confidential papers included — internal, behind the llm-proxy) in one
   short transaction. The context (`review.surroundings` → `latex.context_finder`) is the title of the
   last heading before the claim in its file, up to two sentences before it in its paragraph (never
   across a blank line or a structural command such as `\section`, at most `MAX_CONTEXT_CHARS`, cut at
   its start) and, when the claim covers only part of a sentence, the whole sentence.
2. Asks the judge (system prompt with the `VERIFY_JUDGE` marker, so the offline mock answers by word
   overlap) with the items as numbered candidates. The user message is

   ```text
   SECTION: <heading>
   CONTEXT (not judged): <sentences before the claim>
   SENTENCE (the claim is part of it; the rest is context): <whole sentence>
   CLAIM: <anchored passage, each cite a [cite: key, …] marker where it stands>

   CANDIDATES:
   [E1] (p. 3) <evidence text>
   ```

   (lines without content are left out). The system prompt says the context is only for reading —
   what "it" or "this method" refers to — and the claim alone is judged: the evidence must support the
   claim, not the context (guard
   `test_the_checker_reads_the_sentences_before_a_claim_and_its_section_as_context_only.py`).
   **Citation scope.** A citation supports the words it is attached to, not the whole sentence
   (`latex.mark_cites` keeps each cite as a marker where it stands; the SENTENCE line too). The system
   prompt says so: with a marker in the claim, the judge judges the term, name or clause right before
   it and a general explanation of that term that directly follows it; what the authors add of their
   own (their tool, what they apply the cited work to, "here …", "we …") is context and need not be in
   the evidence; without a marker the whole claim is judged. It carries the worked example "…, we apply
   chaos engineering [10]: it injects production faults into a running system and checks an
   invariant, here convergence." (the cite backs chaos engineering and what it is, not NOTE or
   convergence). The answer names the part judged in `checked` (`parse_verdict` keeps it, at most 400
   characters), stored in `check_result.checked` and shown under the rationale; it is model text, so
   claim views strip it with the rationale. The number check then compares only the numbers of
   that part when it really is a part of the claim (`link_check.checked_scope`), else of the whole
   claim (guard `test_the_checker_judges_only_what_a_citation_supports.py`). Agents are told the
   same from the other end: anchor a claim on the clause its citation supports (agent guide,
   `link_evidence`, the project chat's `propose_edit` evidence). Headings
   of another file (a section opened in the main file, the claim in an `\input` file) are not looked
   up. `access.verify.parse_verdict` drops invented keys and `apply_number_check` downgrades `supported` when a number of the sentence is missing. Labels
   map to `supports` / `partly` / `does_not_support` (`refuted` sets `contradicted`); no usable text
   → `cannot_judge`. The first evidence key named is the **decisive** item (address, page, rects).
3. **Fix**: when the verdict is not `supports`, no person verified the claim and it cites papers of
   the project (at most 3), `access.verify.verify` searches each for a supporting sentence; the first
   one not linked yet is attached with `added_via = 'checker'` (no user), the verdict becomes
   `supports` with `previous` kept. The checker never removes evidence.
   **Proposed evidence.** When the verdict is `partly` and no sentence supports the claim alone, the
   first sentence the search finds `partially` supporting it (not linked, not dismissed) is judged
   together with the linked evidence (`link_check.propose`, one more chat call). If the two support
   the claim, it is stored as `check_result.proposal` (the decisive shape: address, paper, item key,
   page, rects, quote, plus the rationale of that judgement); nothing is attached. People add it with
   the ordinary add-evidence route (the fingerprint changes, the claim is checked again), or dismiss
   it: `POST …/claims/{id}/check/proposal/dismiss` (commenter role up; refused to share-link guests)
   clears it and appends its address to `check_result.dismissed`, which every later check carries over
   and leaves out of both the fix and the proposal. Agent tokens read the proposal in
   `list_claim_reviews` as address, paper ref, item key, title and page only (the text through the
   paper tools, capped when confidential) and drop it with `dismiss_checker_proposal`; guests get
   neither proposal nor dismissed list (`review._proposal_view`; guard
   `test_a_partly_claim_gets_a_proposed_item_that_people_and_agents_take_or_dismiss.py`).
   Passages a quote search in a cited work found for the claim (ADR 12 §6) are separate proposals,
   possibly several: `evidence_proposals` (docs/develop/ingest.md, "What a citation backs"), in
   `list_claims` as `proposals` (their text for members only, nothing for guests), taken with the
   add-evidence route, dropped with `POST …/claims/{id}/proposals/{proposal}/dismiss` or
   `dismiss_evidence_proposal`; agent tokens see them in `list_claim_reviews` as addresses.
   **Secondary citations** (ADR 12 §8). An evidence sentence that itself cites other work reaches the
   judge with a `CITES:` line after it ("[34] = Smith et al., 2020, <title>", `references.cited_works`:
   the reference it names in its paper's list and the project paper that is, if any); the system
   prompt says the line does not change the label. The result keeps them as `check_result.cites`, and
   the check shows "This evidence cites …" with the reference card (`CheckCites.vue`). Agent tokens
   get the list only on claims without confidential evidence (it is reference-list text), guests never
   (`review._check_view`). Guards:
   `test_the_checker_names_the_works_an_evidence_sentence_cites_without_changing_its_verdict.py`,
   `theCheckSaysWhichWorksItsEvidenceCitesWithTheirReferenceCard.test.ts`.
4. Stores `check_result` (with `context_fp`, `review.context_fingerprint`: the sha256 of the
   sentences before the claim it read as context), `check_fingerprint` (of the sentence it read plus
   the keys after its own additions, so its fix does not make the claim due again) and maps the verdict onto the claim's
   `status` (`supported` / `partial` / `unsupported` / `unchecked`, `error` on a failed call). Only
   the checker writes `status` (and the legacy members-only manual verify, `POST …/claims/{id}/verify`,
   which no view calls any more: its `verdict` is shown nowhere):
   `PATCH …/claims/{id}` takes kind, cite keys and note and refuses any other field with 422.

Model calls run without a pooled connection held.

**Images and the vision judge** (ADR 2 §6; decided 2026-12-14: "vision judge, but only if a VLM is
configured"). Image evidence has no text, so the text judge never sees it. Without `LLM_VISION_MODEL`
it is listed with the reason "images are verified by people (no vision model is configured)", and a
claim whose evidence is images (and notes) only is `cannot_judge` without any model call. With it,
`sources/vision.py` crops each cited region (the whole image for no selector), scales it to at most
1536 px a side and sends it with the sentence (prompt marker `VISION_JUDGE`) to that model through
`llm.vision_completion`, the one path pixels take to a model (behind the llm-proxy; the offline mock
names the region's mean colour). Each answer is `{description, label, rationale}`: the description goes
to `source_vision` (per version, region and model, never into a text layer), the verdict to
`check_result.vision[]` (`address`, `region`, `model`, `label`, `description`, `rationale`, or
`error`). The claim's verdict is the best of the text verdict and the vision verdicts (`_RANK`),
`contradicted` when any refutes; when a vision verdict wins, the decisive item is the image with its
rect and the rationale starts "Vision model <name>:".

**When it runs.** `claims.changed()` (every claim/evidence change) sets `projects.claims_changed_at`;
document updates set `projects.updated_at`. The worker imports `writing.check_worker`, whose thread
calls `link_check.sweep_once()` every 3 s: one `UPDATE … FOR UPDATE SKIP LOCKED` claims a project
whose last change is newer than its last sweep and older than 8 s (or whose last sweep is 60 s old
while changes keep coming) and queues a `claim_check` job (deduplicated per project). The job checks
only **due** claims (`review.check_due`, at most 40 per job; the rest makes the project due again):
their current fingerprint differs from `check_fingerprint` — the passage, its sentence or the
evidence changed — or the sentences before the claim that the checker read as context changed
(`context_fp`; the section heading is not part of it, so renaming a section re-checks nothing, and a
result stored before `context_fp` existed is judged by the fingerprint alone, so the change re-checked
no old claim). An author who rewrites a sentence to answer the checker thus gets a new verdict
without asking; claims elsewhere are not judged again. The job first publishes a `claims` event
`{claim_id, check: "running"}` per claim it takes, so open views reload them; a due claim's check is
`stale` and the views show it as *re-checking…* (`checkState` → `rechecking`, the old rationale under
"Before the change:") until the verdict's own event arrives (guards
`test_an_edit_of_a_claims_passage_or_the_context_before_it_makes_only_that_claim_due.py`,
`test_the_checker_judges_only_what_a_citation_supports.py`,
`anEditedClaimShowsRecheckingUntilItsNewVerdictLands.test.ts`). Then it classifies pending agent
sentences. It works in phases so its
model requests come grouped by model: first the judge for every due claim, then, for the claims
whose link does not hold, one embedding request for all their sentences and the searches in the
cited papers, then the verdicts on what was found ([model calls and switches](./llm-calls)). Before
every model call it calls `llm_priority.yield_to_turns()`, so a streaming chat turn goes first. On demand: `POST
…/claims/{id}/check` (members, synchronous; judges again even when nothing changed and answers with the
claim and its new `check`, or 409 `orphaned` when the sentence is gone) and `request_claim_check` (agents,
queued). In the browser it is *Check again now* on every claim card and row (`claimActions.check`: the
card shows *Checking…*, then the reloaded verdict, or the error inline, from the request or the stored
`check.error`) and *Check now* in the Verify view. Guards:
`test_checking_a_claim_by_hand_returns_the_checkers_new_verdict.py`,
`checkAgainNowShowsCheckingThenTheVerdictOrWhyItFailed.test.ts`. The
synchronous model calls (`…/check`, `…/verify`, `…/suggest-evidence`) share a per-user allowance, and
`POST …/verify/check` by a share link counts against the link's hourly checks
([Accounts → Guest quotas](./auth#guest-quotas-and-model-call-limits)).

## Needs-evidence marks

A passage is listed as needing evidence only because someone marked it (decision 2026-12-20,
`writing/statements.py`): a member from the editor's selection menu (*Needs evidence*, with an optional
note; `POST …/statements` with a range and `note`, commenter role) or an agent token
(`mark_needs_evidence(path, quote, note)`). Share-link guests do neither. Marking the same range again
returns the existing mark. In the Verify queue a mark is an item of type `statement` (the API keeps the
names `statement` and filter/count `unsupported`, meaning "marked as needing evidence, not yet covered"),
shown with its note and who set it.

A mark is **covered**, and leaves the queue, once claims with evidence (paper items or source spans)
cover it together (`statements.covered`, computed on read): the union of their spans in the same file
covers at least half of the mark, and every `\cite` in it lies inside one of them. So a sentence with
two cited clauses is settled by one claim per clause, as `LINK_RULE` asks agents to link, while a claim
on one clause leaves the other cite unbacked and the mark listed. A mark whose text was deleted
(orphaned anchor) is not listed.

Members (Verify: *Remove mark*, key D; `DELETE …/statements/{id}`) and agents (`remove_needs_evidence`,
its `reason` stays in the audit log) remove marks alike: the mark and its anchor are deleted, never the
text. Marks are no verification, so this is no exception to "only people verify"; parity row
`claims.needs_evidence`. Guards: `test_a_needs_evidence_mark_exists_only_when_someone_sets_it.py`,
`test_people_and_agents_can_remove_a_needs_evidence_mark.py`,
`test_a_needs_evidence_mark_is_covered_by_the_claims_together.py`.

Marks are set by hand only: a classifier over every written sentence would flag sentences merely for
citing and the authors' own contributions. An archive that still carries automatically recorded
statements brings none along (import hook in `projects/archive/hooks.py`).

## The project chat links its own evidence

`propose_edit` takes `evidence: [{sentence, address}]` — sentences must occur in the replacement
(`agent_evidence.validate`). On accept each sentence becomes a claim (or joins the claim covering it)
with the evidence, `created_via = added_via = 'agent'`, `created_by` = the chat owner. One bad
address is logged and skipped (savepoint), it never undoes the accept.

Source evidence goes to the judge as its own candidates (`[E2] (code, code/eval.py L10-L42)` followed by
the numbered lines, at most `MAX_ITEM_CHARS`); the system prompt says code is judged by what the
lines do, not by comments or names. Notes are never judged (`NOTES_BY_PEOPLE`): a claim whose only
evidence is notes (or lost spans or lost paper evidence) gets `cannot_judge` with a reason, and the checker's paper-fix step
does not run for it. A run of `check_project` first snapshots the project files that are sources, so
edits in the tree become versions and evidence follows.

## Visibility

Every claim view — `GET /claims`, `GET /verify`, `list_project_claims`, `list_claim_reviews`, the
tools' answers — comes from `claims.list_claims` with the caller's view `claims.views(who)`
(decision 2026-12-11; ADR 10, 2026-12-20: "confidential" protects a paper's PDF and full text, not that
it is cited; `Who.is_guest` / `access.visibility`):

| Caller | Confidential evidence | Item text and evidence notes | Checker rationale and decisive quote |
|---|---|---|---|
| member | yes | yes | yes |
| agent token | yes: link, cite, see, remove | text of open papers; of confidential ones in `list_project_claims` charged against the excerpt budget (`access.budget.EvidenceCharger`; once spent: address + locator, `text_withheld`; REST claim views: address + locator); no notes (free text that may quote any paper) | rationale: for claims whose evidence is all open, and for claims with confidential evidence when it quotes none of it; only while the result is current. Decisive quote: only when all evidence is open |
| share-link guest | yes: listed like open evidence; editor links attach and remove it | no (guests read no paper text, open papers included; ADR 10 answer 2) | never (model text over paper text) |

Why tokens get the rationale: the external agent works with the checker — it must learn why a link
fails to fix it — and for open papers it may read the whole paper anyway. The rationale is model text
written over all of a claim's evidence. For a claim with confidential evidence a token gets it only
when it quotes none of that evidence (`review.quotes_none_of`: no run of six words in a row, case,
punctuation and citations ignored, or a shorter item quoted whole, appears in a confidential item's
text; 2026-12-20; only when the confidential evidence is all paper text — a confidential source, an
image above all, has nothing to compare a vision model's words with, so it keeps the rationale back):
without it a `partly` on several items is not actionable for the agent, while the
judge is told to name items by key and paraphrase, so the rationale says which part which item states
and which part none does. The decisive quote, the items' own rationales and vision descriptions stay
back, and a stale result (that may describe evidence that has gone since) keeps everything back.
The validation report, which leaves the house, uses the same filter. Confidential item text reaches
tokens through the budget: `list_project_claims` charges each confidential item's text to the user's
per-paper (or per-source) 24 h and lifetime budget and audits it per paper, like an excerpt; an item
that no longer fits keeps address and locator. Confidential image sources never give text (their
pixels stay inside). The REST claim views (which tokens can call too) keep confidential items as
address + locator, so there is one charged channel. The checker's decisive item and `added` addresses appear only
when that evidence is in the caller's view. The legacy `verdict` of the manual verify (quotes from any
cited paper) and the internal checker route stay members-only. Source evidence follows the same rows,
with "confidential" meaning a source a member marked confidential (sources start open).

## Verify queue

**One claims list per database state** (`sqa_papers/shared_reads.py`). The page asks for the claims, this
queue and the validation groups at once, and each needs the whole list. The first request builds it, the
others get a copy, for as long as PostgreSQL's snapshot (`pg_current_snapshot()`) stays the same: any
committed write ends that, so there is nothing to invalidate. A transaction that has written never
shares. Cite sites and unresolved keys are read the same way
(`test_requests_at_one_database_state_share_an_expensive_read.py`).

`verify_queue.queue` merges claims and the uncovered needs-evidence marks, sorts them in reading order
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
  `rejected`, `changed`, `orphaned`: the sentence was deleted), the checker's current verdict (`supports`, `partly`, `does_not_support`,
  `cannot_judge`, or `pending` while none is current) and `unsupported` (no evidence, or the checker
  says `does_not_support`). `GET /verify?group=<id|none>` and `list_claim_reviews(group=…)` limit the
  queue (items and counts) to one group.
- **Sign-off**: `PUT …/validation-groups/{id}/signoff {note, fingerprint}` needs a person
  (`review.require_person`: no token, share-link visitor — signed in or not — or chat agent) with the
  editor role, a group with at least one claim and every member `verified`; otherwise 409 with
  `blocking: [{claim, fingerprint, status, path, sentence}]`. `fingerprint` is the group fingerprint the
  person saw (every group in `GET …/validation-groups` carries it): 422 without it, 409 `moved` when the
  group changed since. It stores `groups.fingerprint(row, members)` — sha256 (first 32 hex, like the
  claim fingerprint) over the group's name and description (ADR 3 §6) and the sorted lines `<claim id>
  <claim fingerprint> <claim status>` — and logs it. `DELETE …/signoff` revokes (logged too). The
  status `none` / `signed` / `changed` is derived on every read: a rename or new description, a member
  joining or leaving, a rewritten sentence, new or removed evidence, or a new review changes the
  fingerprint. Nothing is reset by triggers, so it cannot go stale.
- **Managing** (create, rename, describe, move with `position`, delete, `POST …/assign {claims,
  group_id}`): editor role, people and agent tokens; share-link guests read only. Deleting is soft:
  the group's row and `validation_group_log` stay, its claims become ungrouped, its name is free again. Events: `groups`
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
in order plus an *Ungrouped* part when there are ungrouped claims (it has no sign-off line, its
`signoff` is null: nobody signs off ungrouped claims). The report leaves the house, so it
follows the external rules whoever exports (ADR 10): evidence the project holds confidentially is listed
with address, title, BibTeX key, locator and version, and its excerpt reads `excerpt withheld
(confidential)` (no crop, nothing in the zip's `evidence/`); the checker's rationale appears while the
check is current, on claims with confidential evidence only when it quotes none of it
(`review.quotes_none_of`). Share-link guests get no export: it quotes paper text, which they never read. Reviewers and signers appear by display
name (ADR 2 open question 4). Every format puts a group's sign-off line before its description (no
description can pose as one) and says that a review does not cover macros defined elsewhere or included
files. Markdown escapes every interpolated value (`report_formats.md_text`; addresses as code spans,
`md_code`): no name, description, note or sentence opens a heading, list, link, HTML comment or table
(guard `test_the_markdown_report_escapes_user_text_and_signs_off_before_the_description.py`).
LaTeX is a fragment for `\input` (escaped; `longtable` and `url` only),
HTML one page with inline CSS and no scripts; the zip adds `evidence/<n>-<address>.txt` with each
cited excerpt. Source evidence (`src:` addresses) goes through `validation_report.source_entry`: the
project path or name, `v<seq>`, the selector (`L10-L42`) and the cited span; code keeps its line
breaks in every format. Image evidence reads as its rect and a note (size and position; an image has
no text); the HTML page embeds the crop of an open image as a `data:` PNG (at most 1200 px a side) and
the zip adds it as `evidence/<n>-<address>.png`. A review's `claim_review_log.evidence` lists the
source keys it saw.
Every format states the project's review rule and marks self-verified reviews and self-sign-offs
([Four-eyes](#four-eyes)).

## Sources

Evidence beyond papers (ADR 2; built: code, data, notes, web links, HTML artefacts and images). Code in
`backend/src/sqa_papers/sources/`, migration `018_sources.sql`.

- **Model.** `sources` (per project: `key` unique and never reused, `kind`, `format`, `origin` `upload` |
  `project_file` | `note`, `name`, `project_file_id`, `confidential` default false, `head_version_id`,
  `removed_at`) and `source_versions` (immutable: `seq`, `sha256` of the bytes, unique per source,
  `mime`, `meta`, `text_layer`; bytes in the blob store, `blobs.py`, by hash). Identical
  bytes make no version; bytes equal to an older version make that one the head again.
  `claim_source_evidence` (claim, source, `selector`, `version_id`, `span_sha256`, `state`
  `current` | `lost`, `prev_version_id` / `prev_selector` for the diff, note, `added_via`) sits beside
  `claim_evidence`, which is untouched. `audit_log.source_id` counts token reads of sources.
- **Addresses** (`sources/address.py`): `src:<key>@<sha12>#<selector>` is canonical. Input may leave
  out the version (head), say `@v3` or a hex prefix (6 or more), or name a project file,
  `file:<path>[@version]#<selector>` (it becomes a source on first use). Selectors are canonical too
  (`L10-L10` → `L10`, `L10-42` → `L10-L42`); the parser knows the selectors of every planned kind
  (`rows=`, `col=`, `cell=`, `key=`, `p:`, `s:`, `sec:`, `rect=`, `el=`), the resolvers accept their own.
- **Names** (`sources/names.py`). `name` is the file's own name, `detail` where it is from. The extension that
  ends the name decides kind, format and the browser's highlighting, so an upload named
  `AppConfig.kt (repo/backend)` is split into the two (`names.split`; U+2215, which agents wrote for `/`,
  becomes a slash), and so were the names stored before (data step of migration 042) and are those of an older
  project archive (`projects/archive/hooks.py`). Keys, kinds and versions stayed, so written addresses hold.
  Guard: `test_an_uploaded_source_has_a_short_name_and_its_origin_as_detail.py`.
- **Resolvers** (`sources/resolve/`): one per kind, registered by `kind`: `prepare(bytes, name)` checks
  and describes a version, `resolve(version, selector)` returns the span (text, locator,
  `span_sha256`, label), `follow(old, new, selector)` maps a selector onto a newer version (or
  `None`), `judge_text` / `pieces` render it for the judge and for reading, `judged` says whether
  the checker may judge it. `code` (UTF-8 text ≤ 2 MB, line selectors) and `note` (Markdown ≤ 200 kB,
  lines and paragraphs `p:2`, `judged = False`), `web`, `data` (below), `html` (see
  [HTML artefacts](#html-artefacts)) and `image` (below) are built. Optional hooks:
  `extensions` (a file name picks the kind of an upload or project file, `resolve.kind_for_name`,
  `code` otherwise), `empty_reason` (the checker's reason for a span without text), `report(bytes)`
  (extra fields for whoever added a version), `extras(version, whole)` (extra fields for
  `read_source`), `follow_in(source, …)` (follow with the source's `settings`) and `view(version, span,
  offset, limit)` (a window for reading; `None` = the span whole) and `search_units(version)` (what
  the search reads, below); images add `vision = True` (the vision judge reads them).
- **Images** (`sources/resolve/image.py`, `sources/pixels.py`). PNG, JPEG or WebP ≤ 20 MB and ≤ 50 Mpx,
  an upload (`.png`, `.jpg`, `.jpeg`, `.webp`) or a project file (`add_source`,
  `file:figures/plot.png#rect:…`; a binary project file no kind names is refused, never code); decoded
  with Pillow (only those three decoders; its decompression-bomb guard stays on, and the size and pixel
  limits are checked on the header before any pixel is decoded). SVG is refused (by name or content),
  so are truncated files. `meta`: `width`, `height`, `frames` (an animation is cited by its first
  frame); no text layer. Selector `rect:x0,y0,x1,y1` in pixels of the picture as people see it (EXIF
  orientation applied, as browsers do), top-left origin; fractions widen to whole pixels, a rect
  outside the image is 422. Locator `{kind: "rect", rects: [[x0, y0, x1, y1]], unit: "px", image:
  {width, height}}`; no selector = the whole image (`rects` = the full frame). The span hash covers the
  decoded RGBA pixels of the region and its size, so a re-encoding (PNG → lossless WebP) changes
  nothing and only a change inside the rectangle makes the claim `changed`. Following keeps the rect
  when the dimensions are equal, else the evidence is lost. `judged = False`, `vision = True`: see
  [the checker](#the-checker).
- **Data** (`sources/resolve/data.py`, `table.py`, `jsondoc.py`, `logfile.py`): `.csv` and `.tsv`/`.tab`
  (≤ 50 MB; uploads through REST, ≤ 25 MB through the tool), `.json` (≤ 20 MB), logs `.log` `.txt`
  `.out` (≤ 20 MB), from uploads and project files (large ones are binary project files). Parsed, never
  executed, and streamed from the blob (no 50 MB string): a CSV field ≤ 1 MB (`csv.field_size_limit`,
  process-wide), ≤ 2 M data rows, JSON ≤ 64 levels deep; NUL bytes and non-UTF-8 text are refused. A
  version's `meta` holds `format` and the shape (CSV: `delimiter` sniffed among `, ; | tab`, `header`,
  `columns`, `rows`; JSON: `type`, `size`; logs: `lines`). Selectors: tables `row:3-7` (data rows, the
  header excluded, blank lines skipped), `col:<name|n>` and `cell:<row>:<name|n>` (a number beyond the
  columns reads as a name), locator `{kind: "rows", start, end, cols?, names?}` (`cols` 1-based); JSON
  `key:<pointer>` (RFC 6901), locator `{kind: "pointer", path}`; logs `L10-L42`. Span hashes cover the
  cells (header names of the selected columns, then each row as canonical JSON; trimmed, no row
  numbers), canonical JSON (sorted keys) of a pointer's subtree, the lines of a log. Span `text`: a small
  table (header line, rows `a | b`), pretty JSON, lines, each cut after 16 000 characters. Following:
  rows by the source's `settings.row_key` columns when set and present in both headers (a key missing
  or repeated in the new version is lost), else by a row diff over the rows' content; columns by header
  name; JSON by the same pointer; logs by a line diff. Long inputs stay cheap: `seqmap` matches prefix
  and suffix first and diffs a middle of at most 100 000 items with `difflib`; a larger middle is
  aligned greedily (equal runs, resynchronising over inserted or deleted blocks within 10 000 items,
  an item found nowhere maps one to one). Spans are cached per version and selector.
- **Number check** (`sources/number_check.py`, pure): every number of a claim's sentence must match a
  value of its evidence: cited data spans, and the text of the paper or source items the judge chose
  (`verify.number_report`, the same matcher). It allows for the sentence's rounding (`|v − s| ≤ ½·step`,
  `step = 10⁻ᵈ`), fraction → percent (`0.702` ↔ *70.2 %*, also *F1 of 87.3* ↔ `0.873`) and percent →
  fraction (`87.3%` ↔ *0.87*); the sign is ignored. The step is the precision the sentence writes:
  a scale word or suffix scales it (*1.1 million*, *1.1M* = 1,100,000 ± 50,000 ↔ `1,085,074`), and a
  hedged integer (*about*, *roughly*, *approximately*, `\approx` …) is precise to its last non-zero
  digit (*about 354,000* ↔ `353,727`; an unhedged *354,000* is not). Evidence is read with thousands
  separators (`,`, thin or no-break space, `\,`, `{,}`), a decimal comma as a second reading (`93,4`),
  and the number words *zero* … *twenty*; trailing zeros of a value do not matter (*4.1* ↔ `4.10`).
  Fractions in words (*a fifth*) and unit conversions (GB ↔ GiB) are not matched: such a claim is
  `partly` until a person verifies it. Years, numbers glued to letters (*RQ1*, *F1*) and part
  references (*Table 3*, *Section 4.1*, `\ref{…}`) are not checked. The checker runs it over the cited
  data spans first, then over the chosen items' text (counting the numbers the data matched as found;
  skipped when all chosen items are data): a miss caps `supports` at `partly`, the rationale names the
  number (and, for data, the closest cited value), `check_result.numbers = {matched, missing}` lists both
  apart from the rationale, and `check_result.capped_by = "numbers"` says the judge found the rest
  supported (Verify says so under the rationale).
- **Follow the latest version.** A new version of a source moves every current evidence row onto it in
  the same transaction (`sources/follow.py`): lines are mapped with `difflib` (equal blocks, and
  replaced blocks of equal length line by line, so editing the cited lines in place still maps); a
  span whose both ends map moves. Same span hash: it advances silently (fingerprint and review stay).
  Other text: it advances, keeps `prev_version` / `prev_selector`, and the claim's fingerprint changes
  (`changed`). Unmappable, or the source removed: `state = 'lost'` (claim `changed`, checker
  `cannot_judge` for it) until someone re-attaches it. Project-file sources are snapshotted when cited
  or added and before each checker run of the project.
- **Web links** (`sources/fetch.py`, `sources/extract.py`, `sources/resolve/web.py`, `sources/web.py`;
  ADR 2 §9). *Add link* (`POST /links` `{url}`, tool `add_source` with `url`) checks the URL's static
  rules at once (422), creates the source (kind `web`, origin `url`, open, no version yet) and queues
  the worker job `source_fetch`; *Refetch* (`POST /{source}/refetch`, tool `refetch_source`) queues
  another (one at a time). Both count against the upload allowance (`limits.check_fetches`: token
  uploads from `audit_log` plus the user's `source_fetch` jobs of the last hour, 120). The job state is
  `sources.settings.fetch` (`brief().fetch`: `state` queued | fetching | done | failed, `job_id`,
  `error`, `code`, `new_version`, `version`, `seq`). The fetch sends only the URL (`GET`, generic
  `User-Agent`, `Accept`, `Accept-Encoding: gzip, deflate`, `Host`; no cookie jar between hops, no
  `Referer`, no `Authorization`, no body); http/https, ports 80/443 plus `SOURCES_FETCH_PORTS`, no
  userinfo, ≤ 2048 chars, `SOURCES_FETCH_ALLOW` / `_DENY` host patterns, `SOURCES_WEB_FETCH` switch.
  Names: single-label, `*.svc`, `*.cluster.local`, `localhost`, `*.local`, `*.internal` refused
  before any lookup. Every hop's name is resolved once and refused if any address is not global
  (loopback, private, link-local incl. 169.254.169.254, CGNAT, multicast, unspecified, reserved,
  site-local), IPv4-mapped/-compatible, NAT64, 6to4 and Teredo forms judged by the IPv4 inside.
  The socket goes to the vetted IP (an httpcore network backend that refuses every other host) while
  the URL keeps the name, so `Host`, SNI and the certificate check use the name and a rebinding DNS
  answer is never asked for. Redirects by hand (≤ 5, each vetted); 20 s in total (every socket read and
  write gets the time left); ≤ 10 MB after decompression (gzip/deflate decoded with a bounded output);
  HTML, plain text, Markdown, CSV, JSON (a `text/plain` `.md`/`.csv`/`.json` path keeps its format) and
  code (`fetch.CODE_TYPES`, any `text/x-*` but Markdown, or `text/plain` at a path naming a code file,
  `fetch.is_code_path`: format `code`, `language` in `meta`);
  a PDF answers "add it as a paper". With `SOURCES_FETCH_PROXY` the names and addresses are vetted the
  same way and the proxy connects by name (it is the egress point). The body is the version (raw route:
  `text/plain` attachment only); its fetch facts are the version's `meta` (`url`, `final_url`, `status`,
  `content_type`, `charset`, `etag`, `last_modified`, `redirects`, `fetched_at`, plus `format`, `title`,
  `blocks`, `sentences`, `sections`); identical bytes make no version and only refresh them. The text
  layer (`text_layer`, never rendered as HTML) is extracted with `lxml.html`: the main content
  (`<main>`, else the largest `<article>`, else `<body>`) without scripts, styles, navigation, forms,
  media and hidden elements, cut into blocks `{key: p:<n>, start, end, text, level?, sentences}`
  joined by blank lines; Markdown headings and fences, text paragraphs, CSV records and pretty-printed
  JSON lines likewise. Selectors `p:<n>`, `s:<n>` (cut as in papers) and `sec:<n>` (a heading to the
  next one of its level or higher); locator `{kind: "passage", unit, first, last, start, end,
  sentences}` (offsets in the layer's text); span hash over the text with whitespace collapsed. A
  refetch relocates each cited passage with the anchors' TextQuote scoring (`ydocs.textquote`) and
  maps it onto the units it covers by at least half (a section by its heading): found unchanged → the
  fingerprint stays, other text → `changed`, not found → `lost`. Evidence items carry `url` and
  `fetched_at`; the checker labels web items `(web, <host>, fetched <date>, <selector>)`; the project
  chat searches their sentences but never fetches.
  **Lines of plain text and code** (guard `test_a_code_file_fetched_by_url_is_cited_by_lines.py`): a
  deployed agent added a Python file by URL and could only cite sentences that mixed code and comments.
  Versions of format `text` and `code` also take `L<a>-L<b>` over the body (decoded with the fetch's
  charset; the code kind's normalisation, line diff and locator `{kind: "lines"}`), and `layer_view`
  adds their `line_text`. A `code` version is read by lines: its whole span, its search units and the
  viewer (read-only Monaco, as for code sources). HTML, Markdown, CSV and JSON stay passages only (their
  raw lines are markup). Passages still resolve on `code` versions, so evidence of a link fetched as
  prose before keeps following its quote when a refetch brings a code version; nothing is migrated.
- **Visibility** (`access.visibility.source_visible`, `whole_source_allowed`): members see everything;
  agent tokens get open sources whole and confidential ones only as capped excerpts
  (`EXTERNAL_MAX_*`, per-user per-source 24 h budget from `audit_log`, `access.budget.source_caps_for`,
  429 when spent) and never raw bytes; share-link guests read open sources and see a confidential one
  listed with its detail, and by address in claim views, git and reports, but its content, document,
  image and raw routes answer 403 `confidential` (ADR 10; `sources.service.content_refused`). Only members with the editor role
  mark a source confidential (`PATCH`, closed to tokens); a project file stays open (409), it is in the
  tree anyway.
- **REST** (`/api/projects/{id}/sources`, people only, tokens use the tools): `GET ""` list,
  `POST ""` `{project_file}`, `POST /upload` (multipart `file`, optional `key` = new version),
  `POST /notes` `{text, name}`, `PUT /{source}/note` `{text}`, `POST /links` `{url}`,
  `POST /{source}/refetch`, `GET /{source}` (versions, citations),
  `GET /{source}/content?version=&selector=&offset=&limit=` (without a selector a web source adds its
  whole `layer`; data answers a window with its structure in `data`, see below),
  `GET /{source}/versions/{version}/raw` (always `text/plain`, attachment, `nosniff`, CSP sandbox;
  images named `<key>-<version>.<png|jpeg|webp>`), `GET /{source}/document?version=` (HTML artefacts:
  the sandboxed viewer's JSON), `GET /{source}/image?version=&selector=&max_side=` (image sources: the
  version's bytes as uploaded, or a PNG of the region and/or scaled to `max_side` 16–8192 px; `image/*`,
  inline, `nosniff`, CSP sandbox; immutable cache when `version` is given, `no-cache` for the head),
  `PATCH /{source}` `{confidential}`, `PUT /{source}/settings` `{row_key}`
  (CSV/TSV; the columns must identify every row of the head, else 422; other sources 409),
  `DELETE /{source}`; reads from the viewer role, writes from the editor role, guests read only. A
  claim's evidence item is removed by address with `DELETE /claims/{id}/evidence?address=`. A list
  row's `citations` counts `current`, `lost`, `claims` and `changed` (current evidence a newer version
  changed, `prev_version_id` set: the panel's *changed* pill). `GET /api/source-kinds` (signed-in
  people) lists the kinds whose resolver is registered; the add menu offers *Add link* once it holds
  `web`. A source's `settings` (list and detail) carries a table's `row_key`.
- **Data reads** (`content` route, `read_source` tool): `text` and `pieces` are the window, `data` its
  structure. Tables: `{type: "table", format, delimiter, header, columns, rows_total, selection: {start,
  end, cols}, offset, limit, rows: [{no, cells}], more}` (rows of the selection, every cell; default 100,
  at most 5000); pieces are the selected cells, line 0 the header. JSON: `{type: "json", path,
  value_type, text_truncated, children: [{key, pointer, type, size, preview}], children_total, offset,
  limit, more}` with the node pretty-printed as `text`. Logs: `{type: "lines", start, end, lines_total,
  offset, limit, more}` (default 500 lines). Tokens reading a confidential source get the capped pieces
  and no `data`.
- **Search** (`sources/search.py`, one function for the agent tool and the project chat): the words of a
  query (up to 8, case-insensitive substrings, all of them) against the units of every source's head
  version, in name order, up to 20 hits (the tool: `limit` ≤ 50, `kind`, `source`). Units and the
  selector a hit cites: code and note lines `L<n>`; data rows of CSV/TSV `row:<n>` (cells joined by
  ` | `), JSON scalar values `key:<pointer>` (text `<pointer>: <value>`, so key names are found too),
  log lines `L<n>`; web sentences `s:<n>` (lines `L<n>` of a code link); HTML artefacts the static text of the **innermost** matching
  element `el:<id>` (elements nest; a container is dropped when an element inside it matched); images
  only through their stored vision descriptions (whole image or `rect:…`; none stored = no hit). A hit
  is `{source, kind, name, path, format, confidential, version, seq, unit, selector, address, snippet}`
  (`snippet`: the unit on one line, ≤ 240 characters around the first word). Nothing is fetched.
  **Confidential sources and tokens** (decided with this build): ADR 2 §8 and §10 say "capped for
  confidential ones", and `search_papers` already treats confidential papers that way, so the tool
  does the same rather than leaving them out: hits in a confidential source come only as snippets,
  at most `EXTERNAL_MAX_SENTENCES` of them and `EXTERNAL_MAX_CHARS` characters per call over all
  confidential sources (the last one cut, `truncated`), each charged to the source's per-user 24 h
  budget (`audit_log.source_id`, the one `read_source` uses). A source whose budget is spent is not
  searched at all, so a hit (even its address) always costs budget and searching cannot probe a
  confidential source for free; a confidential image is never searched (its only text is what a vision
  model said about its pixels, which tokens never get). Open sources' hits are audited with their
  characters, uncapped. Guards `test_search_sources_finds_every_kind_with_text_by_its_citable_address.py`,
  `test_confidential_sources_reach_token_search_only_as_capped_budgeted_snippets.py`.
- **Agent tools** (`access/project_tools/sources.py`): `list_sources`, `get_source`, `read_source`,
  `search_sources`, `upload_source`, `add_source` (`project_file` or `url`), `refetch_source`, `write_source_note`,
  `publish_artefact`, `set_source_row_key`, `remove_source`; the evidence tools
  (`link_evidence`, `add_claim_evidence`, `replace_claim_evidence`, `remove_claim_evidence`, `cite_item`
  aside) accept `src:` and `file:` addresses. Parity rows `sources.*` in [Agent parity](./agent-parity).
  Images through `read_source`: open ones come as the cited region in PNG (`image_base64`,
  `image_mime`, `image_size`; at most 2048 px a side) plus `vision` (stored descriptions of that
  region); a confidential image (ADR 2 open question 9, decided here: none) only as its `locator`,
  `meta` and address, with no pixels, no raw bytes and no vision descriptions, which are made from the
  pixels. `lines` is empty for images.
- **Project chat** (`chat/source_tools.py`): `list_sources`, `read_source`, `search_sources` (the shared
  search above, every hit read and registered as its span) over all sources, confidential ones included
  and uncapped (internal; an image reads as the stored vision descriptions of the region, it has no
  text); a read span registers in the citation registry so `attach_evidence` and `propose_edit` can
  cite `src:` addresses.
- **Project copies** (`sources/copying.py`, called by `projects/copying.py`): a copy gets every source
  (removed ones too, key reserved) with all versions (same `seq`, hash, text layer and `meta`; the
  bytes are shared, the blob store being content-addressed and never deleting), `settings` (a table's
  `row_key`), confidential flag, notes and `source_vision` rows. A project-file source points at the
  copy's file of the same path; a web source keeps its versions and fetch facts, and a fetch queued
  or running for the original is recorded as `failed` in the copy (no job is queued). The copied claims
  get their `claim_source_evidence` on the new source and version ids (selector, span hash, `state`,
  `prev_version` kept). The checker's result is copied too; because a fingerprint names source ids, a
  check whose fingerprint matched the original's current one is moved to the copy's current one, one
  that no longer matched keeps its stale value. A review is **not** current in a copy (ADR 3 §7): the
  copy's claim starts `unverified` and keeps the original's review (state, note, who, when) as
  `review.original`, shown as "verified in the original by X on D" until someone reviews it in the
  copy. Guard `test_a_project_copy_keeps_its_sources_and_the_source_evidence_of_its_claims.py`.
  Paper evidence points at the copy's own paper rows and keeps its item key, quote, locator and state:
  the copied paper has the same analysis, so evidence a re-analysis lost (`lost:<old key>`) is lost in
  the copy too, pinned to the quote and locator it cited. Guard
  `test_a_copy_keeps_lost_evidence_lost_with_the_quote_it_cited.py`.
  Validation groups come along (`writing/group_copying.py`): name, description and order, each copied
  claim in the copy of its group; a sign-off is kept as `signoff.original` and the copy's group starts
  unsigned; the review and sign-off logs stay behind. Only owners copy a project, and what was
  confidential in the original stays confidential there, locked ([Data model → The confidential
  flag](./data-model#the-confidential-flag)). Guard
  `test_a_project_copy_keeps_its_validation_groups_and_shows_sign_offs_as_from_the_original.py`.
- **Git**: `.sqa/claims.json` carries source evidence addresses, confidential sources included (ADR 10);
  a pushed `src:` / `file:` address attaches like a paper item (`added_via = 'git'`).

### HTML artefacts

Self-contained pages an agent publishes (`publish_artefact`) or a person uploads (a `.html` / `.htm`
file name). Kind `html`, origin `artefact` or `upload`; resolver `sources/resolve/html.py`, service
`sources/artefacts.py`.

- **Accepted**: one UTF-8 document ≤ 5 MB, parsed with `lxml.html` (libxml2's HTML parser: no network,
  comments and processing instructions removed, nothing executed). An empty or undecodable page is 422.
  `publish_artefact(html, title, key)`: with the `key` of an html source a new version of it (its title
  renamed when given), otherwise a new source named by `title` or the page's `<title>`. Publishing
  counts against the upload allowance.
- **External references** (`src`, `href`, `srcset`, `poster`, `data`, `action`, `formaction`,
  `background`, `cite`, `longdesc`, `manifest`, `ping`, `xlink:href` to `http(s)://` or `//`; CSS
  `url(…)` and `@import` in `<style>` and `style=`; a meta refresh) are listed in the answer to whoever
  publishes or uploads (`external_refs` ≤ 50, `external_ref_count`, `blocked` = "blocked at view
  time") and in the viewer's payload. Only the count goes into the version's `meta`, so a confidential
  page's URLs do not reach tokens through `get_source`.
- **Static text** (what the checker judges): `script`, `style`, `template`,
  `noscript`, `head`, `iframe`, `object` and `embed` are dropped; blocks (`p`, `div`, `li`, `tr`,
  headings, …) start a new line, table cells are joined with ` | `, `pre` keeps its line breaks, other
  whitespace collapses. Version `meta`: `title`, `chars`, `elements`, `ids`, `scripts`,
  `external_refs` (count), `elements_truncated`.
- **Citable elements** (`el:<key>`, at most 10 000 per version): every element whose `id` an address can
  carry (`[A-Za-z][\w:.-]*`, the first of duplicates), key = the id; every other `h1`–`h6`, `p`, `li`,
  `blockquote`, `pre`, `figure`, `figcaption`, `table`, `caption`, `tr`, `dt`, `dd`, `summary` with
  text gets a generated key `<tag>.<n>` (n-th of its tag in document order; a clash with a real id
  appends `-g`). An element's text is a slice of the static text; `text_layer` stores
  `{id, tag, start, end, generated?}`. Locator: `{kind: "element", id, tag, generated, start, end}`
  (offsets into the static text); the whole page: `{kind: "document", chars}`, label `whole page`.
  The span hash is over the element's text with whitespace collapsed.
- **Following**: an id follows to the same id (gone: `lost`); a generated key follows through a
  `difflib` match of the generated elements of both versions by tag and text (equal runs map, replaced
  runs of equal length map pairwise when the tags agree), so a paragraph inserted before a cited one
  moves it silently (`p.2` → `p.3`) and an edited one shows `changed`.
- **Checker**: the element's static text, like a passage; an element without static text (a chart or
  number a script fills) is `cannot_judge`, reason "no static text: text the page's scripts render is
  not judged", without asking the model. Open question 10 (agent-supplied text per element) stays open.
- **Reading**: `read_source` answers numbered `lines` of the static text plus `elements`
  (`{key, selector, tag, generated, chars, text ≤ 300, truncated}`; for a confidential source without
  `text`, the excerpt itself stays capped) and `raw_base64` for open sources only. The validation
  report names `element #<key>, static text` (or `whole page, static text`) and keeps the excerpt's
  line breaks (table rows).
- **Inert everywhere**: the raw route answers `text/plain; charset=utf-8`, `Content-Disposition:
  attachment` (`<key>-<sha12>.txt`), `nosniff`, `Content-Security-Policy: sandbox; default-src 'none'`
  for every kind. The page reaches a browser only as a JSON string from `GET …/sources/{source}/document`
  (people; guests for open sources; closed to tokens, which use `read_source`), answered with `nosniff`
  and the same sandbox CSP:

  ```json
  {"source": {…brief…}, "version": "3f2a9c1b04de", "seq": 2, "head": true,
   "address": "src:rq1-explorer@3f2a9c1b04de", "title": "RQ1 explorer",
   "srcdoc": "<!DOCTYPE html><meta http-equiv=\"Content-Security-Policy\" content=\"…\"><html>…",
   "frame_csp": "default-src 'none'; script-src 'unsafe-inline'; …; base-uri 'none'",
   "elements": [{"key": "intro", "selector": "el:intro", "tag": "p", "generated": false, "chars": 18,
                 "text": "Precision is 0.87.", "truncated": false}],
   "elements_truncated": false, "text_chars": 912, "scripts": 1,
   "external_refs": [{"element": "img", "attribute": "src", "url": "https://…"}],
   "external_ref_count": 1, "blocked": "External references are blocked at view time: …"}
  ```

  `srcdoc` is always `<!DOCTYPE html><meta http-equiv="Content-Security-Policy" content="<frame_csp>">`
  followed by the page unchanged (`SRCDOC_PREFIX` in `sources/artefacts.py`): our doctype gives standards
  mode (the parser ignores a later doctype of the page) and the parser puts the policy into `head` before
  anything the page says; a meta policy only adds restrictions. Nothing of the page is parsed to find a
  place for the meta: HTML ends a comment at `<!-->` or `--!>`, so a page opening with
  `<!--><script>…</script>--><!doctype html>` would run its script before a policy placed "after the
  leading comments and doctype" (guard `test_an_artefact_srcdoc_opens_with_the_policy_before_any_author_text.py`).

#### The sandboxed viewer

What the html viewer (`components/sources/viewers/HtmlArtefactViewer.vue`, `useArtefactMarks.ts`,
`artefactMarks.js`, `lib/sources/artefact.ts`) does, from ADR 2 §9; the guard
`htmlArtefactFrameIsSandboxedWithoutSameOriginOrNetwork.test.ts` checks every point (it also compares
the frontend's constant with the ADR's literal and with `FRAME_CSP` in `sources/artefacts.py`):

1. **One way in.** Load `GET …/sources/{source}/document?version=` and render
   `<iframe sandbox="allow-scripts" :srcdoc="page" referrerpolicy="no-referrer" allow="">`, `page` being the
   checked `doc.srcdoc` with our marks script (point 3) right behind the policy (`artefactPage`).
   `sandbox` is a static attribute in the template, exactly `allow-scripts` and nothing else: never
   `allow-same-origin` (scripts plus same origin escape the sandbox), `allow-top-navigation*`,
   `allow-popups*`, `allow-forms`, `allow-modals`, `allow-downloads`, `allow-pointer-lock`,
   `allow-presentation` or `allow-storage-access-by-user-activation`. No `src`; never the raw route,
   `v-html`/`innerHTML`, a `blob:` or `data:` URL of the page (an app-made `blob:` URL carries the app's
   origin) or `document.write` into a frame.
2. **Check before rendering.** The frontend holds the ADR policy as a constant (the literal string of
   §9 "No network"). Render the frame only when `doc.frame_csp` equals that constant and `doc.srcdoc`
   starts with exactly `<!DOCTYPE html><meta http-equiv="Content-Security-Policy" content="<constant>">`
   (`ARTEFACT_SRCDOC_PREFIX`; a plain string prefix comparison, no pattern over the page's text);
   otherwise show an error and no frame.
3. **One channel back, which only names an element.** `artefactMarks.js` (plain text to the app, `?raw`)
   is the first script of the page: it creates a `MessageChannel` and posts one port to the app before any
   script of the page runs, and keeps the other port in its closure. The app (`useArtefactMarks.ts`, the only
   place that listens) takes the first port that comes from this frame's window and ignores every later
   `message`. Over the port the app sends the elements, the chosen and the cited keys and whether picking is
   on; the frame answers `{pick: key}` for a real (`isTrusted`) click and `{chosen, shown}`. `artefactReply`
   drops everything that does not name an element of `doc.elements`. So the worst a hostile page can do is
   make a click hit another of its own elements: the selection (`el:<key>`, address
   `src:<source key>@<version>#el:<key>`) is shown before a person links it, and the evidence is always the
   server's static text of that element, never anything the frame sent.
4. **Marks on the page** instead of a list beside it: the chosen element has a frame and a tint and is
   scrolled into view (until the reader scrolls), the elements claims cite have a light tint, the element
   under the pointer a dashed outline. They are drawn in one overlay element with a closed shadow root;
   nothing else of the page is touched. Clicks on links, buttons, fields and whatever shows a pointer cursor
   stay the page's; a drag selects the element around the marked text. Elements are found by id, those with
   a generated key by tag and text (equal ones in document order), because a script that adds a paragraph
   would shift every count. Text that only scripts wrote is therefore not citable, except inside an element
   with an id. A line above the page says when the chosen element has no static text (`chars == 0`: the
   checker cannot judge it) or cannot be seen on the page (its text is
   shown there; only once it is missing for a second, since pages load and redraw in steps).
5. **Blocked references**: when `external_ref_count > 0`, a notice "n external references blocked"
   listing `external_refs`.
6. **No navigation away** (found while building S4): a sandboxed frame with `allow-scripts` may still
   navigate *itself* (a link click, `location = …`), and a meta CSP does not govern navigation. The
   app therefore sends `Content-Security-Policy: frame-src 'self'` with the SPA document (nginx
   `location /` in `infra/nginx/default.conf.template`, and the Vite dev and preview servers, the latter
   being the e2e suite's web server, through `appFramePolicy`; the value lives in
   `frontend/src/lib/security/framePolicy.ts`, `/drawio/` keeps its own policy): `srcdoc`
   frames and the same-origin draw.io frame keep working, a frame navigating to another host is
   refused. Guard: `theAppDocumentLetsFramesShowOnlyItsOwnOrigin.test.ts` (reads the nginx template
   and the Vite config). Checked in Chromium: a link click and `location = …` inside an artefact are
   refused ("Framing … violates … frame-src 'self'"), the frame is left on the browser's error page and
   the viewer's *Reload* button (it re-keys the frame) brings the page back; inline scripts run (a chart
   drawn by the page), `fetch` and remote images are refused by the meta policy, and `document.cookie`,
   `localStorage` and `parent.document` throw `SecurityError` (opaque origin).

In `focus` mode (Verify) the cited element is marked and clicking selects nothing. The diff between two versions stays the default text diff
over the static text (what the checker judges).


## Frontend

- `views/project/VerifyView.vue`, the **Claims area** (rail section `verify`, route `/claims`, the old
  `/verify` redirecting with its query; `components/verify/*`): queue, sentence in context, evidence
  with `PdfViewer` (focus via the pdf store's `openAt` with the evidence locator), keyboard
  (`keyAction`; `related?tab=claims` redirects here): the checker-status and file filters (`lib/annotations/claimFilters.ts`, applied in
  `useVerifyQueue.refine`; counts then counted over the loaded items). Every filter
  stands in one column above the queue (`QueueFilters`: the review state as `ReviewStateSelect`, the
  checker, the file, chips for the group, checker and file with *Reset*; from `WIDE_QUEUE` = 480 px of
  column width, measured with `useElementSize`, the one review-state select moves into the group bar's
  slot beside the switch, never shown twice): the review tabs in the top
  bar beside selects in the column read as two filters fighting each other. *Checker disagrees* is a
  checker choice there (`CheckerFilter`; the server's `disagrees` queue filter stays for agents and the
  phone, which has no checker select; `?filter=disagrees` opens *All* + that choice), so
  `REVIEW_FILTERS` lists the rest. *Citations without claim* is a filter (`QueueFilter` = the server's
  filters + `citations`; a toggle in the top bar, as it lists no claims; client-side: `useUnlinkedCitations` reads `GET /claims/scan`, reloads a second after
  `claims`/`files` events, creates nothing until *Create claim*, which makes the citation claim, selects
  it under *All* and suggests evidence; `CitationSites`), and on the current claim (`useClaimEdits`):
  check again now per claim (*Checking…*, the stored `check.error`, `CheckStatusLine` shared with the
  margin cards), suggest evidence (`CandidateList`, shared), remove an evidence item (`EvidencePane`),
  confirm an approximate position, the original wording (`AnchorOriginNote`), *Mark unverified*, and
  delete (a menu in the pane's header). Share-link guests get the area read-only: the queue exactly as
  `GET /verify` returns it for their claim view (the page filters nothing itself), no action bar, no edits or checks, and no drafts from the PDF (`useVerifyPdfDrafts.kinds` is empty for
  them). Guards `theClaimsAreaNarrowsByCheckerAndFileAndEditsTheCurrentClaimInPlace.test.ts`,
  `railMarksTheAreaAPageBelongsTo.test.ts` (routes, redirects, guest rail), e2e
  `claims-area-lists-citations-without-claim-edits-claims-and-guests-read-it.spec.ts`.
- **Comments in the Claims area's manuscript PDF.** The sentence's *PDF* view (`SentencePane`) offers on a text
  selection what the editor's PDF offers (`PdfDraftActions`: comment, and for editors link claim and
  suggest edit; `rightsOf(role)`). `useVerifyPdfDrafts` places the selection in the LaTeX source with
  the editor's code (`useSelectionDrafts.locateDraft` + `draftOn`: SyncTeX or the build's positions,
  then the selected words in the text) but without opening the editor: the file's text is the open
  editor's (with Yjs sticky positions) or the server's current version (`rawUrl`, offsets; the
  server anchors offsets against the same text). The draft is the annotations store's ordinary
  `draft`, started without opening the Review panel (`startDraft(d, false)`), and its form
  (`DraftCard`, the panel's own) opens in the Verify view under the sentence (`[data-verify-draft]`,
  focused). Why there and not in the margin: the margin belongs to the editor, which Verify does not
  show; switching away would lose the claim being verified, while the card keeps the claim, its
  evidence and the PDF in view. Saving creates the thread, claim or suggestion through the same API
  as in the editor (agents have the same: `add_comment`, `link_evidence`, `propose_edit`;
  parity rows unchanged); a new claim joins the queue by its `claims` event (guards
  `aCommentOnTheVerifyPdfIsDraftedBesideTheClaimNotInTheEditor.test.ts`, e2e
  `verify-a-comment-on-the-manuscript-pdf-is-written-beside-the-claim.spec.ts`).
- Editor: `annotations/editor/decorations.ts` adds per claim line a glyph-margin mark
  `annot-vmark is-<state>` (lucide icon as CSS mask, colour from `markerLook`; several claims on a
  line show the most urgent) and the hover (trusted markdown with `command:` links to
  `sqa.claim.verify|reject|open`, registered once per page with `monaco.editor.registerCommand`).
  The LaTeX and `.bib` hovers (`components/editor/latex/hover.ts`, `bib.ts`) trust only their own
  open-paper command (`CITE_HOVER_TRUST`) and escape everything taken from files: keys (`codeSpan`),
  titles, and the path of a `.bib` file that shadows a key, which another member chooses (guard
  `theBibHoverEscapesFilePathsAndKeys.test.ts`).
  Claim underlines turn solid when verified and wavy when rejected.
- Review panel and the mobile Review sheet: `parts/ReviewControls.vue` in `ClaimRow`.
- Validation groups: `lib/annotations/groups.ts` (pure: header rows, scope, sign-off rules),
  `lib/annotations/groupsStore.ts` (shared store, reloads on `groups` and `claims` events),
  `components/verify/groups/*` (group bar, header row, *Groups…*, sign-off dialog, assign popover,
  pills), `components/verify/useVerifyGroups.ts` (group by group, selection, key G). Group by group
  also orders the queue (`useVerifyQueue.arrange`, `groups.groupOrder`/`stepThrough`): S, ←/→, the move
  on after a decision and the position counter follow the rows on screen, items of folded groups are
  skipped (unless nothing else is left), and the switch set to one group shows only its header row.
  Only people who may sign off get *Sign off* on a header row; the others see the state spelled out.
  The Review panel's group filter (`margin/MarginGroupFilter.vue`, `reviewMargin.group`: one menu with
  each group's progress and sign-off) narrows the panel's rows and counts (`countsFor(…, group)`,
  `documentCounts(…, group)`); the group pill and *Move to group* live in `ClaimRow`.
- Sources (ADR 2 F1, `components/sources/`, guide [Sources](../guide/sources)): rail section `sources`
  (lucide `Paperclip`, panel and view, guests too) with `SourcesPanel` (rows `SourceRow`, pills from
  `kinds.ts` `sourcePills`, add menu, file drops) and the view `views/project/SourceView.vue` at
  `sources/:sourceKey?v=&sel=&diff=` (`v` = 12 hex or `v3`, none = head; `sel` = selector; `diff` = the
  older version compared). The list lives in the pinia store `sources` (reloaded after writes and,
  debounced, on `claims` events). **Viewer framework**: `registry.ts` maps a kind to `{viewer, diff}`
  (`registerSourceViewer`); every viewer takes `SourceViewerProps` (`api`, `source`, `version`, `head`,
  `selector`, `mode` `view` | `pick` | `focus`, `editable`) and emits `select(selector)`; a kind without
  its own viewer opens in the read-only text viewer, and the text diff (Monaco `createDiffEditor`) is
  every kind's default diff. `SourceStage` is the one place that picks viewer or diff (source view,
  picker, Verify). Built viewers: `TextSourceViewer` (code and the fallback: read-only Monaco,
  highlighting only, by the file's name as in the project editor, else by the format; a selection → whole lines `L<a>-L<b>`) and
  `NoteSourceViewer` (Monaco markdown; editable on the head for editors; `noteSaver.ts` saves 2 s after
  the last change and at once before a selection is cited; lines or paragraphs `p:<n>`, counted as
  `sources/resolve/note.py` counts them, `lib/sources/address.ts`). Version texts are cached per
  source and version (`useSourceText.ts`; the content route's normalised lines, a note's raw bytes for
  editing). **Attach flow**: `EvidenceDialog` (a claim card's plus, key **A**; a dialog
  over most of the window, as a side panel is too narrow to read a page or select lines in) has pill tabs
  *Papers | Sources*, both drawn in `PickerPanes`: the list left, the chosen thing in full size right.
  `PaperPicker`: papers (cited ones first, only analysed ones) → items, marked in the PDF, whose viewer has
  the document key `evidence:<paper id>` so a PDF of the same paper behind the dialog stays put.
  `SourcePicker`: viewer in `pick` mode → *Attach selection* / *Attach whole source*, emits the address.
  Guard `evidenceIsAddedByHandInADialogWithThePaperOrSourceInFullSize.test.ts`. The new-claim form has no
  *kind*: it shows what the claim cites, and the kind follows from the keys (`claimKindOf`; the API keeps
  `kind`); the view's
  `SourceSelectionBar` (always shown, so selecting never shifts the text) offers the address to copy
  and *Link to claim…* (`LinkToClaimPopover`). Evidence is not dragged anywhere (writing-agents.md,
  "Citing an item"; guard `evidenceIsLinkedFromMenusAndNeverDragged.test.ts`).
  `Evidence` is a union (`PaperEvidence | SourceEvidence`, `isSourceEvidence`); claim cards render
  `SourceEvidenceRow`, hovers *name · selector* (`lib/sources/evidence.ts`), and `EvidencePane` shows
  `SourceEvidenceView` (the viewer in `focus` mode at the evidence's version; for changed evidence the
  diff `prev_version` → version, switchable to *Now*).
- Image and data viewers (ADR 2 phase 3, stream V2; guide [Data](../guide/sources#data),
  [Images](../guide/sources#images)), registered in `registry.ts` for `image` and `data`. Selectors
  are parsed and written in `lib/sources/viewSelectors.ts` the way `sources/address.py` and the
  resolvers read them; the content route's extra shapes (`data`, `vision`) are typed in
  `lib/sources/viewTypes.ts`. **Image** (`viewers/ImageSourceViewer.vue`, `image/`): `ImageCanvas`
  zooms (wheel, around the pointer) and pans in plain numbers (`imageView.ts`: screen = image × scale +
  offset), draws rectangles in whole original pixels of the meta's `width` × `height` (EXIF orientation
  applied, as the browser shows it), nudges them by key and frames the cited one in focus mode. The
  pixels come from `GET …/image?version=` (a named version is immutable in the cache); an image over
  2048 px a side loads first as `max_side=2048` and as uploaded only once the zoom needs the pixels.
  `VisionList` shows `content.vision` (model output, labelled so). The diff shows both versions side by
  side and says when a resize lost the rectangle. **Data** (`viewers/DataSourceViewer.vue` picks by
  format, `data/`): `DataTable` is a grid on `lib/rowWindow.ts` (24 px rows, sticky header and row
  numbers) whose rows load in blocks of 200 through `content?offset=&limit=` (`tableRows.ts`); tables
  past 100 000 rows are paged, since a virtual list higher than that exceeds what browsers lay out.
  `tableMarks.ts` turns a selector into marks and a click or the keyboard cursor into a selector;
  columns are named by header unless the name would read back as another column (empty, padded,
  numeric, repeated), then by number. `RowKeyControl` sets `PUT …/settings {row_key}` (editors, on the
  head in the view). `DataJsonTree` loads a node's children in windows of 200 when it opens
  (`jsonTree.ts`; `expandTo` opens the way to a cited pointer, loading further windows until it is
  listed) and prints the chosen node beside the tree. Logs (`DataLogView`) are read from the version's
  bytes (`logText.ts` counts lines as `resolve/logfile.py` does), since the content route answers at
  most 5000 lines a call. The data diff is a row diff for tables (`rowDiff.ts`: LCS over row contents
  between the common head and tail, removed+added pairs shown as changed rows with their changed
  cells by column name, equal runs folded; the first 20 000 rows of each version) and the Monaco text
  diff for JSON (indented) and logs (`TextSourceDiff` takes a `load` and `format` for that).
- Web and HTML viewers (ADR 2 phase 3, V1; registered at the end of `registry.ts`): `html` →
  `HtmlArtefactViewer` (see [The sandboxed viewer](#the-sandboxed-viewer)); `web` → `WebSourceViewer`
  with `WebSourceDiff`. The web viewer reads `GET …/content` without a selector (`layer`: blocks with
  their sentences and the sections, `viewers/webLayer.ts` caches it per version) and renders it as text
  in our typography (`h1`–`h6` by `level`, paragraphs; `whitespace-pre-wrap`, never HTML). Selectors
  (`lib/sources/web.ts`, as `sources/resolve/web.py` counts them): a text selection whose ends both lie
  in sentences gives `s:a-b`, else the blocks `p:a-b`; a click on a block `p:n`; a heading's **#**
  button `sec:n` (the section that heading opens). The cited passage is marked (whole blocks or single
  sentences) and scrolled into view when the selector comes from outside (Verify, a link), not when the
  reader just chose it. `WebFetchBar` (also shown by `SourceView` for a link that has no version yet)
  carries the URL (`target=_blank`, `rel="noreferrer noopener"`), `meta.fetched_at`, the fetch state of
  `source.fetch` (queued/fetching: `GET …/sources/{source}` is polled every 2 s until it ends, then the
  view reloads through the viewer's `saved` event; failed: the reason by `code`,
  `sources.web.error.<code>`, the server's `error` as tooltip) and *Refetch* (`POST …/refetch`; editors,
  head, `view` mode). `WebSourceDiff` compares two versions block by block (common prefix and suffix,
  then an LCS of the block texts), striking removed blocks and marking added ones (a replaced block
  marks only its changed words, architecture.md "Diffs"), the evidence's span
  before (amber) and now (blue).

## Guards

`test_verify_a_changed_sentence_or_evidence_shows_as_changed_since_verified.py`,
`test_verify_agents_can_read_but_never_set_verified.py`,
`test_verify_queue_shows_callers_only_the_evidence_their_claims_view_allows.py`,
`test_verify_the_checker_runs_after_linking_and_stores_verdicts.py`,
`test_a_partly_claim_gets_a_proposed_item_that_people_and_agents_take_or_dismiss.py`,
`test_the_checker_reads_the_sentences_before_a_claim_and_its_section_as_context_only.py`,
`test_an_edit_of_a_claims_passage_or_the_context_before_it_makes_only_that_claim_due.py`,
`test_verify_agent_written_sentences_get_evidence_or_are_flagged.py`,
`test_verify_queue_updates_the_named_claims_and_keeps_counts_exact.py`,
`test_agents_can_group_claims_but_never_sign_off_a_group.py`,
`test_the_review_rule_decides_who_may_verify_and_sign_off.py`,
`test_a_signed_off_group_shows_changed_when_a_member_claim_changes.py`,
`test_validation_report_lists_claims_evidence_and_reviewers_and_withholds_confidential_excerpts.py`,
`test_a_claims_validation_group_travels_through_git_by_name.py`,
`test_source_addresses_parse_into_one_canonical_form.py`,
`test_a_paper_only_claim_keeps_its_fingerprint_after_sources_land.py`,
`test_a_new_pdf_version_under_a_cited_item_marks_the_verified_claim_changed.py`,
`test_a_review_names_the_fingerprint_it_saw_and_is_refused_when_the_claim_moved_on.py`,
`test_a_deleted_claim_keeps_its_review_log_and_only_editors_delete_claims.py`,
`test_existing_verifications_survive_the_fingerprint_change.py`,
`test_the_markdown_report_escapes_user_text_and_signs_off_before_the_description.py`,
`test_a_new_source_version_marks_citing_claims_changed_only_when_the_span_changed.py`,
`test_lost_source_evidence_turns_the_claim_changed_and_cannot_judge.py`,
`test_evidence_keeps_the_quote_it_was_attached_to.py`,
`test_reanalysing_a_file_moves_evidence_to_the_same_sentence.py`,
`test_evidence_whose_sentence_a_reanalysis_drops_is_lost_and_its_claim_changed.py`,
`test_reanalysis_never_leaves_evidence_pointing_at_another_sentence.py`,
`test_confidential_sources_reach_tokens_only_as_capped_budgeted_excerpts.py`,
`test_guests_list_confidential_sources_but_never_read_their_content.py`,
`test_confidential_hides_only_the_pdf_and_full_text_from_tokens_and_guests.py`,
`test_the_checker_never_judges_notes_or_images_without_a_vision_model.py`,
`test_vision_output_is_stored_beside_the_text_layer_never_over_it.py`,
`test_image_evidence_follows_its_rectangle_and_changes_only_when_its_pixels_change.py`,
`test_image_sources_refuse_svg_oversized_files_and_decompression_bombs.py`,
`test_agents_get_pixels_of_open_images_and_of_confidential_ones_only_their_size.py`,
`test_validation_report_shows_image_evidence_as_its_rectangle_and_crop_of_open_images_only.py`,
`test_agents_upload_read_and_cite_sources_with_the_evidence_tools.py`,
`test_the_project_chat_reads_searches_and_cites_sources.py`,
`test_search_sources_finds_every_kind_with_text_by_its_citable_address.py`,
`test_confidential_sources_reach_token_search_only_as_capped_budgeted_snippets.py`,
`test_a_project_copy_keeps_its_sources_and_the_source_evidence_of_its_claims.py`,
`test_a_copy_keeps_lost_evidence_lost_with_the_quote_it_cited.py`,
`test_link_fetch_refuses_private_loopback_metadata_and_rebinding_addresses.py`,
`test_link_fetch_sends_only_the_url.py`, `test_link_fetch_limits_size_type_and_time.py`,
`test_a_fetched_page_becomes_a_text_layer_without_markup.py`,
`test_a_refetched_page_keeps_claims_whose_cited_passage_is_found_again.py`,
`test_agents_add_and_refetch_web_links_with_the_source_tools.py`,
`test_every_evidence_reader_goes_through_for_claims.py`,
`test_html_artefacts_are_served_only_as_inert_attachments.py`,
`test_html_artefact_evidence_is_static_element_text_and_follows_by_id.py`,
`test_a_csv_row_citation_survives_an_inserted_row_and_a_changed_cell_marks_the_claim_changed.py`,
`test_data_sources_read_as_windows_and_follow_json_pointers_and_log_lines.py`,
`test_data_parsers_refuse_oversized_deep_and_binary_input.py`,
`test_the_number_check_catches_wrong_numbers_and_accepts_rounding_and_percent_fractions.py`,
`test_rounded_and_scaled_numbers_match_the_evidence_at_the_claims_own_precision.py`,
`test_validation_report_shows_data_evidence_as_rows_in_md_tex_and_html.py`, vitest
`htmlArtefactFrameIsSandboxedWithoutSameOriginOrNetwork.test.ts`,
`webLinksShowTheirTextLayerFetchStateAndCitePassages.test.ts`, vitest
`verifyGroupsClaimsUnderHeaderRowsAndSignsOffOnlyVerifiedGroups.test.ts`,
`test_verify_an_orphaned_claim_is_never_counted_as_verified.py`, vitest
`anOrphanedClaimIsReattachedNotVerified.test.ts`,
`verifyModeMarksStatesAndWalksTheQueueByKeyboard.test.ts`,
`verifyQueueRendersOnlyTheRowsInViewAndUpdatesItemsInPlace.test.ts`,
`aMarkIsScrolledIntoViewUntilItSettlesOrTheReaderTakesOver.test.ts`,
`test_the_source_list_counts_cited_spans_a_new_version_changed.py`, vitest
`sourceAddressesAndSpansMatchTheServersSelectors.test.ts`,
`aSourceKindWithoutItsOwnViewerFallsBackToReadOnlyText.test.ts`,
`noteSavesAreDebouncedAndFlushedBeforeASelectionIsCited.test.ts`,
`sourceSpansDragLikeReaderItemsWithTheirAddress.test.ts`,
`sourceRowsAndCardsNameASourceByNameSpanAndState.test.ts` and
`annotationDecorationsMapAnchorsOntoMonacoRanges.test.ts`, e2e
`writing-verify-mode-walks-claims-by-keyboard.spec.ts` and
`long-pdfs-margins-and-queues-render-only-what-is-in-view.spec.ts`.
