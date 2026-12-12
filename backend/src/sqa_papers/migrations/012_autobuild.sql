-- Automatic builds on the server and compile targets (docs/develop/compile.md, "Automatic builds",
-- "Compile targets").
--
-- Every change of a project's compilable sources (live text, file create/upload/move/delete,
-- main file or engine) sets `sources_changed_at = now()` and, if unset, `autobuild_since = now()`.
-- The worker's auto-builder claims projects whose sources have been quiet for a few seconds (or
-- whose oldest unbuilt change waits longer than the maximum delay), clears `autobuild_since` and
-- compiles the project's main file plus every active compile target through the regular build
-- service. Existing projects start without a pending build; the first open of a stale one
-- requests it.
--
-- `project_build_targets` holds the root documents that were compiled or viewed (`requested_at`;
-- active for 24 h) and, per target, the claim time of the last automatic build that settled its
-- sources (`settled_at`: a success/failed/timeout build, reused or new, or a refusal such as a
-- missing file), so opening a project does not ask again for sources already settled.

ALTER TABLE projects ADD COLUMN sources_changed_at timestamptz;
ALTER TABLE projects ADD COLUMN autobuild_since timestamptz;
UPDATE projects SET sources_changed_at = updated_at;
CREATE INDEX projects_autobuild_pending ON projects (autobuild_since) WHERE autobuild_since IS NOT NULL;

CREATE TABLE project_build_targets (
    project_id   uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    main_path    text NOT NULL,
    requested_at timestamptz NOT NULL DEFAULT now(),
    settled_at   timestamptz,
    PRIMARY KEY (project_id, main_path)
);
CREATE INDEX project_builds_target ON project_builds (project_id, main_path, number DESC);
