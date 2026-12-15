-- ADR 3 §3, §7 (docs/develop/data-model.md, "The confidential flag"): project copies and the confidential flag.
--
-- A paper or source that was confidential in the project a copy was made from stays confidential in
-- the copy and cannot be un-flagged there (`confidential_locked`); only the original's people decide.
-- A copy no longer carries reviews and sign-offs as current: it keeps who verified (or rejected,
-- or signed off) in the original and when (`review_original`, `signoff_original`:
-- {state, note, by: {id, username, display_name}, at, project_id}) and starts unverified / unsigned
-- until someone re-verifies in the copy.
--
-- Flips of the flag are written to `audit_log` (tool `confidential:paper` / `confidential:source`,
-- `detail.confidential` = the new value) and read back from there for the owner's project settings.
ALTER TABLE project_papers ADD COLUMN confidential_locked boolean NOT NULL DEFAULT false;
ALTER TABLE sources ADD COLUMN confidential_locked boolean NOT NULL DEFAULT false;
ALTER TABLE claims ADD COLUMN review_original jsonb;
ALTER TABLE validation_groups ADD COLUMN signoff_original jsonb;
CREATE INDEX audit_log_confidential_idx ON audit_log (project_id, at DESC) WHERE tool LIKE 'confidential:%';
