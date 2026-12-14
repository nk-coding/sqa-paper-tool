-- Track changes (docs/develop/track-changes.md): typing in the editor while "Track changes" is on
-- does not change the live text; each contiguous edit is a pending suggestion of its author that
-- grows while they type and waits for an editor to accept it.
--
-- `tracked`: made by typing in track-changes mode (the editor coalesces keystrokes into it), not by
-- the "Suggest edit" form or an agent's propose_edit. Only display and grouping differ; accept,
-- reject and stale detection are the same for every suggestion.
-- `updated_at`: the last revision by its author (NULL: never revised since it was made).
ALTER TABLE suggestions ADD COLUMN IF NOT EXISTS tracked boolean NOT NULL DEFAULT false;
ALTER TABLE suggestions ADD COLUMN IF NOT EXISTS updated_at timestamptz;
-- The author's own pending changes (revise, withdraw, "accept all of <author>").
CREATE INDEX IF NOT EXISTS suggestions_author_pending_idx ON suggestions (project_id, created_by)
    WHERE status = 'pending';
