-- Writing (stream F): the project-chat turn that proposed a suggestion, so the Review panel can
-- offer "accept all from this turn". NULL for suggestions made by users in suggest mode.
ALTER TABLE suggestions ADD COLUMN IF NOT EXISTS turn_id uuid REFERENCES chat_turns(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS suggestions_turn_idx ON suggestions (turn_id) WHERE turn_id IS NOT NULL;
