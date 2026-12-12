-- Builds: the source key (SHA-256 over engine, main file and the source manifest) gets its own
-- column instead of the hidden ``counts._sources`` entry; existing values move over.
ALTER TABLE project_builds ADD COLUMN IF NOT EXISTS source_sha256 text;
UPDATE project_builds
   SET source_sha256 = coalesce(source_sha256, counts->>'_sources'),
       counts = counts - '_sources'
 WHERE counts ? '_sources';

-- Project presence: one row per live document websocket (any API process). ``key`` is an opaque
-- per-connection id (never a user id); rows expire without a heartbeat. Ephemeral, so unlogged.
CREATE UNLOGGED TABLE IF NOT EXISTS project_presence (
    key         text PRIMARY KEY,
    project_id  uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    file_id     uuid REFERENCES project_files(id) ON DELETE SET NULL,
    name        text NOT NULL,
    color       text,
    seen_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS project_presence_project_idx ON project_presence (project_id);
