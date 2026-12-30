# Data model

Migrations are numbered SQL files in `backend/src/sqa_papers/migrations/`.

## Papers

`papers` has a UUID `id` (used in browser URLs), the owning `project_id` and a canonical `ref`:
`doi:10.xxx/yyy` (lower case), `arxiv:2401.01234` or `sqa:<ulid>`, unique per project. `paper_aliases`
maps every known identifier (DOI, arXiv, Semantic Scholar, OpenAlex, normalised title, BibTeX
key) to the paper rows carrying it (primary key `(alias, paper_id)`; lookups are scoped to a project).
`paper_files` holds PDF versions (sha256, page count, status). `metadata.suggested` keeps identifiers
found inside an uploaded PDF (suggestions only, see [Ingest](./ingest)).
State: `registered → pdf_uploaded → processing → ready | failed`.

## Items

Everything citable is a row in `items`, keyed per file:

| Key | Kind |
|---|---|
| `page:5` | page |
| `sec:2.1` | section (numbered, else `sec:<ordinal>`); `sec:abstract`, `sec:references` |
| `p:37` / `s:412` | paragraph / sentence |
| `fig:3`, `tab:1`, `eq:4` | figure, table, equation (unnumbered: `eq:u<n>`) |
| `cap:fig:3` | caption |
| `ref:12` | bibliography entry |

A key that would repeat within one file gets a `-2` (`-3`, …) suffix. References sit under
`sec:references`.

`locator` is `{"page": 5, "rects": [[x0, y0, x1, y1], …]}` in PDF points, top-left origin,
page 1-based. `data` carries table cells, LaTeX, parsed references or figure descriptions.
`item_links` connects items (`caption_of`, `cites`, `refers_to`, `in_section`).
`chunks` are section-aware search passages with a stored `tsvector` and an optional
embedding.

## Addresses

The public address of an item is `<paper ref>#<item key>`, e.g. `arxiv:2401.01234#fig:3`.
The deep link for people is `/p/<paper uuid>?item=<key>`. Claim evidence whose sentence a re-analysis of
its file dropped has the address `<paper ref>#lost:<old key>`: it names no item, the evidence carries the
quote and locator it cited (`claim_evidence.quote`, `locator`, `state`; [Ingest → Re-analysing a
file](./ingest#re-analysing-a-file)). A span of a project source has the
address `src:<key>@<sha12>#<selector>` (see [Sources](#sources)).

## Sources

`018_sources.sql` (ADR 2; behaviour in [Claim verification → Sources](./claim-verification#sources)):
evidence beyond papers, per project.

| Table | What |
|---|---|
| `sources` | `project_id`, `key` (unique per project, never reused after removal), `kind` (`code`, `data`, `web`, `note`, `image`, `html`), `format` (`python`, `markdown`, …), `origin` (`upload`, `project_file`, `note`, `url`, `artefact`), `name` (short, the extension last), `detail` (where it is from, shown behind the name in brackets), `project_file_id`, `url`, `confidential` (default false), `settings`, `head_version_id`, `created_by`, `created_via`, `removed_at` |
| `source_versions` | immutable: `source_id`, `seq` (1, 2, …), `sha256` of the bytes (unique per source; the bytes live in the blob store under that hash), `size`, `mime`, `meta` (images: `width`, `height`, `frames`), `text_layer` (notes: paragraphs; HTML artefacts: citable elements `{id, tag, start, end, generated?}` as offsets into the static text; images: none), `created_by`, `created_via` |
| `source_vision` | VLM output per version, `region` (`''` whole image, else `rect:x0,y0,x1,y1`) and `model`: the vision judge's description of a cited image region, separate from the text layer |
| `claim_source_evidence` | primary key (`claim_id`, `source_id`, `selector`): `version_id`, `span_sha256`, `state` `current` \| `lost`, `prev_version_id` / `prev_selector` (what a changed span was), `note`, `added_by`, `added_via`, `added_at`; beside `claim_evidence` (paper items) |
| `audit_log.source_id` | the source an agent call read (per-user per-source budget) |

A project copy copies these rows with new ids (every source, removed ones too, every version and its
vision rows, and the source evidence of the copied claims); the version bytes are not copied, both
projects' versions name the same blob by its hash.

## Projects hold the papers, audit

People see papers only through
`project_papers` (`project_id`, `paper_id`, `source`, `confidential`, `confidential_locked`,
`awaits_agent_pdf`, `note`,
imported BibTeX `bibtex_key`/`entry`): a member sees the papers of their projects, agent tokens
(`api_tokens.project_id`; rows of `kind = 'git'` are [personal git tokens](./auth#personal-git-tokens),
which have no project and read no papers) all papers of their project (confidential ones only as capped excerpts)
and share-link guests all of them too, without any paper's content (ADR 10;
`sqa_papers.access.visibility`).
A project paper whose paper has no ready PDF shows as *missing PDF* (the former "wanted").

**Each project owns its paper rows** (ADR 3 §2, `020_project_owned_papers.sql`). `papers.project_id`
names the one project a row belongs to; triggers refuse a `project_papers`, `project_bib_keys` or
`claim_evidence` row that points at another project's paper (a row without a project, made by a script,
is claimed by the first project that links it). So no write from one project (PDF, metadata, aliases,
merges after a metadata lookup) changes what another sees, and the lookup (`…/papers/lookup`) answers
only for the project's own rows (no existence oracle). Adding a DOI, arXiv id or title finds the
project's own row (one it holds, or held before, so a re-added paper keeps its key) or creates one
from the public metadata lookup; it never brings another project's PDF. An uploaded PDF always makes or
updates an own row (see [Ingest](./ingest)): only the analysis of byte-identical files is shared, as a
copy keyed by sha256. A project copy clones its rows the same way (`sqa_clone_paper`).

Migration 020 split every row held by several projects (counting bibliography keys and claim evidence
as holding): the first holder (oldest link) keeps the row, every other holder gets a clone with the
metadata as last seen, the aliases and every file version (same sha256, same version number, no
uploader) with a copy of its analysis; its link, keys, claim evidence (on the clone's file version),
chats, chat sources and audit rows move to the clone. Each split is recorded in `paper_split_clones`
(clone, original row, project) for the data step of migration 022, whose old fingerprint formula names
the original row (see [Claim verification](./claim-verification#fingerprint-and-changed-since-verified));
that step drops the table, so no lasting link between two projects' rows remains. Guards:
`test_splitting_shared_papers_keeps_every_holders_evidence_and_keys.py`,
`test_adding_a_paper_another_project_holds_makes_an_own_row.py`.

Before 020 (`009_projects_own_everything.sql`) the paper tables were a hidden store shared across
projects, deduplicated by DOI, arXiv id and file sha256.
`projects.manuscript = false` marks a literature-only project. `audit_log` has one row per agent call (token, tool, paper,
item, characters returned, project; the paper ref in `detail`).

`021_share_link_expiry_and_usage_events.sql`: `project_share_links.expires_at` is `NOT NULL` (every
link expires, at most 30 days ahead) and `usage_events` (`bucket`, `subject`, `at`) counts hourly
allowances such as a share link's compiles ([Accounts → Share links](./auth#share-links)).

### The confidential flag

`project_papers.confidential` and `sources.confidential` keep a paper's PDF and full text (a source's
content) inside: agent tokens read it only in capped, budgeted excerpts, share-link guests not at all;
everything else about it is visible to both ([ADR 10](decisions/0010-confidential-protects-the-pdf),
CLAUDE.md invariants). Only people with the editor role flip them, never agent tokens or share-link guests
(`projects/confidentiality.py`, ADR 3 §3):

- **The start value** depends on how the paper entered ([Ingest](./ingest#the-confidential-flag-at-the-start)):
  open when a member adds it by identifier, confidential for an upload without a confirmed DOI/arXiv id
  and for a paper an agent token adds without its PDF. `awaits_agent_pdf`
  (`035_agent_added_papers_await_their_pdf.sql`) marks the latter until its first PDF: the agent's own
  upload applies the upload rule, a member's keeps it confidential; a person's flip clears the mark.
- **Un-flagging is confirmed.** `PATCH …/papers/{id}` and `PATCH …/sources/{source}` with
  `confidential: false` answer 409 `confirm_required` unless the body also says `confirm: true`; the
  browser asks first and names who then reads it whole (agent tokens: the PDF and full text; for a
  source share-link guests too: its content). Marking confidential needs no confirmation.
- **Every flip is audited.** One `audit_log` row (`user_id`, `tool` `confidential:paper` /
  `confidential:source`, `paper_id` / `source_id`, `detail.confidential` the new value), written in the
  flip's transaction, and one `git_snapshot` job with `allow_empty` and a message, so the flip is a commit
  of its own in the project history, naming the paper or source either way. The owner reads the rows at `GET …/confidentiality-changes`
  (owners only, people only), shown as *Recent confidentiality changes* in the project settings.
- **Locked in copies** (ADR 3 §7; `024_confidential_locks_and_carried_reviews.sql`). Only owners copy a
  project. A paper or source confidential in the original is `confidential_locked` in the copy: it
  stays confidential (409 `locked`). A copy's claims start `unverified` and its groups unsigned; the
  original's review and sign-off are kept as `claims.review_original` / `validation_groups.signoff_original`
  (`{state, note, by, at, project_id}`) and shown as "verified in the original by X on D", never as
  current.

Guard `test_un_flagging_confidential_is_confirmed_audited_and_locked_in_copies.py`.

The migration turned every collection into a literature-only project (owner and editors
kept), gave writing projects their linked collections' papers, moved chats and reports into
projects and put papers held by nobody into a "Library (migrated)" project of their
uploader. `010_drop_pre_project_tables.sql` then dropped `collections`, `collection_editors`,
`collection_papers`, `paper_requests`, `project_collections`, `chats.collection_id`,
`reports.collection_id` and `papers.confidential` (confidential lives only on `project_papers`;
guard `test_reorg_core_no_code_refers_to_dropped_tables.py`).

## Personal project tags

Tags organise one user's project list (`031_personal_project_tags.sql`, `projects/tags.py`,
routes `api/routes/my_tags.py` below `/api/me`). They are **personal**: `project_tags` (`user_id`,
`name` unique per user with case ignored, 1–40 characters, `colour` from the fixed palette grey, blue,
green, amber, red, violet; at most 100 per user) and `project_tag_links` (`tag_id`, `project_id`).
Every query takes the acting user and touches only that user's tags; another user's tag answers like
a missing one (404). The project list (`GET /api/projects`, `registry.list_for_user`) returns each
project's tags of the requesting member in the same query, so the list renders in one request; a
single project (`GET /api/projects/{id}`) carries no tags, since every member would see the same
answer.

A user tags only projects they are a member of (`PUT /api/me/projects/{id}/tags` answers 404
otherwise, like a missing project). **When a membership ends the links go with it**: a trigger on
`project_members` (`sqa_drop_tag_links_of_former_member`) deletes the former member's links on that
project, whatever removed the row (removal by the owner, project or account deletion), so no stale link
names a project the user can no longer open and re-joining starts untagged; the reads join the
membership as well. Tags and links cascade with their user and project.

The routes are session-only (`current_user`) and outside `/api/projects/{project_id}`: a tag is
not a capability of a project, so agent tokens and share-link guests never reach them and the
[agent-parity](./agent-parity) matrix has no row for them. The colours are design tokens
(`--color-tag-*` in `index.css`: the house grey, blue, green, amber and red plus a violet, the
same hue in both themes). The list's view (selected tags, grouping, collapsed groups) is kept in the
browser per user (`lib/projectTags.ts`). Guards: `test_personal_project_tags_are_invisible_to_other_members.py`,
`test_tagging_a_project_requires_membership.py`, `aProjectShowsUnderEachOfItsTagsAndTheFilterNeedsEveryTag.test.ts`,
`theProjectListFiltersAndGroupsByTheUsersOwnTags.test.ts`.

## Automatic archiving

Archiving by hand stays as it was (`projects.archived`, editors, PATCH; refused to tokens). On top,
the **owner** can let a project archive itself after a number of days without activity
(`032_auto_archive.sql`, `projects/auto_archive.py`; project settings → *Archive and delete*):
`projects.auto_archive_days` (NULL = off, the default for every project including existing ones;
14–3650, the switch starts at 180). Only the owner changes it (`PATCH {auto_archive_days}`; editors
and share-link guests get 403), agent tokens never ([agent parity](./agent-parity), row
`project.archive`).

**Activity** (`LAST_ACTIVITY_SQL`) is what people and their agents do in the project, read from where it
is already recorded, not from a new counter: `projects.updated_at` (bumped by every text edit through
ydocs, file-tree changes, settings and papers added; *not* by comments, claims or builds), comments
(written, edited) and resolved threads, suggestions (made, revised, decided), claims (`created_at`,
`last_edited_at`, `reviewed_at`, `deleted_at` — not `claims.updated_at` or `projects.claims_changed_at`,
which the background checker and evidence follow-up also bump), validation-group sign-offs, project
chats and new sources. Not activity: builds (auto-compile follows edits anyway), git snapshots,
background checks and re-analysis, and opening or reading the project.

**Baseline** (`auto_archive_baseline`): set when the setting changes and when someone restores the
project. The project is due at `greatest(last activity, baseline) + auto_archive_days`, so a
project the worker archived and someone restored gets a full quiet period again instead of being
archived at the next hourly run although its last activity is old. The project row carries
`auto_archive_at` (that date; NULL when off or archived) and `auto_archived_at` (set by the worker,
cleared by archiving or restoring by hand): settings show "will be archived on … unless there is
activity" or "archived automatically on …", the project list a muted "archives in N days" pill from
14 days before (`lib/autoArchive.ts`).

The worker's hourly housekeeping (`auto_archive.run`) archives what is due in one `UPDATE`,
publishes a `project` event (`{"fields": ["archived"], "automatic": true}`) so open clients reload,
and logs each project. **Hook for warnings**: `auto_archive.due_soon(conn, within_days)` lists the
projects with automatic archiving on that are due within that many days (id, title, owner, days, due
date); the hourly `notify/archive_notice.py` calls it to tell the owner 7 days before, once per quiet
period ([Notifications](./notifications), `test_an_owner_hears_a_week_before_the_project_archives_itself.py`).
Guards: `test_automatic_archiving_waits_for_the_quiet_period.py`,
`test_a_restored_project_is_not_archived_again_at_once.py`,
`test_only_the_owner_sets_automatic_archiving.py`,
`test_tokens_are_refused_what_agent_parity_excludes.py`, `onlyTheOwnerSwitchesAutomaticArchivingOn.test.ts`,
`aProjectWarnsTwoWeeksBeforeItIsArchivedAutomatically.test.ts`.

## Model usage

`028_llm_usage.sql`: `llm_usage` has one row per completed model request (`at`, `project_id`,
`user_id`, `model`, `role` chat | embed | rerank | vision, `kind` = the work it served such as `chat`,
`claim_check`, `ingest_file`, `tool:verify_claim`, `prompt_tokens`, `completion_tokens`). Project and
user are nullable (calls tied to neither, and rows whose project or user was deleted later: the
foreign keys set them NULL). Written by `sqa_papers.llm_usage` ([Model calls → Usage
recording](./llm-calls#usage-recording)); read by the admin overview
([Deployment → Project usage overview](./deployment#project-usage-overview)). Index
`(project_id, at)`.

## Chats and reports

`004_chats.sql`: `chats`, `chat_turns`, `chat_messages` (the full model history — there is
no LangGraph checkpointer), `chat_sources` (citation registry), `reports` (Markdown with
sources; private, shared with users or with everyone via `shared_all`).

## Deleting a project

A deleted project is gone for everyone when the request returns, and the worker removes its rows afterwards
(`projects/deletion.py`). The request sets `projects.deleted_at` (migration 045), deletes the memberships
and invitations, revokes the share links and agent tokens, tells open connections to re-check their access
and queues a `delete_project` job, all in one transaction. The access gate (`registry.project_exists`,
`get_project`), git, the background sweeps and the admin's usage page skip marked projects. If the job
fails for good, the hourly housekeeping queues it again. There is no way back: the mark is not a bin.

The job's `DELETE FROM projects` removes everything the project owns through `ON DELETE CASCADE`. For every
deleted row Postgres looks up the rows that reference it, so every foreign key into a table the cascade
reaches needs an index that starts with its columns (`044_project_delete_uses_indexes.sql`; columns that may
be NULL get a partial index `WHERE … IS NOT NULL`). Without one, each lookup reads the whole table: before
`items.parent_id` had its index, a project with 25,000 items took over 20 minutes to delete. Guard:
`test_deleting_a_project_finds_every_dependent_row_by_index.py`. Foreign keys to `users` are left out: a
project delete never follows them. Requests that meet the delete's locks give up after 10 s
([architecture](./architecture), "A request never waits long for a lock").

## Storage quotas and housekeeping

**Per-project quota** (`projects.store.check_quota`): every new file or folder and every binary
write in a project's file tree is checked before anything is stored (no row, no blob) against
`PROJECT_MAX_FILES` (default 20 000; files and folders, implicit parent folders included) and
`PROJECT_MAX_MB` (default 2048; blob bytes of the project's binary files plus the text being written;
replacing a binary counts the difference). Uploads, zips (checked whole before unpacking), git
pushes, restores, agent tools and project copies all write through the store, so one check covers
them; a refusal is 413 `quota_exceeded` (the file tree shows `editor.tree.quotaExceeded`; a refused
change in a git push is reported as ignored, like other refused changes). Live edits of an existing
text document are not counted (they are bounded per document by ydocs). Two writes racing at the
limit may overshoot it by what they add together. Git repositories have their own quota
(`GIT_REPO_MAX_MB`, docs/develop/git-bridge.md).

**Zip download** (`GET /api/projects/{id}/download.zip`): streamed. Text comes from the live
documents, binaries are read from the blob store in chunks (`materialize.files(lazy_binaries=True)`,
`zipio.stream`), so a large project never sits in memory whole.

**Housekeeping** (`sqa_papers/housekeeping.py`, run by the worker loop once an hour):

- expired sign-in sessions are deleted (`auth.sessions.purge_expired`);
- **blob garbage collection**: a blob no row references (`BLOB_REFERENCES`: `paper_files`,
  `project_files`, the four build output columns of `project_builds`, `source_versions`) is deleted
  once its file is older than `BLOB_GC_GRACE_HOURS` (default 24), and so are stale temp files.
  Writers store the blob first and commit the row that names it right after; `blobs.put` refreshes
  the mtime of bytes it finds already stored, so a blob that is about to be referenced is always
  young. References are read after the candidates are listed and the mtime is checked again right
  before the unlink; a missing table fails the query and nothing is deleted. A new `*sha256`
  column must be added to `BLOB_REFERENCES` or `NOT_BLOB_COLUMNS` (guard
  `test_unreferenced_blobs_and_expired_sessions_are_collected_by_the_worker.py`);
- git repositories of deleted projects (older than the grace period) are removed; the others get
  `git gc --auto` (requests never trigger gc, `gc.auto` is 0 in the repository config).
- owners hear 7 days before a project archives itself, then projects whose owner switched on automatic
  archiving are archived once they were quiet long enough ([Automatic archiving](#automatic-archiving));
- notification retention: read notifications after 90 days, all after 180, finished deliveries after 30
  ([Notifications](./notifications)).
- project archives (exports and leftover import uploads) older than `ARCHIVE_KEEP_HOURS` (default 24)
  are removed ([Project archives](./project-archive)).

Build outputs are kept for every build (they stay referenced); retention of old builds is not
implemented yet.
