# Git bridge

Every writing project is projected into a bare repository `DATA_DIR/git/<project_id>.git`. Git is
a projection of the live Yjs documents, not their source: the bridge commits the live state and
merges pushes back into it. Code: `backend/src/sqa_papers/gitrepo/`, `api/routes/git_http.py`,
`api/routes/project_history.py`.

**Invariant.** `projects.git_head` is the newest commit whose tree equals the live state as of
`projects.git_synced_upto` (an `ydoc_updates` id). If `refs/heads/main` differs from it, a push
has landed that is not applied yet, and snapshots wait.

## Snapshot

`snapshot(conn, project_id)` (`snapshot.py`) builds a tree with git plumbing (`hash-object`,
a temporary index with `update-index` + `write-tree`, `commit-tree`, `update-ref` with the old
value as a check), never a working tree:

- content: every text and binary file from `projects.materialize` (generated ones included)
  plus `.sqa/claims.json` from `writing.sidecar.export_claims`. Clones leave the platform; since ADR 10
  (2026-12-20) the flag protects only a paper's PDF and full text, neither of which is in the tree, so
  `sqa-refs.bib` carries every project paper's entry (a clone builds) and the sidecar every claim's
  evidence by address, confidential papers and sources included (never item text);
- a commit only when the tree differs from main's;
- author: the first user with live edits since the last snapshot, the others as
  `Co-authored-by` trailers (guests have no user and are not named); committer
  "SQA Paper Tool"; message `Update <path>` / `Update N files` unless given.

When: the worker's sweeper looks at `projects.dirty_at` every 30 s and enqueues one `git_snapshot`
job per dirty project with `run_after = dirty_at + GIT_SNAPSHOT_IDLE` (120 s); before serving any
clone or fetch (`info/refs?service=git-upload-pack`); on *Name version* (then tagged `v/<n>`);
after a push or restore; right away (a queued snapshot pulled forward) when a comment thread or claim is
created while the project has unsnapshotted edits (`jobs.snapshot_soon`, so the history shows what it was
written about, [Anchors](./anchors#what-an-anchor-was-first-placed-on)); and
`POST /api/projects/{id}/git/snapshot`. A failed snapshot before a
clone is logged and the last committed state is served.

## Smart HTTP

`/git/<slug>.git/…` and `/git/s/<share token>/<slug>.git/…` run `git http-backend` as a CGI
subprocess (`smart_http.py`); the response streams back. Only the smart endpoints (`info/refs`,
`git-upload-pack`, `git-receive-pack`) are served.

**Request bodies.** An `upload-pack` body (fetch negotiation) streams to `http-backend`, which
buffers it in memory: both our feeder and `GIT_HTTP_MAX_REQUEST_BUFFER` stop at 10 MB
(`UPLOAD_BUFFER_BYTES`, git's own default). A `receive-pack` body is first **received in full**
into `DATA_DIR/git/.incoming/` (`incoming.py`) — no lock, no database connection — and only then
fed to `receive-pack` from that file, so a client that trickles its pack ties up a file and a slot,
never the project's git lock or a pooled connection. Before anything reaches the repository it is
refused with:

- 415 for any `Content-Encoding` but identity: `http-backend` would inflate gzip without a cap
  (git clients compress only `upload-pack` requests, never pushes);
- 413 over `GIT_PUSH_MAX_MB` (default 200), by `Content-Length` or while it streams in; the same
  number is `receive.maxInputSize` in the repository config and in the request's `GIT_CONFIG_*`;
- 413 (`quota_exceeded`) when the repository on disk plus the received body would exceed
  `GIT_REPO_MAX_MB` (default 1024);
- 429 while another push to the same project is still being received (one slot per project, a
  non-blocking `flock` on `.locks/<project_id>.push`).

Refusals are written to `audit_log` (status `refused`, `detail.reason`).

Access (`access.py`): HTTP Basic with a [personal git token](./auth#personal-git-tokens) as the
password (any user name; role = the person's membership, 404 where they have none), user name + agent
token with scope `git` of a project member (role = membership), or user `share` + share token, or the share token in the path
(role = link role: viewer, commenter or editor). `receive-pack` is enabled per request (`http.receivepack` via
`GIT_CONFIG_*`) only for editors and owners. Every service call is written to `audit_log`; share
tokens in paths are scrubbed from the access log. A 401 carries `WWW-Authenticate` (except for
path tokens) so git prompts.

**Push rules** live in the repository (`repo.ensure` rewrites them on every use):
`receive.denyNonFastForwards`, `receive.denyDeletes`, `receive.fsckObjects`,
`receive.maxInputSize` (a changed `GIT_PUSH_MAX_MB` rewrites hook and config), and a `pre-receive`
hook that accepts only `refs/heads/main`, only fast-forward (except below), no blob over 20 MB and no tree
over 200 MB.

### Replacing the history

Two pushes may bring a history that does not build on `main` (`rewrite.py`). Applying them needs nothing
special: `apply_push` compares trees, not commits.

- **The first push into an untouched project.** Untouched: nothing was ever pushed and the files are
  exactly some template's starter files (`templates.is_starter`, any title) or none. `info/refs` then hides
  `main` from the pusher (`receive.hideRefs`), so git sends a creating update and a plain `git push` works.
  When that update arrives, under the project's lock and if the project still is untouched, the server's own
  first snapshot is taken off `main` (`set_aside`) and put back if the push fails. A clone of the untouched
  project pushes the same way.
- **A force push by an owner** (`GitAccess.can_rewrite`: role owner, not through a share link). The
  request lifts `receive.denyNonFastForwards` and tells the hook through `SQA_MAY_REWRITE`; everyone else is
  refused with the reason. `refs/backup/<n>` holds the old `main` before git runs (`hold`; dropped again
  if the push replaced nothing), and before the push reaches the live documents `keep_replaced` commits the
  live state on top of it, so neither commits nor unsnapshotted edits are lost, not even in a crash. `GET /git` (`replaced`) and the tool `list_history` list these states to owners; diff
  and restore work with their shas. The refs are hidden from everyone else's fetches and travel with a
  project export.

After any push, `latex_import.settle` sets main file and engine when the project's main file is gone, and
takes a pushed root `sqa-refs.bib` into Literature when the project had no generated one.

Guard: `test_git_an_untouched_project_takes_any_history_and_only_owners_replace_one.py`.

`repo.ensure` is safe to call in parallel (the first requests of a new project, API and worker):
creating and configuring the repository runs under an exclusive `flock` on
`DATA_DIR/git/.locks/<project_id>.lock`, every step is idempotent (config keys are only written
when they differ), and the hook — written last, atomically — marks a finished repository, so the
fast path takes no lock. It is a file lock and not the project's advisory lock because callers
may already hold that one on another database connection.

## Applying a push

`receive-pack` runs (from the received body) while the request holds the project's git lock.
When main moved,
`apply_push(old, new)` (`apply.py`) runs before the response is sent:

- per changed path (`git diff-tree -M --raw`): text → three-way merge of (old version, pushed
  version, live text) with `git merge-file`, the result written through
  `ydocs.service.replace_text` (origin `git`) as a minimal diff, so anchors and concurrent edits
  survive; added → create (text by name + UTF-8, else binary); deleted → delete; renamed →
  rename (+ merge if the content changed too);
- **conflict policy**: hunks both sides changed differently take the pushed side
  (`merge-file --theirs`); the paths are logged and published as a `git` project event with
  `warning: "conflicts"` (the editor does not display it yet);
- generated files, symlinks and submodules are ignored; a change the store refuses is reported
  as ignored instead of failing the push;
- `.sqa/claims.json` → `writing.sidecar.import_claims` (upsert by id, deletes only via
  `"deleted"`, status ignored; a claim is re-anchored from the file only when the pusher changed its
  anchor entry against the sidecar of the commit the push builds on; evidence follows the file,
  confidential evidence included, except that a confidential item is removed only when the base
  sidecar listed it: a clone made before ADR 10 never saw it, so its push keeps it; a claim's `group` names its validation group, created if missing, `null`
  ungroups, sign-offs never come from the file);
- then `anchors.reanchor_project` and a snapshot on top of the pushed commit ("Merge live edits
  into push …") if the live state differs, so main equals it again. Either way a `git` project event
  names the new head and open History panels reload.

The push itself has already succeeded at that point; if applying fails, a `git_apply_push` job
retries it (skipped if main has moved past it meanwhile).

## What survives a push

Comment threads, claims (evidence, review, validation group, sign-off) and suggestions (tracked
changes included) are [anchored](./anchors) stand-off: a push never deletes or duplicates one. The
pushed text reaches the live document as a minimal diff, so characters the push did not touch keep
their CRDT identity and every anchor on them stays exact; afterwards `reanchor_project` re-finds the
rest by quote.

| The push … | The annotation |
|---|---|
| inserts or deletes text elsewhere in the file, or changes only other files | stays where it was, state `ok`, review and sign-off unchanged (a push to another file leaves the `anchors` rows as they were) |
| renames or moves the file (`git mv`, git's rename detection, with or without edits) | follows the file, state `ok` |
| renames the file *and* rewrites it beyond git's rename detection (seen as delete + add) | found again by its quote in the new file, state `fuzzy`; review and sign-off kept |
| moves the passage within the file (or to another file) | the diff deletes and re-inserts it, so it is found again by its quote: state `fuzzy` ("worth a look"); the claim keeps its review while its sentence is unchanged |
| edits the passage | followed like a live edit (quote refreshed, state `ok`); a reviewed claim shows `changed`, its signed-off group `changed`; a suggestion on it turns `stale` when accepted |
| deletes the passage or the file | `orphaned`: still listed (under *Orphaned*, claims with status `orphaned`, the stored review kept) and re-attachable, never deleted |
| arrives while browsers keep typing | the server merges three-way and browsers merge the result as a CRDT update; anchors on both sides' text stay |

**The sidecar.** `.sqa/claims.json` is applied only when the push changed it. Claims keep their ids,
reviews, groups and sign-offs (status and sign-offs never come from the file). An anchor entry the
pusher left as cloned is stale, not an instruction: it never pulls a claim off the passage it
followed since (a moved passage, a renamed file, a re-attach made live after the clone); only an
entry whose path, quote or context the pusher changed re-anchors the claim (to the new quote, if it
is found; the claim then shows `changed`).

Guards: `test_comments_claims_and_suggestions_survive_a_git_push.py`,
`test_claims_pushed_back_through_the_sidecar_keep_their_ids_reviews_and_passages.py` (real `git`
against the real live documents, anchors and claims: `git_stubs.real_git_server`).

## Locking

One advisory lock per project (`hashtext('sqa-git:<id>')`, `lock.py`) is shared by snapshots,
pushes and restores. Snapshots take it transaction-level. Push handling holds it session-level
on a dedicated connection from after the body has been received, before `receive-pack` starts,
until the push is applied, and does
its database work on that connection (advisory locks are re-entrant per session), so no
snapshot can commit between the ref update and the merge.

## History, restore, versions

`history.py`: `git log` with authors from `Co-authored-by`, per-commit diffs, file at a commit. The log
comes in pages (`limit`, `skip`); the panel shows 50 commits and loads older ones on request. Guard
`test_a_pushed_history_reaches_the_open_history_panel_whole.py`.
**Pushers** (ADR 3 §9, `pushers.py`): the author and trailers of a pushed commit are the pusher's
claim. `smart_http.after_push` records the authenticated pusher of every pushed range in
`git_pushes` (user, token or share link, `old..new`, committed before the push is applied), and
`GET /history` marks the commits of the newest 100 ranges: `pushed_by` `{name, via}` ("Name (agent)"
for agent tokens, the plain name for a personal git token, "… (guest)" for links) and `authors_verified: false`; commits the server made keep
`authors_verified: true`. A pushed claim change (`.sqa/claims.json`) is attributed to the pusher too
(its author or last editor, [Four-eyes](./claim-verification#four-eyes)). Guard
`test_the_history_shows_pushed_authors_as_unverified_beside_the_pusher.py`.
**Restore** writes the old content as live edits (origin `system`, minimal diff), deletes files
that did not exist at that commit when the whole commit is restored (generated files and
`.sqa/claims.json` excepted), re-anchors and snapshots. **Versions** snapshot and tag
`refs/tags/v/<n>`, recorded in `project_versions`. A version label is one line of printable text
(no control characters, no line or paragraph separator; 422 otherwise): it goes into the commit
message, where a newline would add trailers.

## Why a projection

The live documents must accept edits from browsers, agents and git at the same time. Making git
the source would need a working tree per project and locks around every keystroke; making Yjs
the source lets git be rebuilt at any time, and a push becomes just another writer that goes
through the same minimal-diff path as an agent. Fast-forward-only as the rule keeps the merge in one
place: the server merges live edits, the client merges with `git pull`.
