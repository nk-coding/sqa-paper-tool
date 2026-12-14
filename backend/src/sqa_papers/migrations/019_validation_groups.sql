-- Validation groups (ADR 2, docs/develop/claim-verification.md#validation-groups): claims join named,
-- ordered groups of a project (an RQ, the threats to validity, the numbers of the evaluation). A group
-- has progress counts (derived), a person's sign-off and an exportable validation report.
--
-- The sign-off stores the group fingerprint of that moment: sha256 over the sorted lines
-- `<claim id> <claim fingerprint> <claim status>` of its members. A different current fingerprint
-- (membership, a sentence, evidence or a review changed) makes the sign-off `changed` — derived on
-- every read, never stored. Only people with the editor role sign off; agents never do.
CREATE TABLE validation_groups (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id          uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name                text NOT NULL,
    description         text NOT NULL DEFAULT '',
    position            integer NOT NULL,
    signoff_state       text NOT NULL DEFAULT 'none' CHECK (signoff_state IN ('none', 'signed')),
    signoff_fingerprint text,
    signoff_note        text NOT NULL DEFAULT '',
    signed_by           uuid REFERENCES users(id) ON DELETE SET NULL,
    signed_at           timestamptz,
    created_by          uuid REFERENCES users(id) ON DELETE SET NULL,
    created_via         text NOT NULL
                        CHECK (created_via IN ('user', 'guest', 'token', 'agent', 'checker', 'git')),
    created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX validation_groups_name ON validation_groups (project_id, lower(name));
CREATE INDEX validation_groups_project ON validation_groups (project_id, position);

-- Every sign-off and revoke, with the members the fingerprint covered ([{claim, fingerprint, status}]).
CREATE TABLE validation_group_log (
    id          bigserial PRIMARY KEY,
    group_id    uuid NOT NULL REFERENCES validation_groups(id) ON DELETE CASCADE,
    state       text NOT NULL,
    note        text NOT NULL DEFAULT '',
    fingerprint text,
    members     jsonb NOT NULL,
    user_id     uuid REFERENCES users(id) ON DELETE SET NULL,
    at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX validation_group_log_group ON validation_group_log (group_id, at);

-- At most one group per claim; NULL = ungrouped. Deleting a group leaves its claims ungrouped.
ALTER TABLE claims ADD COLUMN group_id uuid REFERENCES validation_groups(id) ON DELETE SET NULL;
CREATE INDEX claims_group ON claims (group_id) WHERE group_id IS NOT NULL;

-- What a review saw (the evidence keys its fingerprint covered): for the report and the "changed" diff.
ALTER TABLE claim_review_log ADD COLUMN IF NOT EXISTS evidence jsonb;
