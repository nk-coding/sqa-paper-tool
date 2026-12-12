-- Papers, their identifiers and PDF files, collections ("groups") and PDF requests.
-- Owner: stream C (library). See docs/CONTRACTS.md.

CREATE TABLE IF NOT EXISTS papers (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    ref             text NOT NULL UNIQUE,          -- doi:10.x/y | arxiv:2401.01234 | sqa:<ulid>
    title           text NOT NULL DEFAULT '',
    authors         jsonb NOT NULL DEFAULT '[]'::jsonb,
    year            integer,
    venue           text,
    abstract        text,
    doi             text,
    arxiv_id        text,
    state           text NOT NULL DEFAULT 'registered'
                    CHECK (state IN ('registered', 'pdf_uploaded', 'processing', 'ready', 'failed')),
    confidential    boolean NOT NULL DEFAULT false,
    metadata        jsonb NOT NULL DEFAULT '{}'::jsonb,
    current_file_id uuid,
    created_by      uuid REFERENCES users (id) ON DELETE SET NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    search_tsv      tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
        setweight(to_tsvector('english', coalesce(abstract, '')), 'B')
    ) STORED
);

CREATE INDEX IF NOT EXISTS papers_search_idx ON papers USING gin (search_tsv);
CREATE INDEX IF NOT EXISTS papers_state_idx ON papers (state);
CREATE INDEX IF NOT EXISTS papers_doi_idx ON papers (doi);
CREATE INDEX IF NOT EXISTS papers_arxiv_idx ON papers (arxiv_id);

CREATE TABLE IF NOT EXISTS paper_aliases (
    alias    text PRIMARY KEY,                     -- doi:… arxiv:… s2:… openalex:W… title:<normalised>
    paper_id uuid NOT NULL REFERENCES papers (id) ON DELETE CASCADE,
    kind     text NOT NULL
);

CREATE INDEX IF NOT EXISTS paper_aliases_paper_idx ON paper_aliases (paper_id);

CREATE TABLE IF NOT EXISTS paper_files (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    paper_id     uuid NOT NULL REFERENCES papers (id) ON DELETE CASCADE,
    sha256       text NOT NULL,
    size         bigint NOT NULL,
    page_count   integer,
    version      integer NOT NULL,
    status       text NOT NULL DEFAULT 'queued'
                 CHECK (status IN ('queued', 'processing', 'ready', 'failed')),
    error        text,
    uploaded_by  uuid REFERENCES users (id) ON DELETE SET NULL,
    uploaded_at  timestamptz NOT NULL DEFAULT now(),
    processed_at timestamptz,
    UNIQUE (paper_id, version)
);

CREATE INDEX IF NOT EXISTS paper_files_sha_idx ON paper_files (sha256);

ALTER TABLE papers DROP CONSTRAINT IF EXISTS papers_current_file_fk;
ALTER TABLE papers ADD CONSTRAINT papers_current_file_fk
    FOREIGN KEY (current_file_id) REFERENCES paper_files (id) ON DELETE SET NULL;

CREATE TABLE IF NOT EXISTS collections (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name        text NOT NULL,
    description text NOT NULL DEFAULT '',
    owner_id    uuid REFERENCES users (id) ON DELETE SET NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS collection_editors (
    collection_id uuid NOT NULL REFERENCES collections (id) ON DELETE CASCADE,
    user_id       uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    PRIMARY KEY (collection_id, user_id)
);

CREATE TABLE IF NOT EXISTS collection_papers (
    collection_id uuid NOT NULL REFERENCES collections (id) ON DELETE CASCADE,
    paper_id      uuid NOT NULL REFERENCES papers (id) ON DELETE CASCADE,
    bibtex_key    text,
    entry         jsonb,
    added_by      uuid REFERENCES users (id) ON DELETE SET NULL,
    added_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (collection_id, paper_id)
);

CREATE INDEX IF NOT EXISTS collection_papers_paper_idx ON collection_papers (paper_id);

CREATE TABLE IF NOT EXISTS paper_requests (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    paper_id     uuid NOT NULL REFERENCES papers (id) ON DELETE CASCADE,
    user_id      uuid REFERENCES users (id) ON DELETE SET NULL,
    token_id     uuid REFERENCES api_tokens (id) ON DELETE SET NULL,
    note         text NOT NULL DEFAULT '',
    created_at   timestamptz NOT NULL DEFAULT now(),
    fulfilled_at timestamptz
);

CREATE INDEX IF NOT EXISTS paper_requests_open_idx ON paper_requests (paper_id) WHERE fulfilled_at IS NULL;
