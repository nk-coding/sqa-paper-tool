-- Members join by invitation (ADR 3 §11, docs/develop/auth.md): adding someone to a project creates
-- an invitation the invitee accepts or declines; only accepting inserts the project_members row, so a
-- pending invitee has no access at all. Existing memberships stay as they are (no migration).
-- Accept, decline and withdraw delete the row; one pending invitation per project and user.
CREATE TABLE IF NOT EXISTS project_invitations (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id  uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    invitee_id  uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role        text NOT NULL CHECK (role IN ('editor', 'commenter', 'viewer')),
    inviter_id  uuid REFERENCES users(id) ON DELETE SET NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, invitee_id)
);
CREATE INDEX IF NOT EXISTS project_invitations_invitee_idx ON project_invitations (invitee_id);
