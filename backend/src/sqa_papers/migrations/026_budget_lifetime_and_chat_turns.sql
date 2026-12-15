-- ADR 3 §8 and §12 (Chat).
--
-- Lifetime excerpt budget: an agent token's user gets at most 25 % of a confidential paper's text over
-- all time (access/budget.py LIFETIME_SHARE), summed from audit_log since the newest reset of that user
-- and paper. Only the owner of a project holding the paper resets it; every reset is kept here (who,
-- for whom, how much had been used) and written to audit_log as well.
CREATE TABLE excerpt_budget_resets (
    id         bigserial PRIMARY KEY,
    at         timestamptz NOT NULL DEFAULT now(),
    project_id uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    paper_id   uuid NOT NULL,
    user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reset_by   uuid REFERENCES users(id) ON DELETE SET NULL,
    used_chars integer NOT NULL DEFAULT 0
);
CREATE INDEX excerpt_budget_resets_idx ON excerpt_budget_resets (user_id, paper_id, at DESC);
CREATE INDEX IF NOT EXISTS audit_log_user_paper_idx ON audit_log (user_id, paper_id, at)
    WHERE paper_id IS NOT NULL;

-- Rate events: a DB-backed sliding window shared by every backend process (sqa_papers/rate_limits.py).
-- One row per admitted action; the check and the insert run under an advisory lock on the key.
CREATE TABLE rate_events (
    id  bigserial PRIMARY KEY,
    key text NOT NULL,
    at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX rate_events_key_at_idx ON rate_events (key, at);
