-- Verification binds to what was seen (ADR 3 §6, docs/develop/claim-verification.md).
--
-- Claims and validation groups are deleted softly: the row stays with who deleted it and when, so
-- its review log (`claim_review_log`) or sign-off log (`validation_group_log`) is kept; every reader
-- skips rows with `deleted_at`. A deleted group's claims are ungrouped by the application.
ALTER TABLE claims
    ADD COLUMN deleted_at timestamptz,
    ADD COLUMN deleted_by uuid REFERENCES users(id) ON DELETE SET NULL;
CREATE INDEX claims_live ON claims (project_id) WHERE deleted_at IS NULL;

ALTER TABLE validation_groups
    ADD COLUMN deleted_at timestamptz,
    ADD COLUMN deleted_by uuid REFERENCES users(id) ON DELETE SET NULL;

-- A deleted group's name is free again.
DROP INDEX validation_groups_name;
CREATE UNIQUE INDEX validation_groups_name ON validation_groups (project_id, lower(name))
    WHERE deleted_at IS NULL;

-- The fingerprints change formula (evidence keys carry the evidence file's sha256, the claim
-- fingerprint covers the enclosing sentence with comments, the group fingerprint its name and
-- description). The data step `022_verification_binds_to_what_was_seen.py` recomputes the stored
-- review, check and sign-off fingerprints that matched the old formula, so nothing shows "changed"
-- only because the formula did. Evidence that 020 moved to a clone is compared under the id of the
-- row it was split from (`paper_split_clones`, dropped by the data step).
