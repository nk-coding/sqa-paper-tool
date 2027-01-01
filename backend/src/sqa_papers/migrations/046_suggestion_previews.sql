-- PDF previews "as if every pending suggestion had been accepted" (builds/preview.py,
-- docs/develop/track-changes.md "Preview PDF"). Kept apart from project_builds on purpose: nothing that
-- reads a project's builds (latest PDF, downloads, agents, citation labels) can pick one up.
--
-- `key`: what the preview was made from (sources with the changes applied, and which changes).
-- `detail`: {changes, anchors, texts, diagnostics} for the browser. `positions`: {status, reason?, items},
-- where the changes sit on the pages; NULL until first asked for.
CREATE TABLE suggestion_previews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    main_path text NOT NULL,
    key text NOT NULL,
    status text NOT NULL DEFAULT 'running'
        CHECK (status IN ('running', 'success', 'failed', 'error', 'timeout')),
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    pdf_sha256 text,
    synctex_sha256 text,
    detail jsonb NOT NULL DEFAULT '{}'::jsonb,
    positions jsonb
);
CREATE INDEX suggestion_previews_target ON suggestion_previews (project_id, main_path, started_at DESC);
