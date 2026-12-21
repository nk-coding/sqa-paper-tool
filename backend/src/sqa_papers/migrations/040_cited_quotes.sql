-- ADR 12 §6: finding the passages of a cited work. A member (or an agent) asks, from a citation marker
-- of an analysed paper, which passages of the cited work back the citing sentence. The search waits
-- while the cited paper has no analysed PDF (`waiting`), runs as a worker job (`cited_quotes`) once it
-- has one, and keeps what it found: for a claim as evidence proposals, else in `result`.

CREATE TABLE cited_quote_searches (
    id              bigserial PRIMARY KEY,
    project_id      uuid NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    requested_by    uuid REFERENCES users (id) ON DELETE SET NULL,
    citing_paper_id uuid NOT NULL REFERENCES papers (id) ON DELETE CASCADE,
    sentence_key    text NOT NULL,
    ref_key         text NOT NULL,
    target_paper_id uuid NOT NULL REFERENCES papers (id) ON DELETE CASCADE,
    claim_id        uuid REFERENCES claims (id) ON DELETE CASCADE,
    status          text NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting', 'running', 'done', 'failed')),
    waited          boolean NOT NULL DEFAULT false,  -- it had to wait for the PDF: the requester is notified
    job_id          bigint,
    result          jsonb,                            -- {label, rationale, passages: [{key, score, page}]}
    error           text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    finished_at     timestamptz
);
CREATE INDEX cited_quote_searches_project_idx ON cited_quote_searches (project_id);
CREATE INDEX cited_quote_searches_waiting_idx ON cited_quote_searches (target_paper_id) WHERE status = 'waiting';

-- Passages proposed as evidence of a claim (accepted = linked as evidence, the row goes; dismissed
-- rows stay so the same passage is not proposed again). `search_id` names the search that found it
-- (no foreign key: searches stay on this instance, proposals travel in a project archive).
CREATE TABLE evidence_proposals (
    id           bigserial PRIMARY KEY,
    claim_id     uuid NOT NULL REFERENCES claims (id) ON DELETE CASCADE,
    paper_id     uuid NOT NULL REFERENCES papers (id) ON DELETE CASCADE,
    item_key     text NOT NULL,
    score        real,
    reason       text NOT NULL DEFAULT '',
    cited_from   text NOT NULL DEFAULT '',            -- the citing sentence's address, `<paper ref>#s:N`
    search_id    bigint,
    dismissed_at timestamptz,
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (claim_id, paper_id, item_key)
);
CREATE INDEX evidence_proposals_claim_idx ON evidence_proposals (claim_id);

-- A search that had to wait for the PDF tells its requester it ran (ADR 6): a new notification kind about
-- a claim (its proposals) or a paper (the reader at the best passage).
ALTER TABLE notification_events DROP CONSTRAINT notification_events_kind_check,
    ADD CONSTRAINT notification_events_kind_check CHECK (kind IN (
        'comment.thread', 'comment.reply', 'comment.mention', 'comment.resolved',
        'comment.reopened', 'suggestion.created', 'suggestion.accepted', 'suggestion.rejected',
        'claim.created', 'claim.reviewed', 'group.signed_off', 'group.revoked',
        'project.auto_archive_soon', 'quotes.found'));
ALTER TABLE notification_events DROP CONSTRAINT notification_events_target_type_check,
    ADD CONSTRAINT notification_events_target_type_check
        CHECK (target_type IN ('thread', 'suggestion', 'claim', 'group', 'project', 'paper'));
