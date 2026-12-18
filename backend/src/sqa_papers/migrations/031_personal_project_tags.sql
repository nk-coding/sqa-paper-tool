-- Personal project tags (docs/develop/data-model.md, "Personal project tags"): each user organises
-- their own project list; nobody else ever sees a user's tags. A tag has a name (unique per user,
-- case ignored) and a colour from a fixed palette (frontend lib/projectTags.ts, TAG_COLOURS).
CREATE TABLE project_tags (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name        text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 40),
    colour      text NOT NULL CHECK (colour IN ('grey', 'blue', 'green', 'amber', 'red', 'violet')),
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX project_tags_user_name ON project_tags (user_id, lower(name));

CREATE TABLE project_tag_links (
    tag_id      uuid NOT NULL REFERENCES project_tags(id) ON DELETE CASCADE,
    project_id  uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    PRIMARY KEY (tag_id, project_id)
);
CREATE INDEX project_tag_links_project ON project_tag_links (project_id);

-- A user tags only projects they are a member of: when the membership ends (removed, project
-- deleted, account deleted) their links on that project go with it, whatever path deleted the row.
CREATE FUNCTION sqa_drop_tag_links_of_former_member() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM project_tag_links l USING project_tags t
     WHERE l.tag_id = t.id AND t.user_id = OLD.user_id AND l.project_id = OLD.project_id;
    RETURN OLD;
END $$;

CREATE TRIGGER project_members_drop_tag_links AFTER DELETE ON project_members
    FOR EACH ROW EXECUTE FUNCTION sqa_drop_tag_links_of_former_member();
