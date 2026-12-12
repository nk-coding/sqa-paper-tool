-- Writing projects (LaTeX editor): files, live documents (Yjs updates), builds, git state,
-- sharing, references, anchors, comments, claims, suggestions. See docs/WRITING.md.

CREATE TABLE IF NOT EXISTS projects (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug          text NOT NULL UNIQUE,              -- url + git name, e.g. 'attention-survey-3f2a'
    title         text NOT NULL,
    owner_id      uuid NOT NULL REFERENCES users(id),
    main_path     text NOT NULL DEFAULT 'main.tex',  -- root document (project-relative path)
    engine        text NOT NULL DEFAULT 'pdflatex' CHECK (engine IN ('pdflatex', 'xelatex', 'lualatex')),
    settings      jsonb NOT NULL DEFAULT '{}'::jsonb, -- {auto_compile, spell_lang, ...}
    archived      boolean NOT NULL DEFAULT false,
    -- git bridge state (owned by sqa_papers.gitrepo)
    git_head      text,                               -- commit sha of refs/heads/main
    git_synced_upto bigint NOT NULL DEFAULT 0,        -- max ydoc_updates.id contained in git_head
    dirty_at      timestamptz,                        -- first change after the last snapshot
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS projects_owner_idx ON projects (owner_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS project_members (
    project_id uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role       text NOT NULL CHECK (role IN ('owner', 'editor', 'commenter', 'viewer')),
    added_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (project_id, user_id)
);
CREATE INDEX IF NOT EXISTS project_members_user_idx ON project_members (user_id);

-- File tree. Text files keep their content as a Yjs document (ydoc_*); binaries are blobs.
CREATE TABLE IF NOT EXISTS project_files (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id  uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    path        text NOT NULL,                       -- 'sections/intro.tex', no leading slash
    kind        text NOT NULL CHECK (kind IN ('folder', 'text', 'binary')),
    sha256      text,                                -- binary: blob hash
    size        bigint,
    mime        text,
    generated   text,                                -- NULL or generator name ('sqa-refs'): read-only
    created_by  uuid REFERENCES users(id) ON DELETE SET NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, path)
);

-- Append-only Yjs update log per text file. Any process may append (CRDT updates commute);
-- after insert: NOTIFY ydoc, '<file_id>:<id>' so live rooms in every API process apply it.
CREATE TABLE IF NOT EXISTS ydoc_updates (
    id             bigserial PRIMARY KEY,
    file_id        uuid NOT NULL REFERENCES project_files(id) ON DELETE CASCADE,
    update         bytea NOT NULL,
    origin         text NOT NULL DEFAULT 'user' CHECK (origin IN ('user', 'guest', 'agent', 'token', 'git', 'system')),
    user_id        uuid REFERENCES users(id) ON DELETE SET NULL,
    token_id       uuid REFERENCES api_tokens(id) ON DELETE SET NULL,
    share_link_id  uuid,
    at             timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ydoc_updates_file_idx ON ydoc_updates (file_id, id);

-- Compacted state: merge of all updates with id <= upto_update_id.
CREATE TABLE IF NOT EXISTS ydoc_snapshots (
    file_id        uuid PRIMARY KEY REFERENCES project_files(id) ON DELETE CASCADE,
    state          bytea NOT NULL,
    upto_update_id bigint NOT NULL,
    updated_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS project_builds (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id     uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    number         integer NOT NULL,
    status         text NOT NULL CHECK (status IN ('running', 'success', 'failed', 'error', 'timeout')),
    engine         text NOT NULL,
    main_path      text NOT NULL,
    started_by     uuid REFERENCES users(id) ON DELETE SET NULL,
    started_at     timestamptz NOT NULL DEFAULT now(),
    finished_at    timestamptz,
    duration_ms    integer,
    pdf_sha256     text,                              -- blobs
    synctex_sha256 text,                              -- blobs (.synctex.gz, paths project-relative)
    log_sha256     text,                              -- blobs (main .log + .blg concatenated)
    diagnostics    jsonb NOT NULL DEFAULT '[]'::jsonb,
    counts         jsonb NOT NULL DEFAULT '{}'::jsonb, -- {errors, warnings, badboxes}
    UNIQUE (project_id, number)
);
CREATE INDEX IF NOT EXISTS project_builds_project_idx ON project_builds (project_id, number DESC);

-- Named versions (git tags on snapshot commits).
CREATE TABLE IF NOT EXISTS project_versions (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id  uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    commit_sha  text NOT NULL,
    label       text NOT NULL,
    created_by  uuid REFERENCES users(id) ON DELETE SET NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- External share links: token 'sqa_share_<prefix>_<secret>', stored hashed like api_tokens.
CREATE TABLE IF NOT EXISTS project_share_links (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id   uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    role         text NOT NULL CHECK (role IN ('viewer', 'editor')),
    prefix       text NOT NULL UNIQUE,
    secret_hash  text NOT NULL,
    label        text NOT NULL DEFAULT '',
    created_by   uuid REFERENCES users(id) ON DELETE SET NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    expires_at   timestamptz,
    revoked_at   timestamptz,
    last_used_at timestamptz
);
CREATE INDEX IF NOT EXISTS project_share_links_project_idx ON project_share_links (project_id);

-- References: linked collections + stable citation keys.
CREATE TABLE IF NOT EXISTS project_collections (
    project_id    uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    collection_id uuid NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    added_by      uuid REFERENCES users(id) ON DELETE SET NULL,
    added_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (project_id, collection_id)
);

-- key -> paper. source 'managed' = generated into sqa-refs.bib (key never changes once
-- assigned); 'user' = entry in a user .bib file matched to a library paper.
CREATE TABLE IF NOT EXISTS project_bib_keys (
    project_id  uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    key         text NOT NULL,
    paper_id    uuid REFERENCES papers(id) ON DELETE SET NULL,
    source      text NOT NULL CHECK (source IN ('managed', 'user')),
    bib_path    text,                                 -- user: which .bib file
    match       text,                                 -- user: 'doi' | 'arxiv' | 'title' | NULL (unmatched)
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (project_id, key)
);
CREATE INDEX IF NOT EXISTS project_bib_keys_paper_idx ON project_bib_keys (project_id, paper_id);

-- Edit-surviving text anchors (comments, claims, suggestions). Live position = Yjs sticky
-- indices (pycrdt StickyIndex / Yjs RelativePosition bytes); fallback = W3C TextQuote
-- (quote + prefix/suffix) + position hint, fuzzy re-anchored across the project.
CREATE TABLE IF NOT EXISTS anchors (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id  uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    file_id     uuid REFERENCES project_files(id) ON DELETE SET NULL,
    rel_start   bytea,
    rel_end     bytea,
    quote       text NOT NULL,
    prefix      text NOT NULL DEFAULT '',
    suffix      text NOT NULL DEFAULT '',
    pos_hint    integer,
    state       text NOT NULL DEFAULT 'ok' CHECK (state IN ('ok', 'fuzzy', 'orphaned')),
    confidence  real NOT NULL DEFAULT 1,
    updated_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS anchors_file_idx ON anchors (file_id);
CREATE INDEX IF NOT EXISTS anchors_project_idx ON anchors (project_id);

CREATE TABLE IF NOT EXISTS comment_threads (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id   uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    anchor_id    uuid NOT NULL REFERENCES anchors(id) ON DELETE CASCADE,
    created_by   uuid REFERENCES users(id) ON DELETE SET NULL,
    guest_name   text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    resolved_at  timestamptz,
    resolved_by  uuid REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS comment_threads_project_idx ON comment_threads (project_id, created_at);

CREATE TABLE IF NOT EXISTS comments (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    thread_id      uuid NOT NULL REFERENCES comment_threads(id) ON DELETE CASCADE,
    author_id      uuid REFERENCES users(id) ON DELETE SET NULL,
    share_link_id  uuid REFERENCES project_share_links(id) ON DELETE SET NULL,
    guest_name     text,
    body           text NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now(),
    edited_at      timestamptz
);
CREATE INDEX IF NOT EXISTS comments_thread_idx ON comments (thread_id, created_at);

-- Claims: a passage of the project linked to evidence in library papers.
-- kind 'citation' = anchored at a sentence containing \cite{...} (cite_keys set);
-- kind 'free' = any passage. Mirrored into the repo as .sqa/claims.json on every snapshot.
CREATE TABLE IF NOT EXISTS claims (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id  uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    anchor_id   uuid NOT NULL REFERENCES anchors(id) ON DELETE CASCADE,
    kind        text NOT NULL CHECK (kind IN ('citation', 'free')),
    cite_keys   text[] NOT NULL DEFAULT '{}',
    status      text NOT NULL DEFAULT 'unchecked'
                CHECK (status IN ('unchecked', 'supported', 'partial', 'unsupported', 'contradicted', 'error')),
    verdict     jsonb,                                -- last verification result
    note        text NOT NULL DEFAULT '',
    created_by  uuid REFERENCES users(id) ON DELETE SET NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    verified_at timestamptz
);
CREATE INDEX IF NOT EXISTS claims_project_idx ON claims (project_id);

CREATE TABLE IF NOT EXISTS claim_evidence (
    claim_id   uuid NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    paper_id   uuid NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    item_key   text NOT NULL,                         -- 's:12', 'fig:3', ... (paper item address)
    file_id    uuid REFERENCES paper_files(id) ON DELETE SET NULL,  -- PDF version the key refers to
    note       text NOT NULL DEFAULT '',
    added_by   uuid REFERENCES users(id) ON DELETE SET NULL,
    added_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (claim_id, paper_id, item_key)
);

-- Pending edits proposed by the in-platform agent (or a user in suggest mode); applied to
-- the live document only on accept.
CREATE TABLE IF NOT EXISTS suggestions (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id   uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    anchor_id    uuid NOT NULL REFERENCES anchors(id) ON DELETE CASCADE,
    replacement  text NOT NULL,
    rationale    text NOT NULL DEFAULT '',
    author_kind  text NOT NULL DEFAULT 'agent' CHECK (author_kind IN ('agent', 'user')),
    chat_id      uuid REFERENCES chats(id) ON DELETE SET NULL,
    created_by   uuid REFERENCES users(id) ON DELETE SET NULL,
    status       text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'rejected', 'stale')),
    decided_by   uuid REFERENCES users(id) ON DELETE SET NULL,
    decided_at   timestamptz,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS suggestions_project_idx ON suggestions (project_id, status);

ALTER TABLE chats ADD COLUMN IF NOT EXISTS project_id uuid REFERENCES projects(id) ON DELETE CASCADE;
ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS project_id uuid;
