-- ADR 3 §2: each project owns its paper rows; only byte-identical files share analysis.
--
-- Before: one `papers` row per work, linked by every project that added it (any holder could change
-- its PDF and metadata for all). After: `papers.project_id` names the one project that owns a row;
-- `project_papers`, `project_bib_keys` and `claim_evidence` may only point at rows of their own
-- project (triggers below). Every row held by several projects is split: the first holder keeps it,
-- every other holder gets a clone (metadata as last seen, aliases, file versions with the same
-- sha256 and a copy of their analysis) and its links, keys, evidence, chats and audit rows move to
-- the clone. Refs and aliases are unique per project, no longer across the house. Each split is
-- recorded in `paper_split_clones` for the data step of 022, which drops the table.

ALTER TABLE papers ADD COLUMN IF NOT EXISTS project_id uuid REFERENCES projects (id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS papers_project_idx ON papers (project_id);

ALTER TABLE papers DROP CONSTRAINT IF EXISTS papers_ref_key;
ALTER TABLE paper_aliases DROP CONSTRAINT IF EXISTS paper_aliases_pkey;
ALTER TABLE paper_aliases ADD PRIMARY KEY (alias, paper_id);

-- Copy the analysis of one file version (items, their links, chunks with embeddings) to another file
-- version with the same bytes. Items are matched by key (unique per file), so no id map is needed.
CREATE OR REPLACE FUNCTION sqa_copy_file_analysis(src uuid, dst uuid, dst_paper uuid) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    n integer;
BEGIN
    DELETE FROM chunks WHERE file_id = dst;
    DELETE FROM items WHERE file_id = dst;
    INSERT INTO items (file_id, paper_id, kind, key, ordinal, label, text, locator, data, section_key)
    SELECT dst, dst_paper, kind, key, ordinal, label, text, locator, data, section_key
      FROM items WHERE file_id = src ORDER BY id;
    GET DIAGNOSTICS n = ROW_COUNT;
    UPDATE items n_ SET parent_id = np.id
      FROM items o JOIN items op ON op.id = o.parent_id JOIN items np ON np.file_id = dst AND np.key = op.key
     WHERE n_.file_id = dst AND o.file_id = src AND o.key = n_.key;
    INSERT INTO item_links (src_id, dst_id, kind)
    SELECT ns.id, nd.id, l.kind
      FROM item_links l
      JOIN items os ON os.id = l.src_id AND os.file_id = src
      JOIN items od ON od.id = l.dst_id
      JOIN items ns ON ns.file_id = dst AND ns.key = os.key
      JOIN items nd ON nd.file_id = dst AND nd.key = od.key
    ON CONFLICT DO NOTHING;
    INSERT INTO chunks (file_id, paper_id, section_key, text, page_from, page_to, item_ids, embedding)
    SELECT dst, dst_paper, c.section_key, c.text, c.page_from, c.page_to,
           ARRAY(SELECT ni.id FROM unnest(c.item_ids) WITH ORDINALITY u(id, ord)
                   JOIN items oi ON oi.id = u.id JOIN items ni ON ni.file_id = dst AND ni.key = oi.key
                  ORDER BY u.ord),
           c.embedding
      FROM chunks c WHERE c.file_id = src ORDER BY c.id;
    RETURN n;
END $$;

-- A clone of a paper row for another project: metadata, aliases, every file version (same sha256,
-- same version number, no uploader: that person may belong to the other project) and its analysis.
CREATE OR REPLACE FUNCTION sqa_clone_paper(src uuid, dst_project uuid) RETURNS uuid
LANGUAGE plpgsql AS $$
DECLARE
    new_id   uuid;
    cur_file uuid;
    f        record;
    nf      uuid;
BEGIN
    INSERT INTO papers (ref, title, authors, year, venue, abstract, doi, arxiv_id, state, metadata,
                        project_id, created_at, updated_at)
    SELECT ref, title, authors, year, venue, abstract, doi, arxiv_id, state, metadata, dst_project,
           created_at, updated_at
      FROM papers WHERE id = src
    RETURNING id INTO new_id;
    INSERT INTO paper_aliases (alias, paper_id, kind) SELECT alias, new_id, kind FROM paper_aliases
     WHERE paper_id = src;
    SELECT current_file_id INTO cur_file FROM papers WHERE id = src;
    FOR f IN SELECT * FROM paper_files WHERE paper_id = src ORDER BY version LOOP
        INSERT INTO paper_files (paper_id, sha256, size, page_count, version, status, error, uploaded_at,
                                 processed_at)
        VALUES (new_id, f.sha256, f.size, f.page_count, f.version, f.status, f.error, f.uploaded_at,
                f.processed_at)
        RETURNING id INTO nf;
        PERFORM sqa_copy_file_analysis(f.id, nf, new_id);
        IF f.id = cur_file THEN
            UPDATE papers SET current_file_id = nf WHERE id = new_id;
        END IF;
    END LOOP;
    RETURN new_id;
END $$;

-- Everything of one project that names paper `old` names `new` instead (file versions by number).
CREATE OR REPLACE FUNCTION sqa_move_project_paper(proj uuid, old_paper uuid, new_paper uuid) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE project_papers SET paper_id = new_paper WHERE project_id = proj AND paper_id = old_paper;
    UPDATE project_bib_keys SET paper_id = new_paper WHERE project_id = proj AND paper_id = old_paper;
    UPDATE claim_evidence e
       SET paper_id = new_paper,
           file_id = (SELECT nf.id FROM paper_files of_ JOIN paper_files nf
                        ON nf.paper_id = new_paper AND nf.version = of_.version WHERE of_.id = e.file_id)
      FROM claims c
     WHERE c.id = e.claim_id AND c.project_id = proj AND e.paper_id = old_paper;
    UPDATE chats SET paper_ids = array_replace(paper_ids, old_paper, new_paper)
     WHERE project_id = proj AND old_paper = ANY (paper_ids);
    UPDATE chat_sources s SET paper_id = new_paper FROM chats c
     WHERE c.id = s.chat_id AND c.project_id = proj AND s.paper_id = old_paper;
    UPDATE audit_log SET paper_id = new_paper WHERE project_id = proj AND paper_id = old_paper;
END $$;

-- Who refers to which paper: holders first (oldest link first), then projects that only keep a key
-- or evidence for it (a paper removed from the project keeps its managed key reserved).
CREATE TEMP TABLE sqa_paper_users ON COMMIT DROP AS
SELECT paper_id, project_id, min(rank) AS rank, min(at) AS at FROM (
    SELECT paper_id, project_id, 0 AS rank, added_at AS at FROM project_papers
    UNION ALL
    SELECT paper_id, project_id, 1, created_at FROM project_bib_keys WHERE paper_id IS NOT NULL
    UNION ALL
    SELECT e.paper_id, c.project_id, 1, e.added_at FROM claim_evidence e JOIN claims c ON c.id = e.claim_id
) u GROUP BY paper_id, project_id;

-- clone → the row it was split from. The fingerprints stored before 022 name the original row in
-- their evidence keys; the data step of 022 evaluates its old formula with that id for evidence on a
-- clone (so every holder's verifications stay current, not only the first holder's) and then drops
-- this table: nothing else may link one project's row to another's (ADR 3 §2).
CREATE TABLE IF NOT EXISTS paper_split_clones (
    clone_id    uuid PRIMARY KEY,
    original_id uuid NOT NULL,
    project_id  uuid NOT NULL
);

DO $$
DECLARE
    r       record;
    new_id  uuid;
BEGIN
    FOR r IN
        SELECT paper_id, project_id,
               row_number() OVER (PARTITION BY paper_id ORDER BY rank, at, project_id) AS n
          FROM sqa_paper_users ORDER BY paper_id, n
    LOOP
        IF r.n = 1 THEN
            UPDATE papers SET project_id = r.project_id WHERE id = r.paper_id;
        ELSE
            new_id := sqa_clone_paper(r.paper_id, r.project_id);
            PERFORM sqa_move_project_paper(r.project_id, r.paper_id, new_id);
            INSERT INTO paper_split_clones (clone_id, original_id, project_id)
            VALUES (new_id, r.paper_id, r.project_id);
        END IF;
    END LOOP;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS papers_project_ref_key ON papers (project_id, ref);

-- The rule itself: a row of one project is never linked, keyed or cited by another. A row without a
-- project (made by a test or a script) is claimed by the first project that links it.
CREATE OR REPLACE FUNCTION sqa_paper_of_project(paper uuid, project uuid) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    IF paper IS NULL THEN
        RETURN;
    END IF;
    UPDATE papers SET project_id = project WHERE id = paper AND project_id IS NULL;
    IF EXISTS (SELECT 1 FROM papers WHERE id = paper AND project_id IS DISTINCT FROM project) THEN
        RAISE EXCEPTION 'paper % belongs to another project', paper USING ERRCODE = 'check_violation';
    END IF;
END $$;

CREATE OR REPLACE FUNCTION sqa_project_papers_owner() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM sqa_paper_of_project(NEW.paper_id, NEW.project_id);
    RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION sqa_claim_evidence_owner() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM sqa_paper_of_project(NEW.paper_id, (SELECT project_id FROM claims WHERE id = NEW.claim_id));
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS project_papers_owner ON project_papers;
CREATE TRIGGER project_papers_owner BEFORE INSERT OR UPDATE OF project_id, paper_id ON project_papers
    FOR EACH ROW EXECUTE FUNCTION sqa_project_papers_owner();
DROP TRIGGER IF EXISTS project_bib_keys_owner ON project_bib_keys;
CREATE TRIGGER project_bib_keys_owner BEFORE INSERT OR UPDATE OF project_id, paper_id ON project_bib_keys
    FOR EACH ROW EXECUTE FUNCTION sqa_project_papers_owner();
DROP TRIGGER IF EXISTS claim_evidence_owner ON claim_evidence;
CREATE TRIGGER claim_evidence_owner BEFORE INSERT OR UPDATE OF claim_id, paper_id ON claim_evidence
    FOR EACH ROW EXECUTE FUNCTION sqa_claim_evidence_owner();
