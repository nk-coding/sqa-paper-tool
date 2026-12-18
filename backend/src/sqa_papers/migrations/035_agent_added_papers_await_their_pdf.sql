-- A paper an agent token adds without its PDF starts confidential (2026-12-18, docs/develop/ingest.md,
-- "The confidential flag at the start"): the agent cannot vouch for the PDF a member uploads later
-- (often a licensed copy). `awaits_agent_pdf` marks such a link while the paper has no PDF; the first
-- PDF settles it (project_papers.settle_awaited_pdf): an agent's upload decides by the upload rule, a
-- member's upload keeps it confidential. A member's flip clears it. Existing rows keep their flag.
ALTER TABLE project_papers ADD COLUMN awaits_agent_pdf boolean NOT NULL DEFAULT false;
