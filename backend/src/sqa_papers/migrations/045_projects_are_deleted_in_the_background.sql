-- A deleted project disappears at once and the worker removes its rows afterwards (projects/deletion.py,
-- docs/develop/data-model.md, "Deleting a project"). Set = gone for everyone; never cleared.
ALTER TABLE projects ADD COLUMN deleted_at timestamptz;
CREATE INDEX projects_deleted_idx ON projects (deleted_at) WHERE deleted_at IS NOT NULL;
