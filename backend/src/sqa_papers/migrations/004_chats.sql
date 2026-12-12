-- Built-in research chat (M4): chats, their LLM message history, turns (UI timeline),
-- the citation registry, and reports. Stream G.

CREATE TABLE IF NOT EXISTS chats (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id      uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title         text NOT NULL DEFAULT '',
    collection_id uuid NULL REFERENCES collections(id) ON DELETE SET NULL,
    paper_ids     uuid[] NOT NULL DEFAULT '{}',
    lang          text NOT NULL DEFAULT 'en',
    model         text NULL,
    pending       jsonb NULL,               -- open ask_user {id, question, options, questions}
    shared        boolean NOT NULL DEFAULT false,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS chats_owner_idx ON chats (owner_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS chats_collection_idx ON chats (collection_id);

-- One row per user turn: what the UI redraws (question, answer, steps, verification).
CREATE TABLE IF NOT EXISTS chat_turns (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    chat_id      uuid NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    seq          int NOT NULL,
    user_text    text NOT NULL,
    answer       text NOT NULL DEFAULT '',
    reasoning    text NOT NULL DEFAULT '',
    steps        jsonb NOT NULL DEFAULT '[]',   -- tool / subagent / ask_user / report steps
    verification jsonb NULL,                    -- {claims: [{sentence, sources, verdict, reason}]}
    status       text NOT NULL DEFAULT 'running'
                 CHECK (status IN ('running', 'done', 'cancelled', 'error', 'waiting')),
    error        text NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    finished_at  timestamptz NULL,
    UNIQUE (chat_id, seq)
);

-- Full LLM history (LangChain message dicts), the agent's state between turns.
CREATE TABLE IF NOT EXISTS chat_messages (
    id         bigserial PRIMARY KEY,
    chat_id    uuid NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    turn_id    uuid NULL REFERENCES chat_turns(id) ON DELETE CASCADE,
    seq        int NOT NULL,
    message    jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (chat_id, seq)
);

-- Citation registry: stable [Source n] numbers per chat.
CREATE TABLE IF NOT EXISTS chat_sources (
    chat_id  uuid NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    no       int NOT NULL,
    address  text NOT NULL,                 -- '<paper ref>#<item key>'
    paper_id uuid NULL,
    item_key text NULL,
    data     jsonb NOT NULL,                -- {ref, title, kind, label, page, quote, locator, matches}
    PRIMARY KEY (chat_id, no)
);

CREATE TABLE IF NOT EXISTS reports (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id      uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    chat_id       uuid NULL REFERENCES chats(id) ON DELETE SET NULL,
    collection_id uuid NULL REFERENCES collections(id) ON DELETE SET NULL,
    title         text NOT NULL,
    markdown      text NOT NULL DEFAULT '',
    sources       jsonb NOT NULL DEFAULT '[]',  -- registry entries cited by the markdown
    shared_with   uuid[] NOT NULL DEFAULT '{}',
    shared_all    boolean NOT NULL DEFAULT false,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS reports_owner_idx ON reports (owner_id, updated_at DESC);
