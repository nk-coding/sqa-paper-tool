-- Reorganisation (docs/REORG.md §1/§2): the project owns everything.
--
-- * projects.manuscript (false = "related work only"), projects.description;
-- * project_papers: the papers a project holds (confidential per project paper);
-- * every collection becomes a related-work-only project (owner = collection owner, editors =
--   collection editors); writing projects get the papers of their linked collections, pinned and
--   matched bibliography keys and claim evidence;
-- * chats and reports move into the project of their collection (or of their chat); chats and
--   reports without one, and papers held by no project, go to a "Library (migrated)" project of
--   their owner / uploader (requester for registered-only papers, else the first admin);
-- * chats.project_id and reports.project_id become NOT NULL;
-- * api_tokens.project_id; every existing (user-wide) token is revoked.
--
-- Kept for one release and dropped by a later migration once nothing reads them any more:
-- collections, collection_editors, collection_papers, paper_requests, project_collections,
-- chats.collection_id, reports.collection_id, papers.confidential (superseded by
-- project_papers.confidential).

ALTER TABLE projects ADD COLUMN IF NOT EXISTS manuscript boolean NOT NULL DEFAULT true;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS description text NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS project_papers (
    project_id   uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    paper_id     uuid NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    added_by     uuid REFERENCES users(id) ON DELETE SET NULL,
    added_at     timestamptz NOT NULL DEFAULT now(),
    source       text NOT NULL DEFAULT 'search'
                 CHECK (source IN ('upload', 'reuse', 'search', 'bibtex', 'agent', 'migrated')),
    confidential boolean NOT NULL DEFAULT false,
    note         text NOT NULL DEFAULT '',
    bibtex_key   text,               -- key of an imported BibTeX entry (wish for the managed key)
    entry        jsonb,              -- the imported entry {type, fields}
    PRIMARY KEY (project_id, paper_id)
);
CREATE INDEX IF NOT EXISTS project_papers_paper_idx ON project_papers (paper_id);

ALTER TABLE reports ADD COLUMN IF NOT EXISTS project_id uuid REFERENCES projects(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS chats_project_idx ON chats (project_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS reports_project_idx ON reports (project_id, updated_at DESC);

ALTER TABLE api_tokens ADD COLUMN IF NOT EXISTS project_id uuid REFERENCES projects(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS api_tokens_project_idx ON api_tokens (project_id);
UPDATE api_tokens SET revoked_at = now() WHERE revoked_at IS NULL AND project_id IS NULL;

CREATE INDEX IF NOT EXISTS audit_log_project_idx ON audit_log (project_id, at DESC);

-- ── helpers (session-local, gone after the migration) ───────────────────────────────

CREATE TEMP TABLE reorg_collection_project (collection_id uuid PRIMARY KEY, project_id uuid NOT NULL)
    ON COMMIT DROP;
CREATE TEMP TABLE reorg_library (user_id uuid PRIMARY KEY, project_id uuid NOT NULL) ON COMMIT DROP;

-- 'Attention Survey' + id → 'attention-survey-3f2a9c' (unique enough; checked by the caller).
CREATE FUNCTION pg_temp.reorg_slug(title text, seed uuid) RETURNS text LANGUAGE sql AS $$
    SELECT coalesce(nullif(trim(BOTH '-' FROM left(trim(BOTH '-' FROM
               regexp_replace(lower(coalesce(title, '')), '[^a-z0-9]+', '-', 'g')), 40)), ''), 'project')
           || '-' || substr(md5(seed::text || clock_timestamp()::text), 1, 6)
$$;

CREATE FUNCTION pg_temp.reorg_project(title text, owner uuid, descr text, seed uuid,
                                      created timestamptz) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    pid uuid;
BEGIN
    LOOP
        INSERT INTO projects (slug, title, owner_id, manuscript, description, created_at, updated_at)
        VALUES (pg_temp.reorg_slug(title, seed), left(title, 200), owner, false, coalesce(descr, ''),
                coalesce(created, now()), now())
        ON CONFLICT (slug) DO NOTHING RETURNING id INTO pid;
        EXIT WHEN pid IS NOT NULL;
    END LOOP;
    INSERT INTO project_members (project_id, user_id, role) VALUES (pid, owner, 'owner');
    RETURN pid;
END $$;

-- The "Library (migrated)" project of a user, created on first use.
CREATE FUNCTION pg_temp.reorg_library_of(owner uuid) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    pid uuid;
BEGIN
    SELECT project_id INTO pid FROM reorg_library WHERE user_id = owner;
    IF pid IS NULL THEN
        pid := pg_temp.reorg_project('Library (migrated)', owner,
                                     'Papers of the former shared library, chats and reports without a collection.',
                                     owner, now());
        INSERT INTO reorg_library (user_id, project_id) VALUES (owner, pid);
    END IF;
    RETURN pid;
END $$;

-- Keep access for people whose chat or report moves into a project they are not a member of.
CREATE FUNCTION pg_temp.reorg_ensure_member(pid uuid, uid uuid) RETURNS void LANGUAGE sql AS $$
    INSERT INTO project_members (project_id, user_id, role) VALUES (pid, uid, 'viewer') ON CONFLICT DO NOTHING
$$;

-- ── collections → related-work-only projects ────────────────────────────────────────

DO $$
DECLARE
    fallback uuid := (SELECT id FROM users ORDER BY (role = 'admin') DESC, created_at, id LIMIT 1);
    c record;
    owner uuid;
    pid uuid;
BEGIN
    FOR c IN SELECT * FROM collections ORDER BY created_at, id LOOP
        owner := coalesce(
            (SELECT id FROM users WHERE id = c.owner_id),
            (SELECT e.user_id FROM collection_editors e JOIN users u ON u.id = e.user_id
              WHERE e.collection_id = c.id ORDER BY u.created_at, u.id LIMIT 1),
            fallback);
        CONTINUE WHEN owner IS NULL;
        pid := pg_temp.reorg_project(coalesce(nullif(trim(c.name), ''), 'Collection'), owner,
                                     c.description, c.id, c.created_at);
        INSERT INTO reorg_collection_project VALUES (c.id, pid);
        INSERT INTO project_members (project_id, user_id, role)
            SELECT pid, e.user_id, 'editor' FROM collection_editors e WHERE e.collection_id = c.id
            ON CONFLICT DO NOTHING;
        INSERT INTO project_papers (project_id, paper_id, added_by, added_at, source, confidential,
                                    bibtex_key, entry)
            SELECT pid, cp.paper_id, cp.added_by, cp.added_at, 'migrated', p.confidential,
                   cp.bibtex_key, cp.entry
              FROM collection_papers cp JOIN papers p ON p.id = cp.paper_id
             WHERE cp.collection_id = c.id
            ON CONFLICT DO NOTHING;
    END LOOP;
END $$;

-- ── writing projects: papers of linked collections, bibliography keys, claim evidence ─

INSERT INTO project_papers (project_id, paper_id, added_by, added_at, source, confidential, bibtex_key, entry)
SELECT DISTINCT ON (pc.project_id, cp.paper_id)
       pc.project_id, cp.paper_id, cp.added_by, cp.added_at, 'migrated', p.confidential,
       cp.bibtex_key, cp.entry
  FROM project_collections pc
  JOIN collection_papers cp ON cp.collection_id = pc.collection_id
  JOIN papers p ON p.id = cp.paper_id
 ORDER BY pc.project_id, cp.paper_id, cp.added_at
ON CONFLICT DO NOTHING;

INSERT INTO project_papers (project_id, paper_id, added_at, source, confidential)
SELECT DISTINCT k.project_id, k.paper_id, k.created_at, 'migrated', p.confidential
  FROM project_bib_keys k JOIN papers p ON p.id = k.paper_id
 WHERE (k.source = 'managed' AND k.pinned) OR (k.source = 'user' AND k.match IS NOT NULL)
ON CONFLICT DO NOTHING;

INSERT INTO project_papers (project_id, paper_id, added_by, added_at, source, confidential)
SELECT DISTINCT ON (c.project_id, e.paper_id) c.project_id, e.paper_id, e.added_by, e.added_at, 'migrated',
       p.confidential
  FROM claim_evidence e JOIN claims c ON c.id = e.claim_id JOIN papers p ON p.id = e.paper_id
 ORDER BY c.project_id, e.paper_id, e.added_at
ON CONFLICT DO NOTHING;

-- ── chats and reports → projects ────────────────────────────────────────────────────

UPDATE chats ch SET project_id = m.project_id
  FROM reorg_collection_project m
 WHERE ch.project_id IS NULL AND ch.collection_id = m.collection_id;
UPDATE chats SET project_id = pg_temp.reorg_library_of(owner_id) WHERE project_id IS NULL;

UPDATE reports r SET project_id = ch.project_id FROM chats ch WHERE r.project_id IS NULL AND ch.id = r.chat_id;
UPDATE reports r SET project_id = m.project_id
  FROM reorg_collection_project m
 WHERE r.project_id IS NULL AND r.collection_id = m.collection_id;
UPDATE reports SET project_id = pg_temp.reorg_library_of(owner_id) WHERE project_id IS NULL;

SELECT pg_temp.reorg_ensure_member(project_id, owner_id) FROM chats;
SELECT pg_temp.reorg_ensure_member(project_id, owner_id) FROM reports;

-- Papers a chat was explicitly scoped to belong to the chat's project.
INSERT INTO project_papers (project_id, paper_id, added_by, added_at, source, confidential)
SELECT DISTINCT ON (s.project_id, p.id) s.project_id, p.id, s.owner_id, s.created_at, 'migrated', p.confidential
  FROM (SELECT project_id, owner_id, created_at, unnest(paper_ids) AS paper_id FROM chats) s
  JOIN papers p ON p.id = s.paper_id
 ORDER BY s.project_id, p.id, s.created_at
ON CONFLICT DO NOTHING;

ALTER TABLE chats ALTER COLUMN project_id SET NOT NULL;
ALTER TABLE reports ALTER COLUMN project_id SET NOT NULL;

-- ── papers held by no project → the uploader's "Library (migrated)" ─────────────────

INSERT INTO project_papers (project_id, paper_id, added_by, added_at, source, confidential)
SELECT pg_temp.reorg_library_of(o.owner), o.id, o.owner, o.created_at, 'migrated', o.confidential
  FROM (
    SELECT p.id, p.created_at, p.confidential, coalesce(
             (SELECT f.uploaded_by FROM paper_files f JOIN users u ON u.id = f.uploaded_by
               WHERE f.paper_id = p.id ORDER BY f.version LIMIT 1),
             (SELECT r.user_id FROM paper_requests r JOIN users u ON u.id = r.user_id
               WHERE r.paper_id = p.id ORDER BY r.created_at LIMIT 1),
             (SELECT u.id FROM users u WHERE u.id = p.created_by),
             (SELECT u.id FROM users u ORDER BY (u.role = 'admin') DESC, u.created_at, u.id LIMIT 1)
           ) AS owner
      FROM papers p
     WHERE NOT EXISTS (SELECT 1 FROM project_papers pp WHERE pp.paper_id = p.id)
     ORDER BY p.created_at, p.id
  ) o
 WHERE o.owner IS NOT NULL
ON CONFLICT DO NOTHING;

DROP FUNCTION pg_temp.reorg_ensure_member(uuid, uuid);
DROP FUNCTION pg_temp.reorg_library_of(uuid);
DROP FUNCTION pg_temp.reorg_project(text, uuid, text, uuid, timestamptz);
DROP FUNCTION pg_temp.reorg_slug(text, uuid);
