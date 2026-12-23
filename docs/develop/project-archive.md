# Project archives

A whole project exported to one file and imported again as a **new** project, on this instance or
another (decided in [ADR 8](./decisions/0008-project-export-and-import)). Code:
`backend/src/sqa_papers/projects/archive/`, routes `api/routes/project_archive.py`, CLI
`sqa-papers export-project` / `import-project`, UI `ProjectExportSettings.vue` (project settings →
Export) and `ImportProjectDialog.vue` (project list → Import project).

An archive is the second exception to "nothing but identifiers and titles leaves the house": it holds
the project's confidential papers and sources. It is a deliberate download by a project owner, written
to `audit_log`, like the compiled PDF.

## The file

`<slug>-<date>.sqaproj.zip`, blobs stored uncompressed, everything else deflated:

| Entry | What |
|---|---|
| `manifest.json` | `format` `sqa-project-archive`, `version` 1, `instance` (the exporting instance's id, `instance_identity`, migration 037), `exported_at`, `exporter` (username), `migration` (latest applied), `embed_model`, `project` {id, title, slug}, `rows` per table, `confidential` {papers, sources}, `blobs`, `missing_blobs`, `git` |
| `people.json` | every user an exported row names: id, username, display name, OIDC subject, project role |
| `tables/<t>.jsonl` | `row_to_json` per row, stored columns only (generated ones are recomputed) |
| `blobs/<sha256>` | every blob the rows name (`housekeeping.BLOB_REFERENCES`) |
| `git.bundle` | `git bundle create --all` of the project's bare repository (absent when it has no commits) |
| `signature` | HMAC-SHA256 over the sorted lines `<entry> <sha256>` of every other entry, keyed with `HMAC(SECRET_PEPPER, "sqa-project-archive")` |

The export runs in one `REPEATABLE READ` transaction, so the rows are one consistent snapshot; it is
written to `<file>.part` and renamed when complete. A blob a row names but the disk does not hold is
listed in `missing_blobs`; the import drops the rows that need it.

## What travels

`tables.py` is the one list: every exported table with the SQL that scopes it to the project, in
parent-first order, plus `EXCLUDED` with the reason for each project-scoped table that stays home
(members travel as `people.json`; tokens, share links, invitations, presence, tags, notifications,
the audit log, LLM usage and excerpt budget resets do not). `catalogue.py` reads columns, keys and
foreign keys from the live catalogue, so the code names no column of the exported tables except the
few with a meaning of their own:

- `OWNER_COLUMNS` (`chats.owner_id`, `reports.owner_id`): the importer owns the row;
- `NAME_COLUMNS`: an author nobody may be named keeps their name in `guest_name` (threads, comments);
- `tables.NEVER` (token and share-link references): always NULL;
- `tables.MONOTONE` (`ydoc_snapshots.upto_update_id`, `projects.git_synced_upto`): a position in the edit
  log, mapped to the newest imported update at or before it;
- the deferred cycles `papers.current_file_id`, `sources.head_version_id`, `items.parent_id`, written
  after all rows.

**Guard**: `test_every_project_table_is_exported_or_excluded_with_a_reason.py` walks the foreign-key
graph from `projects`; a new table that reaches it must be in `TABLES` or `EXCLUDED`. A new column in
an exported table travels on its own; one the importer does not know (an archive from a newer schema)
is refused.

## Import

`importing.import_archive(path, importer_id, admin=…)`:

1. **Read defensively** (`reading.Archive`): entry names from a whitelist (no paths, no `..`), at
   most 500 000 entries, 64 GiB unpacked in all, a compression ratio of at most 200 for entries above
   1 MiB, manifest/people/signature at most 64 MiB, one row line at most 512 MiB, JSON parsed line by
   line. The data disk must keep `KEEP_FREE` (2 GiB) free after the whole archive is unpacked: a full
   disk stops the shared Postgres. An unknown format, a newer `version` or `migration`, an unknown
   table or column, or a duplicate id is refused (`Refused`, with its problems) before anything is
   written.
2. **Blobs first**: every entry is hashed, and each `blobs/<sha>` is streamed into the blob store
   (`blobs.put_stream`, refused when the bytes do not hash to the name). Rows are committed after, so
   blob garbage collection never sees a row without its blob.
3. **Trust** (ADR 8 §5): the archive is trusted when its signature verifies with this instance's key,
   or the importer is an admin (the CLI imports as admin unless `--untrusted`).
4. **Git**: the bundle is verified and fetched (`fetch.fsckObjects`) into the new project's bare
   repository, created by `gitrepo.repo.ensure` with the instance's hooks and config.
   `git_head` is kept when its commit arrived, else NULL.
5. **One transaction** for every row: a fresh uuid for every uuid key, fresh sequence values (in
   batches, order kept) for bigint keys, and every occurrence of an old id rewritten by one `IdMap`:
   foreign keys, `uuid[]`, jsonb (whole strings and ids inside strings) and ids in text. Rows go in
   in batches of 500 through `jsonb_populate_recordset`, listing only the columns the archive has, so
   the database parses every value and defaults fill the rest. The project row's main file, engine, settings and
   auto-archive days pass the checks a settings change applies (`registry.check_patch`): an archive
   sets nothing an owner could not set in the project settings (a main file that reads as a compiler
   option, say).

**A reference the archive does not explain goes nowhere.** A foreign key whose value is not in the
id map becomes NULL, or the row is dropped (and its key forgotten, so its children follow) when the
column is required. An embedded id that is not mapped becomes the nil uuid. An archive can therefore
never point at another project's rows or at a person it was not allowed to name, whatever it
contains (`test_an_archive_can_never_point_at_another_projects_rows_or_people.py`).

The new project gets its own id, slug, owner (the importer), timestamps, an unarchived state and a
fresh automatic-archiving baseline; title, description and manuscript go through
`registry.insert_project`, the remaining columns are the archive's. Unfinished work does not resume:
a running build is an error, a running chat turn is cancelled, a queued or processing paper analysis
has failed (`hooks.py`).

**People** (`people.py`): matched by OIDC subject, then username; disabled accounts are not matched.
In a trusted archive a matched person becomes a member with their old role (the original owner stays
an owner beside the importer) and rows keep naming them. In any other archive matched people are
**invited** with their old role (an owner as editor), and their rows are imported like those of
unmatched authors: author columns NULL with the name kept (`guest_name`), a review or sign-off by
someone not mapped moves to `review_original` / `signoff_original` and the state starts over. The
importer is always mapped to themselves.

**Claims**: fingerprints are hashes over ids. After the rows are in, `fingerprints.carry` recomputes
each claim's and group's state in the old id namespace and moves them to the new ids with the
machinery that follows evidence through a re-analysis (`writing.evidence_follow.carry_fingerprints`),
so a reviewed claim stays reviewed.

**Embeddings**: vectors are kept when the manifest's `embed_model` equals the target's `EMBED_MODEL`;
otherwise they are cleared and an `embed_missing` job is queued per paper (when the target embeds at
all). The report says `kept`, `queued`, `cleared` or `none`.

Every export and import writes an `audit_log` row (`project.export` / `project.import`) with the
counts of confidential papers and sources.

## Jobs, routes and files

| Route | Gate | What |
|---|---|---|
| `POST /api/projects/{id}/export` | owner (no tokens, no guests) | queues `project_export`, 202 `{id, status}` |
| `GET /api/projects/{id}/exports/{job}` | owner who started it | progress, then `{size, download, confidential}` |
| `GET /api/projects/{id}/exports/{job}/file` | owner who started it | the zip; 409 not ready, 410 removed |
| `POST /api/projects/import` | any signed-in user | streams the body to `DATA_DIR/imports/`, 413 above `IMPORT_MAX_MB` (4096), queues `project_import` |
| `GET /api/projects/imports/{job}` | the user who started it | progress, problems, then the report |

Another user's job answers 404. Both jobs report progress (`jobs.progress`) while they run; the UI
polls every second (`lib/projectArchive.ts`). A refused archive ends the job with its problems; the
upload is removed when the job ends. Exports lie in `DATA_DIR/exports/`; hourly housekeeping removes
them after `ARCHIVE_KEEP_HOURS` (24), and leftover uploads after the same time. nginx and the Helm
ingress accept 4200 MB on the import route (docs/develop/deployment.md).

The import report: the new project, `trusted` and why (`signed`, `admin`, `unsigned`, `not_verified`),
whether the same instance exported it, who became a member, who was invited, which names were kept
without a person, row counts, dropped rows per table, and the embedding outcome.

CLI (same code, no job queue): `sqa-papers export-project <id|slug> <file>` (as the project's owner)
and `sqa-papers import-project <file> [--owner <username>] [--untrusted]`; both print a JSON summary.

Agents get neither: `project.export` and `project.import` are excluded in the
[agent-parity table](./agent-parity) (a whole-project download with confidential papers and a new
project owned by a person are decisions for people).

## Ordinary LaTeX ZIPs

The same route and job take a LaTeX project (Overleaf's *Download source*, a zipped folder), so people need
not know which kind of ZIP they have. `service.run_import` decides by content: a ZIP with a `.tex` entry goes
to `projects/latex_import.py`, everything else to the archive import, whose entry whitelist never allows a
`.tex`. The check runs in the job, not in the request: a hostile central directory costs the worker, not
the API. The body's file name comes as `?name=` and titles the project.

- Unpacking is `zipio.unpack` with its limits. Hostile names (`..`, absolute, backslash) refuse the ZIP;
  merely unusable ones (`-x.tex`, `.git/`) are left out and reported.
- `latex_sources.py` (pure functions) guesses the main document (rank: not a `subfiles`/`standalone` part
  and not loaded by another document, `\begin{document}`, `% !TeX root` pointers, depth, name, size of
  what it loads) and the engine (`% !TeX program`, `latexmkrc`, packages; a document that tests its engine
  with `iftex` conditionals says nothing).
- Text in an older encoding is decoded with the codec its `inputenc` declares (else cp1252) and the
  declaration becomes `utf8`: live documents are UTF-8, and a Latin 1 `.tex` would be an uneditable binary.
- A root `sqa-refs.bib` is imported into Literature, which writes the generated file; `.sqa/` and
  `sqa-out/` are the tool's own and stay out.

The report has `kind: "latex"`. Guard:
`test_a_latex_zip_becomes_a_project_that_compiles_as_it_did.py`.

## Where this differs from ADR 8

- Git is fetched from the bundle into a repository made like every other (hooks, config) instead of
  `git clone --bare --mirror`; same refs, same hashes.
- An archive from a newer schema (`migration`) is refused, not only a newer `version`; an older one
  imports because only the columns it has are inserted.
- Reviews and sign-offs by a person the import does not map move to the `*_original` columns in trusted
  archives too (a person the instance does not know cannot sign here).
- Not carried: members' notification levels, `validation_group_log` fingerprints (the log keeps its
  states). Project quotas are not checked on import (the upload limit bounds it).

## Guards

- `test_every_project_table_is_exported_or_excluded_with_a_reason.py`
- `test_an_exported_project_imports_as_an_equal_new_project.py` (round trip: every exported table
  compares equal up to ids)
- `test_an_archive_can_never_point_at_another_projects_rows_or_people.py`
- `test_an_archive_this_instance_cannot_vouch_for_invites_people_and_keeps_only_their_names.py`
- `test_a_confidential_paper_or_source_arrives_confidential_and_keeps_its_lock.py`
- `test_a_malformed_or_hostile_archive_is_refused_before_anything_is_written.py`
- `test_an_archive_embedded_with_another_model_is_embedded_again.py`
- `test_only_owners_export_and_only_the_starter_gets_the_file.py`
- `anArchiveJobIsFollowedUntilItEndsAndItsReportNamesWhoCameAlong.test.ts`
- `aProjectArchiveDroppedOnTheProjectListIsImported.test.ts` (a `.zip` dropped on the project list or
  the import dialog starts the import as *Choose archive* does)
- e2e `a-project-exported-from-its-settings-imports-again-as-a-new-project.spec.ts`
