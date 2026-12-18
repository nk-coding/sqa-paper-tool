# ADR 8: Exporting a whole project and importing it again

Status: built (2026-12-18), accepted the same day. The product owner answered the open questions
("Decided by the user") and asked to build it right away; §5 refines decision 3 for archives this
instance cannot vouch for (ADR 3's untrusted editors). How it works, and where the build differs from
this record, is described in [docs/develop/project-archive.md](../project-archive).

## Context

A project can be copied inside one instance (`POST /api/projects/{id}/copy`, ADR 3 §7), but the copy
leaves out people, comments, suggestions, builds, history and chats, and nothing at all moves a project
to another instance, or keeps a project outside the instance as a file. Wanted: export a project
**completely** to one file, and import that file into the same or another instance.

## Decided by the user (2026-12-18)

1. **Confidential papers and sources are exported too, by project owners only.** Every export is
   written to `audit_log` with the number of confidential papers and sources it carries; the flags
   (and their locks) arrive with the import.
2. **Everything members see travels**: files with their full edit history (the Yjs log and snapshots,
   so every anchor stays exact), the git history, named versions, every build with its PDF, comments,
   suggestions, claims with evidence and review logs, validation groups with sign-offs and logs,
   sources with all versions, chats, reports, paper notes and citation keys. **Not**: agent tokens,
   share links, invitations, notifications, presence, the audit log, LLM usage, excerpt budgets.
3. **People are matched, else kept by name**: by OIDC subject, then username; a matched person becomes
   a member with their old role. An author nobody matches keeps their display name where the row has
   room for one (comments and threads: `guest_name`; reviews and sign-offs: `review_original` /
   `signoff_original`, as a copy keeps them) and the importer owns the row.
4. **Analysis travels and is re-embedded only when needed**: items, links, chunks and figure
   descriptions are imported as they are, so item keys and evidence stay exact; the manifest names the
   exporter's `EMBED_MODEL`, and when the target's differs the imported chunks lose their vectors and
   the papers are queued for embedding (`embed-missing`).
5. **Any signed-in user imports, always as a new project** they own (new ids, new slug); an archive
   never merges into or replaces an existing project. Importing the same file twice gives two
   independent projects.
6. **UI and CLI, as worker jobs.** Project settings get an "Export" section (owners): it starts a job
   and offers the file when it is ready. The project list gets "Import project" (upload, a job with
   progress, then the new project opens). Admins get `sqa-papers export-project` and
   `sqa-papers import-project` for large archives and moves between instances. Agent tokens get
   neither (listed as excluded in the agent-parity table, like copy).

## Decision

### 1. The archive

One zip file, `<slug>-<date>.sqaproj.zip`:

| Entry | What |
|---|---|
| `manifest.json` | `format: "sqa-project-archive"`, `version: 1`, the exporting instance's id (random, stored once per instance), `exported_at`, exporter (username), the latest applied migration, `embed_model`, the project's title and slug, row and blob counts, the confidential counts |
| `people.json` | every user any exported row names: id, username, display name, OIDC subject, project role |
| `tables/<table>.jsonl` | one `row_to_json` per line, every column as stored (bytea as `\x…` hex, vectors as text) |
| `blobs/<sha256>` | every blob the rows name (paper files, binary project files, build outputs, source versions) |
| `git.bundle` | `git bundle create … --all` of the project's bare repository |
| `signature` | HMAC-SHA256 over the manifest and the SHA-256 of every other entry, keyed with a key derived from `SECRET_PEPPER` ("sqa-project-archive") |

The format is versioned. An importer refuses a newer `version` and an archive whose tables or columns
it does not know; an older archive is read through the per-version upgrades the importer carries.

### 2. One table list, one generic exporter and importer

`projects/archive/tables.py` lists every exported table with the SQL that scopes it to one project
(directly by `project_id`, or through its parent) in an order where parents come first, plus every
**excluded** project-scoped table with its reason. A guard walks the foreign-key graph from `projects`
in the live catalogue: every table that reaches `projects` is either exported or excluded, so a new
migration cannot silently fall out of the archive
(`test_every_project_table_is_exported_or_excluded_with_a_reason.py`).

- **Export** streams each table's rows (`row_to_json`) and the blobs they name into the zip; a worker
  job, so a large project does not hold a request.
- **Import** runs in one transaction: every UUID primary key gets a fresh id, every bigint key a fresh
  value from its sequence (allocated in advance), and **every occurrence of an old id is rewritten**:
  foreign-key columns, `uuid[]` columns and any string inside `jsonb` (claim fingerprints, chat tool
  results, report sources, verdicts) through one id map. Rows go in in batches through
  `jsonb_populate_recordset`, so the database parses every value into its column's type. The three
  cycles (`papers.current_file_id`, `sources.head_version_id`, `items.parent_id`) are written after
  their rows. `projects.id`, `owner_id`, `slug` and the timestamps of the new row are the target's.
- **A reference the archive does not explain goes nowhere**: a foreign-key value that is not in the
  id map (not a row of the archive, not a matched person) becomes NULL, or the row is dropped when the
  column is required. An archive can therefore never point a row at another project's paper, file or
  user, whatever it contains. Token and share-link columns are always NULL (neither travels).
- **Blobs** are written to the store first (content-addressed, each one checked against its name) and
  the rows committed after, so blob garbage collection never sees a row without its blob.
- **Git**: the bundle is cloned into the new project's bare repository (`git clone --bare --mirror`);
  `git_head` and the named versions' commits stay valid because commits keep their hashes.
- **Analysis**: same-instance imports share blobs by content hash; when the manifest's `embed_model`
  differs from the target's `EMBED_MODEL` (or is missing), `chunks.embedding` is cleared and an
  `embed-missing` job is queued per paper.

### 3. Jobs, files and limits

- `POST /api/projects/{id}/export` (owners) enqueues `project_export`; `GET …/exports/{job}` reports
  progress; `GET …/exports/{job}/file` streams the archive to the owner who started it. Archives lie
  in `DATA_DIR/exports/` and are removed by housekeeping after `ARCHIVE_KEEP_HOURS` (24 h).
- `POST /api/projects/import` (any user) streams the upload to `DATA_DIR/imports/` (at most
  `IMPORT_MAX_MB`, default 4096) and enqueues `project_import`; `GET /api/projects/imports/{job}`
  reports progress, problems and, when done, the new project's id. The upload is removed after the job.
- The zip is read defensively: no absolute paths or `..`, entry count and total unpacked size capped,
  compression ratio capped, each `blobs/` entry must hash to its name, JSON lines parsed one by one.
- CLI: `sqa-papers export-project <id|slug> <file>` and `sqa-papers import-project <file> --owner
  <username>` run the same code without the job queue.

### 4. Confidentiality and audit

- Only owners export; the export and the import each write an `audit_log` row (`project.export` /
  `project.import`, with the counts of confidential papers and sources), so a confidential paper leaving
  the instance is on record. The export dialog says that the file holds the confidential papers.
- Flags and locks arrive as they were; nothing becomes less confidential by travelling. Nothing about
  the archive changes what agents and guests see: the imported project starts with no tokens and no
  share links.
- The CLAUDE.md invariant "nothing but identifiers and titles leaves the house" is about the
  instance's outbound calls; an archive is a deliberate, audited download by an owner, as the compiled
  PDF already is. CLAUDE.md names it as the second exception.

### 5. People, and archives the instance cannot vouch for

Decision 3 matches people. A matched person is restored with their role, and rows keep naming them as
author, reviewer or signer. A hand-made archive could otherwise make anyone a member of the importer's
project and put words or sign-offs in their name, which ADR 3 (untrusted editors) rules out. So:

- **Trusted archive**: its `signature` verifies with this instance's key (this instance exported it
  and it was not changed), or the importer is an admin. People are matched as decided: members
  with their roles, rows attributed to them.
- **Any other archive**: people are still matched, but they are **invited** with their old role
  (`project_invitations`, they accept or not), and the rows they wrote are imported like those of an
  unmatched author: owned by the importer, their name kept as text. The import report says so and why.

The importer always becomes owner. The original owner, when matched in a trusted archive, stays an
owner beside them.

### 6. Phases

1. Backend: table list and guard, exporter, importer, people, signature, jobs, routes, CLI,
   housekeeping, agent-parity row; round-trip guard (a project with every kind of row exported and
   imported into the same database compares equal up to ids and people).
2. UI: project settings "Export" section, "Import project" on the project list (desktop and phone),
   i18n de/en; an e2e spec that exports a project and imports it again.
3. Docs: docs/develop/project-archive.md, the user guide, CLAUDE.md invariant exception.

## Consequences

- Every new migration that adds a project-scoped table must put it in the table list or the excluded
  list (the guard fails otherwise); a column added to an exported table travels on its own.
- Archives can be large (all build PDFs, all paper PDFs); they are files on disk for a day.
- An archive from a newer instance cannot be imported into an older one.
- Moving a project between instances keeps all its content; people the target does not know survive
  only as names.

## Alternatives considered

- **Extending project copy**: copy re-creates rows through the domain code and re-anchors by quote; it
  is right for a copy that starts fresh, but would need the same walk for every kind of row a full
  export carries, written twice (copy + import). The generic table walk carries everything exactly,
  including history, and keeps working as the schema grows.
- **`pg_dump` of the project's rows**: no per-project dump exists, ids would collide on the same
  instance, and the file would be bound to the exact schema.
- **Re-analysing every paper on import**: item keys may change and evidence would follow by quote,
  some of it lost; the decision keeps the analysis and re-embeds only.
