-- Verifying claims (docs/develop/claim-verification.md): a person checks each link between a
-- sentence of the manuscript and its evidence; an internal checker judges every link first.
--
-- Human review, per claim (shared by the project): `review_state` with note, who and when, and the
-- fingerprint of what was reviewed (normalised sentence text + evidence item keys). When the
-- current fingerprint differs, the claim counts as "changed since verified/rejected" (derived,
-- never stored). Only people set it (agents read it); `claim_review_log` keeps every decision.
ALTER TABLE claims
    ADD COLUMN review_state       text NOT NULL DEFAULT 'unverified'
                                  CHECK (review_state IN ('unverified', 'verified', 'rejected')),
    ADD COLUMN review_note        text NOT NULL DEFAULT '',
    ADD COLUMN reviewed_by        uuid REFERENCES users(id) ON DELETE SET NULL,
    ADD COLUMN reviewed_at        timestamptz,
    ADD COLUMN review_fingerprint text,
    -- The checker's last judgement of the link: {verdict: supports|partly|does_not_support|
    -- cannot_judge, rationale, decisive: {address, page, rects, ...}, items: [...], added: [...]}
    -- and the fingerprint it judged (a different current fingerprint = the check is due again).
    ADD COLUMN check_result       jsonb,
    ADD COLUMN check_fingerprint  text,
    ADD COLUMN checked_at         timestamptz,
    -- Who made the link: a person, a share-link guest, an agent token, the project chat agent,
    -- the checker (internal agent) or a git push.
    ADD COLUMN created_via        text NOT NULL DEFAULT 'user'
                                  CHECK (created_via IN ('user', 'guest', 'token', 'agent', 'checker', 'git'));

ALTER TABLE claim_evidence
    ADD COLUMN added_via text NOT NULL DEFAULT 'user'
                         CHECK (added_via IN ('user', 'guest', 'token', 'agent', 'checker', 'git'));

CREATE TABLE claim_review_log (
    id          bigserial PRIMARY KEY,
    claim_id    uuid NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    state       text NOT NULL,
    note        text NOT NULL DEFAULT '',
    fingerprint text,
    user_id     uuid REFERENCES users(id) ON DELETE SET NULL,
    at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX claim_review_log_claim ON claim_review_log (claim_id, at);

-- Checks run debounced: the worker's sweeper takes projects whose claims or text changed
-- (`claims_changed_at` / `updated_at`) after the last sweep (`claims_checked_at`) and quiet since.
ALTER TABLE projects
    ADD COLUMN claims_changed_at timestamptz,
    ADD COLUMN claims_checked_at timestamptz;

-- Sentences an agent wrote (token edits, accepted suggestions of the project chat). The checker
-- classifies each: a statement about the literature (`literature`) or not (`other`). A literature
-- statement no claim with evidence covers is shown as an "unsupported statement" until it is
-- linked or a person dismisses it.
CREATE TABLE written_statements (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id   uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    anchor_id    uuid NOT NULL REFERENCES anchors(id) ON DELETE CASCADE,
    written_via  text NOT NULL CHECK (written_via IN ('token', 'agent')),
    token_id     uuid REFERENCES api_tokens(id) ON DELETE SET NULL,
    user_id      uuid REFERENCES users(id) ON DELETE SET NULL,
    state        text NOT NULL DEFAULT 'pending'
                 CHECK (state IN ('pending', 'literature', 'other', 'dismissed')),
    reason       text NOT NULL DEFAULT '',
    created_at   timestamptz NOT NULL DEFAULT now(),
    checked_at   timestamptz,
    dismissed_by uuid REFERENCES users(id) ON DELETE SET NULL,
    dismissed_at timestamptz
);
CREATE INDEX written_statements_project ON written_statements (project_id, state);

-- Evidence the project chat agent links to the sentences of a suggestion ([{sentence, address}]);
-- linked as claims when the suggestion is accepted.
ALTER TABLE suggestions ADD COLUMN evidence jsonb NOT NULL DEFAULT '[]';
