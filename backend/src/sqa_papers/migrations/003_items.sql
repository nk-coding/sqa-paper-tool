-- 003_items: the citable pieces of an analysed PDF (stream B ingest).
-- An item belongs to one file version; items of an older version stay until the file
-- is re-ingested, which replaces them (ingest/store.py).

CREATE TABLE IF NOT EXISTS items (
    id          bigserial PRIMARY KEY,
    file_id     uuid NOT NULL REFERENCES paper_files(id) ON DELETE CASCADE,
    paper_id    uuid NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    kind        text NOT NULL CHECK (kind IN ('page', 'section', 'paragraph', 'sentence', 'figure',
                                              'table', 'equation', 'reference', 'caption')),
    key         text NOT NULL,          -- page:5 | sec:2.1 | p:37 | s:412 | fig:3 | tab:1 | eq:4 | ref:12 | cap:fig:3
    parent_id   bigint REFERENCES items(id) ON DELETE CASCADE,
    ordinal     integer NOT NULL DEFAULT 0,
    label       text,                   -- "Figure 3", "2.1 Related Work"
    text        text,
    locator     jsonb,                  -- {"page": 5, "rects": [[x0,y0,x1,y1], ...]} PDF points, top-left, 1-based page
    data        jsonb,                  -- table cells, latex, parsed reference, figure description
    section_key text,
    UNIQUE (file_id, key)
);
CREATE INDEX IF NOT EXISTS items_paper_kind_idx ON items (paper_id, kind, ordinal);
CREATE INDEX IF NOT EXISTS items_file_kind_idx ON items (file_id, kind, ordinal);
CREATE INDEX IF NOT EXISTS items_section_idx ON items (file_id, section_key);

CREATE TABLE IF NOT EXISTS item_links (
    src_id bigint NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    dst_id bigint NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    kind   text NOT NULL CHECK (kind IN ('caption_of', 'cites', 'refers_to', 'in_section')),
    PRIMARY KEY (src_id, dst_id, kind)
);
CREATE INDEX IF NOT EXISTS item_links_dst_idx ON item_links (dst_id, kind);

CREATE TABLE IF NOT EXISTS chunks (
    id          bigserial PRIMARY KEY,
    file_id     uuid NOT NULL REFERENCES paper_files(id) ON DELETE CASCADE,
    paper_id    uuid NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    section_key text,
    text        text NOT NULL,
    page_from   integer,
    page_to     integer,
    item_ids    bigint[] NOT NULL DEFAULT '{}',
    tsv         tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    embedding   vector
);
CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS chunks_paper_idx ON chunks (paper_id);

-- Sentence-level keyword search (search_paper, find_statement, claim evidence).
CREATE INDEX IF NOT EXISTS items_text_tsv_idx ON items
    USING gin (to_tsvector('english', coalesce(text, '')))
    WHERE kind IN ('sentence', 'caption', 'paragraph');
