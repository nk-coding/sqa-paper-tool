-- Reorganisation, step 2 (docs/REORG.md §2): drop what 009 converted and left unused.
--
-- 009 moved every collection into a related-work-only project, chats and reports into projects,
-- papers.confidential into project_papers.confidential and paper requests ("wanted") into project
-- papers without a PDF. No code reads the old structures any more
-- (tests/test_reorg_core_no_code_refers_to_dropped_tables.py guards that).

ALTER TABLE chats DROP COLUMN IF EXISTS collection_id;      -- drops chats_collection_idx with it
ALTER TABLE reports DROP COLUMN IF EXISTS collection_id;

DROP TABLE IF EXISTS project_collections;
DROP TABLE IF EXISTS collection_papers;
DROP TABLE IF EXISTS collection_editors;
DROP TABLE IF EXISTS collections;
DROP TABLE IF EXISTS paper_requests;

ALTER TABLE papers DROP COLUMN IF EXISTS confidential;     -- superseded by project_papers.confidential
