-- "Needs evidence" marks replace the automatically recorded statements (decision 2026-12-20,
-- docs/develop/claim-verification.md "Needs-evidence marks"). Until now every sentence an agent wrote
-- was recorded and classified, and the literature ones without evidence were listed in Verify as
-- unsupported statements. Now a passage is listed only when a person or an agent marks it explicitly,
-- with an optional note; removing a mark deletes it (and its anchor), never the text.
--
-- Every row so far was recorded automatically (dismissed ones included): they go, with their anchors.

DELETE FROM anchors WHERE id IN (SELECT anchor_id FROM written_statements);
DELETE FROM written_statements;

DROP INDEX IF EXISTS written_statements_project;

ALTER TABLE written_statements
    DROP COLUMN state,
    DROP COLUMN reason,
    DROP COLUMN checked_at,
    DROP COLUMN dismissed_by,
    DROP COLUMN dismissed_at,
    ADD COLUMN note text NOT NULL DEFAULT '' CHECK (length(note) <= 2000);

-- Who set the mark: a member in the browser (`user`), an agent token (`token`, with `token_id`) or the
-- project chat agent (`agent`); `user_id` is the person (the token's or the chat's owner).
ALTER TABLE written_statements DROP CONSTRAINT written_statements_written_via_check;
ALTER TABLE written_statements
    ADD CONSTRAINT written_statements_written_via_check CHECK (written_via IN ('user', 'token', 'agent'));

CREATE INDEX written_statements_project ON written_statements (project_id);
