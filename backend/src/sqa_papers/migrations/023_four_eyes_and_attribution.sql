-- ADR 3 §5 (four-eyes, docs/develop/claim-verification.md#four-eyes) and §9 (attribution).
--
-- The project's review rule. Existing projects keep `relaxed` (nothing changes until the owner
-- chooses); projects created from now on start with `non_author_signoff`: the column is added with the
-- old behaviour as default (filling every existing row), then the default moves on.
ALTER TABLE projects
    ADD COLUMN review_rule text NOT NULL DEFAULT 'relaxed'
                           CHECK (review_rule IN ('relaxed', 'non_author_signoff', 'strict'));
ALTER TABLE projects ALTER COLUMN review_rule SET DEFAULT 'non_author_signoff';

-- Server-side attribution of a claim: the author is `created_by`; the last editor is the person whose
-- change of the claim (evidence, kind, cite keys, note, passage) was the last one, with the sha256 of
-- the passage as it was then. When the passage differs now, everyone who wrote to its file since
-- counts as a last editor too (`file_editors` below keeps them across compaction).
ALTER TABLE claims
    ADD COLUMN last_edited_by  uuid REFERENCES users(id) ON DELETE SET NULL,
    ADD COLUMN last_edited_via text,
    ADD COLUMN last_edited_at  timestamptz,
    ADD COLUMN edited_quote    text,
    -- The review as decided: by the claim's author or a last editor (self-verified), under which rule.
    ADD COLUMN review_self     boolean NOT NULL DEFAULT false,
    ADD COLUMN review_rule     text;
UPDATE claims SET last_edited_by = created_by, last_edited_via = created_via, last_edited_at = created_at;

ALTER TABLE claim_review_log
    ADD COLUMN self_review boolean NOT NULL DEFAULT false,
    ADD COLUMN review_rule text;

ALTER TABLE validation_groups
    ADD COLUMN signoff_self boolean NOT NULL DEFAULT false,
    ADD COLUMN signoff_rule text;

ALTER TABLE validation_group_log
    ADD COLUMN self_signoff boolean NOT NULL DEFAULT false,
    ADD COLUMN review_rule  text;

-- Who wrote to a text file, aggregated when its update log is compacted (ydocs.store.compact): the
-- per-update attribution in `ydoc_updates` is deleted then.
CREATE TABLE file_editors (
    file_id  uuid NOT NULL REFERENCES project_files(id) ON DELETE CASCADE,
    user_id  uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    last_at  timestamptz NOT NULL,
    PRIMARY KEY (file_id, user_id)
);
INSERT INTO file_editors (file_id, user_id, last_at)
    SELECT file_id, user_id, max(at) FROM ydoc_updates WHERE user_id IS NOT NULL GROUP BY file_id, user_id;

-- §9: the token or share link a comment, suggestion, decision or resolution came through.
ALTER TABLE comments ADD COLUMN token_id uuid REFERENCES api_tokens(id) ON DELETE SET NULL;
ALTER TABLE comment_threads
    ADD COLUMN token_id               uuid REFERENCES api_tokens(id) ON DELETE SET NULL,
    ADD COLUMN share_link_id          uuid REFERENCES project_share_links(id) ON DELETE SET NULL,
    ADD COLUMN resolved_token_id      uuid REFERENCES api_tokens(id) ON DELETE SET NULL,
    ADD COLUMN resolved_share_link_id uuid REFERENCES project_share_links(id) ON DELETE SET NULL;
ALTER TABLE suggestions
    ADD COLUMN token_id              uuid REFERENCES api_tokens(id) ON DELETE SET NULL,
    ADD COLUMN share_link_id         uuid REFERENCES project_share_links(id) ON DELETE SET NULL,
    ADD COLUMN decided_token_id      uuid REFERENCES api_tokens(id) ON DELETE SET NULL,
    ADD COLUMN decided_share_link_id uuid REFERENCES project_share_links(id) ON DELETE SET NULL;

-- §9: the authenticated pusher of every pushed range (the git author of a pushed commit is whatever
-- the pusher wrote; the history shows it as unverified).
CREATE TABLE git_pushes (
    id            bigserial PRIMARY KEY,
    project_id    uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    old_sha       text,
    new_sha       text NOT NULL,
    user_id       uuid REFERENCES users(id) ON DELETE SET NULL,
    token_id      uuid REFERENCES api_tokens(id) ON DELETE SET NULL,
    share_link_id uuid REFERENCES project_share_links(id) ON DELETE SET NULL,
    at            timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX git_pushes_project ON git_pushes (project_id, id);
