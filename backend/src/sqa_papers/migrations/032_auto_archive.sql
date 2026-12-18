-- Automatic archiving, per project, the owner opts in (docs/develop/data-model.md, "Automatic
-- archiving"). NULL days = off, the default for every project, existing ones included. The worker
-- archives a project once it was quiet for that many days, counted from the later of its last
-- activity (projects/auto_archive.py, LAST_ACTIVITY_SQL) and the baseline: the last time the setting
-- changed or the project was restored, so a restored project is not archived again at the next run.
ALTER TABLE projects
    ADD COLUMN auto_archive_days     int CHECK (auto_archive_days BETWEEN 14 AND 3650),
    ADD COLUMN auto_archive_baseline timestamptz,
    ADD COLUMN auto_archived_at      timestamptz;  -- set by the worker, cleared by any manual (un)archive
