-- Notifications, phase 2: channels and debounced delivery (ADR 6 §5, §6; docs/develop/notifications.md).
-- A person's external channels (mail, Rocket.Chat) with their verified address and cadence, and every
-- message the worker sends or will send. The API never sends: it queues rows here for the worker.
CREATE TABLE notify_channels (
    user_id          uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel          text NOT NULL CHECK (channel IN ('mail', 'rocketchat')),
    address          text NOT NULL DEFAULT '',
    -- mail: typed by the person (confirmed by a link) instead of following the directory e-mail
    own_address      boolean NOT NULL DEFAULT false,
    verified_at      timestamptz,
    -- notifications from here on go out (set whenever the channel becomes verified)
    active_since     timestamptz,
    cadence          text NOT NULL DEFAULT 'soon' CHECK (cadence IN ('soon', 'hourly', 'daily', 'off')),
    daily_hour       integer NOT NULL DEFAULT 8 CHECK (daily_hour BETWEEN 0 AND 23),
    timezone         text NOT NULL DEFAULT 'Europe/Berlin',
    language         text NOT NULL DEFAULT 'de' CHECK (language IN ('de', 'en')),
    -- the pending confirmation: link token (mail) or 6-digit code (Rocket.Chat), stored hashed
    code_hash        text,
    code_expires_at  timestamptz,
    code_attempts    integer NOT NULL DEFAULT 0,
    -- bundles that failed in a row; at 5 the channel pauses until the person saves it again
    failures         integer NOT NULL DEFAULT 0,
    paused_at        timestamptz,
    pause_reason     text,
    PRIMARY KEY (user_id, channel)
);

CREATE TABLE notification_deliveries (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id           uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel           text NOT NULL CHECK (channel IN ('mail', 'rocketchat')),
    kind              text NOT NULL CHECK (kind IN ('bundle', 'confirm')),
    project_id        uuid REFERENCES projects(id) ON DELETE CASCADE,   -- a 'soon' bundle's project
    notification_ids  uuid[] NOT NULL DEFAULT '{}',
    address           text NOT NULL,
    -- a confirmation's link token or code until it is sent (cleared then; only its hash stays)
    secret            text,
    status            text NOT NULL DEFAULT 'pending'
                          CHECK (status IN ('pending', 'sent', 'failed', 'skipped')),
    attempts          integer NOT NULL DEFAULT 0,
    next_attempt_at   timestamptz NOT NULL DEFAULT now(),
    error             text,
    created_at        timestamptz NOT NULL DEFAULT now(),
    sent_at           timestamptz
);
CREATE INDEX notification_deliveries_due ON notification_deliveries (next_attempt_at) WHERE status = 'pending';
CREATE INDEX notification_deliveries_user ON notification_deliveries (user_id, channel, created_at);
CREATE INDEX notification_deliveries_ids ON notification_deliveries USING gin (notification_ids);

-- Every account with a directory e-mail starts with a verified mail channel on the default cadence
-- (ADR 6 decision 9); it only sends once the server enables mail.
INSERT INTO notify_channels (user_id, channel, address, verified_at, active_since)
SELECT id, 'mail', email, now(), now() FROM users WHERE coalesce(trim(email), '') <> '';
