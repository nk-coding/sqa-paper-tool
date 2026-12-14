-- Comment links (docs/guide/writing-sharing.md): share links may also carry the commenter role, so
-- guests can comment (like commenter members) without editing. 005 created the column with an
-- inline CHECK of viewer/editor, named project_share_links_role_check by Postgres.
ALTER TABLE project_share_links DROP CONSTRAINT IF EXISTS project_share_links_role_check;
ALTER TABLE project_share_links ADD CONSTRAINT project_share_links_role_check
    CHECK (role IN ('viewer', 'commenter', 'editor'));
