-- ADR 3 §4 (docs/develop/auth.md "Share links"): every share link expires, after at most 30 days
-- (projects.share.LINK_DAYS), and can be renewed. Links without an expiry get created_at + 30 days or
-- now + 30 days, whichever is later; links valid for longer than that are cut to now + 30 days.
-- The column default is a safety net for direct inserts; the API always sets the date itself.
UPDATE project_share_links SET expires_at = greatest(created_at, now()) + interval '30 days'
    WHERE expires_at IS NULL;
UPDATE project_share_links SET expires_at = now() + interval '30 days'
    WHERE expires_at > now() + interval '30 days';
ALTER TABLE project_share_links ALTER COLUMN expires_at SET DEFAULT now() + interval '30 days';
ALTER TABLE project_share_links ALTER COLUMN expires_at SET NOT NULL;
-- Removing or demoting a member revokes the links they created.
CREATE INDEX IF NOT EXISTS project_share_links_creator_idx ON project_share_links (project_id, created_by);

-- ADR 3 §10: hourly allowances shared by all API processes (sqa_papers.hourly_limits): one row per
-- counted action; bucket = what is counted, subject = whose allowance (share link id or user id).
CREATE TABLE IF NOT EXISTS usage_events (
    id      bigserial PRIMARY KEY,
    bucket  text NOT NULL,
    subject text NOT NULL,
    at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS usage_events_lookup_idx ON usage_events (bucket, subject, at);
