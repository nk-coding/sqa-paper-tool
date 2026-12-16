-- Anchors keep what they were first placed on (docs/develop/anchors.md, "What an anchor was first placed on").
--
-- `quote` follows the passage: every good resolve refreshes it, so after edits it no longer says what a
-- comment or claim was written about. `original_quote` and `original_path` are set once when the anchor is
-- made and never change (not even on re-attach); `created_at` finds the git snapshot of that moment.
ALTER TABLE anchors
    ADD COLUMN original_quote text,
    ADD COLUMN original_path  text,
    ADD COLUMN created_at     timestamptz;

-- Existing anchors: the best we still know is their current quote and file, and the time their comment
-- thread, claim, suggestion or written statement was made.
UPDATE anchors a SET original_quote = a.quote,
                     original_path = (SELECT f.path FROM project_files f WHERE f.id = a.file_id),
                     created_at = coalesce(
                         (SELECT min(t.created_at) FROM comment_threads t WHERE t.anchor_id = a.id),
                         (SELECT min(c.created_at) FROM claims c WHERE c.anchor_id = a.id),
                         (SELECT min(s.created_at) FROM suggestions s WHERE s.anchor_id = a.id),
                         (SELECT min(w.created_at) FROM written_statements w WHERE w.anchor_id = a.id),
                         a.updated_at);

ALTER TABLE anchors
    ALTER COLUMN original_quote SET NOT NULL,
    ALTER COLUMN created_at SET DEFAULT now(),
    ALTER COLUMN created_at SET NOT NULL;

-- Whoever inserts an anchor, its origin is the text and file it starts on.
CREATE OR REPLACE FUNCTION anchors_set_origin() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.original_quote := coalesce(NEW.original_quote, NEW.quote);
    IF NEW.original_path IS NULL AND NEW.file_id IS NOT NULL THEN
        NEW.original_path := (SELECT path FROM project_files WHERE id = NEW.file_id);
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER anchors_set_origin BEFORE INSERT ON anchors
    FOR EACH ROW EXECUTE FUNCTION anchors_set_origin();

-- …and never changes afterwards.
CREATE OR REPLACE FUNCTION anchors_keep_origin() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.original_quote := OLD.original_quote;
    NEW.original_path := OLD.original_path;
    NEW.created_at := OLD.created_at;
    RETURN NEW;
END $$;

CREATE TRIGGER anchors_keep_origin BEFORE UPDATE ON anchors
    FOR EACH ROW EXECUTE FUNCTION anchors_keep_origin();
