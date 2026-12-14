-- Project sources (ADR 2, docs/develop/claim-verification.md "Sources"): evidence beyond papers.
--
-- A source (code, data, web link, note, image, HTML artefact) belongs to one project and is stored as
-- immutable, content-hashed versions (bytes in the blob store, `sha256`). Evidence cites a span of
-- one version (`src:<key>@<sha12>#<selector>`) and follows the head version: an unchanged span moves
-- silently, a changed one makes the claim "changed", an unmappable one is `lost` (pinned to its
-- last version). Every new source starts open (decision 2026-12-14); only members mark one
-- confidential (agent tokens then get capped, budgeted excerpts; share-link guests nothing).
CREATE TABLE sources (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    key             text NOT NULL,                  -- address id, never reused (removed ones stay reserved)
    kind            text NOT NULL CHECK (kind IN ('code', 'data', 'web', 'note', 'image', 'html')),
    format          text NOT NULL,                  -- 'python', 'csv', 'markdown', ...
    name            text NOT NULL,                  -- file name, page title, note title
    origin          text NOT NULL CHECK (origin IN ('upload', 'project_file', 'url', 'artefact', 'note')),
    project_file_id uuid REFERENCES project_files(id) ON DELETE SET NULL,
    url             text,                           -- web: as entered (<= 2048 chars)
    confidential    boolean NOT NULL DEFAULT false,
    settings        jsonb NOT NULL DEFAULT '{}',    -- csv: delimiter, header, row_key
    head_version_id uuid,                           -- FK below
    created_by      uuid REFERENCES users(id) ON DELETE SET NULL,
    created_via     text NOT NULL CHECK (created_via IN ('user', 'guest', 'token', 'agent', 'checker', 'git')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    removed_at      timestamptz,                    -- hidden; key reserved; cited versions kept
    UNIQUE (project_id, key)
);
CREATE INDEX sources_project_file ON sources (project_file_id) WHERE project_file_id IS NOT NULL;

CREATE TABLE source_versions (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id   uuid NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    seq         integer NOT NULL,
    sha256      text NOT NULL,                      -- of the bytes; the address version = first 12 hex
    size        bigint NOT NULL,
    mime        text NOT NULL,
    text_layer  jsonb,                              -- web/note/html units; NULL where the bytes are the text
    meta        jsonb NOT NULL DEFAULT '{}',        -- line count, web fetch facts, image size, data shape
    created_by  uuid REFERENCES users(id) ON DELETE SET NULL,
    created_via text NOT NULL,                      -- user | guest | token | agent | git | system (snapshots)
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_id, seq),
    UNIQUE (source_id, sha256)
);
ALTER TABLE sources ADD CONSTRAINT sources_head_version_fk
    FOREIGN KEY (head_version_id) REFERENCES source_versions(id);

-- VLM output, separate from the text layer (invariant): one row per region and model (ADR 2, S3).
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
    version_id      uuid NOT NULL REFERENCES source_versions(id) ON DELETE CASCADE,
    span_sha256     text,                            -- normalised cited content at version_id
    state           text NOT NULL DEFAULT 'current' CHECK (state IN ('current', 'lost')),
    prev_version_id uuid REFERENCES source_versions(id) ON DELETE SET NULL,
    prev_selector   text,
    note            text NOT NULL DEFAULT '',
    added_by        uuid REFERENCES users(id) ON DELETE SET NULL,
    added_via       text NOT NULL DEFAULT 'user'
                    CHECK (added_via IN ('user', 'guest', 'token', 'agent', 'checker', 'git')),
    added_at        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (claim_id, source_id, selector)
);
CREATE INDEX claim_source_evidence_source ON claim_source_evidence (source_id);

-- Agent calls that return source content name the source: the per-user per-source 24 h budget of
-- confidential sources is summed from these rows (like papers from paper_id).
ALTER TABLE audit_log ADD COLUMN source_id uuid;
CREATE INDEX audit_log_source_budget_idx ON audit_log (user_id, source_id, at) WHERE source_id IS NOT NULL;
