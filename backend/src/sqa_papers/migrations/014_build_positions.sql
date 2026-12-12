-- Exact PDF positions per build (docs/develop/compile.md, "Position builds").
--
-- After a build with a PDF the worker compiles the same source snapshot once more with invisible
-- position markers (a "shadow" build) and, when the shadow PDF's layout equals the real one, stores
-- where every marked claim/comment/suggestion and every source line starts and ends on the page.
--
-- `positions_status`: NULL (no PDF, or built before this feature) | pending (queued) | running |
-- ready (`positions_sha256` = blob of the JSON positions) | unavailable (`positions_reason` says
-- why: switched off, sources changed, superseded, layout differs, compile failed, …).
-- `positions_at`: when the status last changed; a pending build is not tried again before a short
-- delay after it (debounce, retry after a busy compiler).

ALTER TABLE project_builds ADD COLUMN positions_status text
    CHECK (positions_status IN ('pending', 'running', 'ready', 'unavailable'));
ALTER TABLE project_builds ADD COLUMN positions_reason text;
ALTER TABLE project_builds ADD COLUMN positions_sha256 text;
ALTER TABLE project_builds ADD COLUMN positions_at timestamptz;
CREATE INDEX project_builds_positions_queue ON project_builds (positions_at)
    WHERE positions_status IN ('pending', 'running');
