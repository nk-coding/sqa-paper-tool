-- Personal git tokens (ADR 13): one login per person for the git repositories of all their projects.
-- They share api_tokens with the agent tokens, so audit_log and git_pushes name them the same way, but
-- belong to no project and open nothing but /git/. Tokens from before projects (no project, revoked by
-- migration 009) stay kind 'agent' and stay rejected.
ALTER TABLE api_tokens ADD COLUMN kind text NOT NULL DEFAULT 'agent' CHECK (kind IN ('agent', 'git'));
ALTER TABLE api_tokens ADD CONSTRAINT api_tokens_git_is_personal
    CHECK (kind <> 'git' OR (project_id IS NULL AND scopes = ARRAY['git']::text[] AND expires_at IS NOT NULL));

-- Browser sign-in for git (auth/git_signin.py): an approved request waits here, a few minutes at most,
-- for the credential helper to exchange its code. Only the code's hash is stored; redeeming deletes it.
CREATE TABLE git_signin_codes (
    code_hash      text PRIMARY KEY,
    user_id        uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    redirect_uri   text NOT NULL,
    code_challenge text NOT NULL,
    expires_at     timestamptz NOT NULL
);
