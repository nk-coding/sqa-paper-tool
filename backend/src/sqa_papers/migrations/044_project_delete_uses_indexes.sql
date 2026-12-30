-- Deleting a project cascades through its papers, files, items, claims, comments and so on, and for
-- every deleted row Postgres looks up the rows that reference it. These foreign keys had no index, so
-- each lookup read the whole table: 25,000 items meant 25,000 scans of `items` for `parent_id`, over 20
-- minutes of delete that held its locks throughout. Guard:
-- test_deleting_a_project_finds_every_dependent_row_by_index.py. Columns that may be NULL (and mostly
-- are) get a partial index: the lookup is always for a value, and rows without one cost nothing.

CREATE INDEX items_parent_fk_idx ON items (parent_id) WHERE parent_id IS NOT NULL;
CREATE INDEX papers_current_file_fk_idx ON papers (current_file_id) WHERE current_file_id IS NOT NULL;
CREATE INDEX claim_evidence_file_fk_idx ON claim_evidence (file_id) WHERE file_id IS NOT NULL;
CREATE INDEX cited_quote_searches_claim_fk_idx ON cited_quote_searches (claim_id) WHERE claim_id IS NOT NULL;
CREATE INDEX project_bib_keys_paper_fk_idx ON project_bib_keys (paper_id) WHERE paper_id IS NOT NULL;
CREATE INDEX chat_messages_turn_fk_idx ON chat_messages (turn_id) WHERE turn_id IS NOT NULL;
CREATE INDEX reports_chat_fk_idx ON reports (chat_id) WHERE chat_id IS NOT NULL;
CREATE INDEX suggestions_chat_fk_idx ON suggestions (chat_id) WHERE chat_id IS NOT NULL;
CREATE INDEX notification_deliveries_project_fk_idx ON notification_deliveries (project_id) WHERE project_id IS NOT NULL;
CREATE INDEX notification_events_comment_fk_idx ON notification_events (comment_id) WHERE comment_id IS NOT NULL;
CREATE INDEX notification_events_file_fk_idx ON notification_events (file_id) WHERE file_id IS NOT NULL;
CREATE INDEX project_presence_file_fk_idx ON project_presence (file_id) WHERE file_id IS NOT NULL;
CREATE INDEX claim_source_evidence_prev_version_fk_idx ON claim_source_evidence (prev_version_id) WHERE prev_version_id IS NOT NULL;
CREATE INDEX sources_head_version_fk_idx ON sources (head_version_id) WHERE head_version_id IS NOT NULL;
CREATE INDEX comment_threads_token_fk_idx ON comment_threads (token_id) WHERE token_id IS NOT NULL;
CREATE INDEX comment_threads_resolved_token_fk_idx ON comment_threads (resolved_token_id) WHERE resolved_token_id IS NOT NULL;
CREATE INDEX comments_token_fk_idx ON comments (token_id) WHERE token_id IS NOT NULL;
CREATE INDEX git_pushes_token_fk_idx ON git_pushes (token_id) WHERE token_id IS NOT NULL;
CREATE INDEX suggestions_token_fk_idx ON suggestions (token_id) WHERE token_id IS NOT NULL;
CREATE INDEX suggestions_decided_token_fk_idx ON suggestions (decided_token_id) WHERE decided_token_id IS NOT NULL;
CREATE INDEX written_statements_token_fk_idx ON written_statements (token_id) WHERE token_id IS NOT NULL;
CREATE INDEX ydoc_updates_token_fk_idx ON ydoc_updates (token_id) WHERE token_id IS NOT NULL;
CREATE INDEX comment_threads_share_link_fk_idx ON comment_threads (share_link_id) WHERE share_link_id IS NOT NULL;
CREATE INDEX comment_threads_resolved_share_link_fk_idx ON comment_threads (resolved_share_link_id) WHERE resolved_share_link_id IS NOT NULL;
CREATE INDEX comments_share_link_fk_idx ON comments (share_link_id) WHERE share_link_id IS NOT NULL;
CREATE INDEX git_pushes_share_link_fk_idx ON git_pushes (share_link_id) WHERE share_link_id IS NOT NULL;
CREATE INDEX suggestions_share_link_fk_idx ON suggestions (share_link_id) WHERE share_link_id IS NOT NULL;
CREATE INDEX suggestions_decided_share_link_fk_idx ON suggestions (decided_share_link_id) WHERE decided_share_link_id IS NOT NULL;

CREATE INDEX claims_anchor_fk_idx ON claims (anchor_id);
CREATE INDEX claim_source_evidence_version_fk_idx ON claim_source_evidence (version_id);
CREATE INDEX chunks_file_fk_idx ON chunks (file_id);
CREATE INDEX suggestions_anchor_fk_idx ON suggestions (anchor_id);
CREATE INDEX comment_threads_anchor_fk_idx ON comment_threads (anchor_id);
CREATE INDEX excerpt_budget_resets_project_fk_idx ON excerpt_budget_resets (project_id);
CREATE INDEX project_versions_project_fk_idx ON project_versions (project_id);
CREATE INDEX notifications_project_fk_idx ON notifications (project_id);
CREATE INDEX claim_evidence_paper_fk_idx ON claim_evidence (paper_id);
CREATE INDEX written_statements_anchor_fk_idx ON written_statements (anchor_id);
CREATE INDEX cited_quote_searches_citing_paper_fk_idx ON cited_quote_searches (citing_paper_id);
CREATE INDEX cited_quote_searches_target_paper_fk_idx ON cited_quote_searches (target_paper_id);
CREATE INDEX evidence_proposals_paper_fk_idx ON evidence_proposals (paper_id);
