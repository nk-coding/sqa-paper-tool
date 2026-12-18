-- Notifications, phase 1: the record and the in-app inbox (ADR 6 §1-§4, docs/develop/notifications.md).
-- Every review write records one event in its own transaction (notify/record.py) and fans it out at
-- once to the project members whose watch level wants it: one notification per recipient and event,
-- with the strongest reason. Only regular members (project_members rows) ever receive anything.
CREATE TABLE notification_events (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id     uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    kind           text NOT NULL CHECK (kind IN (
                       'comment.thread', 'comment.reply', 'comment.mention', 'comment.resolved',
                       'comment.reopened', 'suggestion.created', 'suggestion.accepted', 'suggestion.rejected',
                       'claim.created', 'claim.reviewed', 'group.signed_off', 'group.revoked',
                       'project.auto_archive_soon')),
    actor_user_id  uuid REFERENCES users(id) ON DELETE SET NULL,
    actor_label    text NOT NULL DEFAULT '',
    via            text NOT NULL CHECK (via IN ('user', 'token', 'guest', 'system')),
    target_type    text NOT NULL CHECK (target_type IN ('thread', 'suggestion', 'claim', 'group', 'project')),
    target_id      uuid NOT NULL,
    -- The comment an event is about: deleting the comment takes its notifications with it, so a deleted
    -- comment is neither shown in the inbox nor sent out.
    comment_id     uuid REFERENCES comments(id) ON DELETE CASCADE,
    file_id        uuid REFERENCES project_files(id) ON DELETE SET NULL,
    file_path      text,
    snippet        text,          -- the first ~140 characters, for the inbox
    body           text,          -- the review text for external messages (cut at 1,000 characters)
    detail         jsonb NOT NULL DEFAULT '{}',
    created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX notification_events_project ON notification_events (project_id, kind, created_at);

CREATE TABLE notifications (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id    uuid NOT NULL REFERENCES notification_events(id) ON DELETE CASCADE,
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id  uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    reason      text NOT NULL CHECK (reason IN ('mention', 'participant', 'watching', 'owner')),
    read_at     timestamptz,
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (event_id, user_id)
);
CREATE INDEX notifications_user ON notifications (user_id, created_at DESC);
CREATE INDEX notifications_unread ON notifications (user_id) WHERE read_at IS NULL;

-- @username mentions resolved against the project's members when the comment was saved. Rows only
-- grow: an edit notifies only people it newly mentions, never the same person twice.
CREATE TABLE comment_mentions (
    comment_id  uuid NOT NULL REFERENCES comments(id) ON DELETE CASCADE,
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (comment_id, user_id)
);

-- Each member's own watch level in the project; it lives on the membership and goes with it.
ALTER TABLE project_members
    ADD COLUMN notify_level text NOT NULL DEFAULT 'participating'
        CHECK (notify_level IN ('all', 'participating', 'mentions', 'off'));
