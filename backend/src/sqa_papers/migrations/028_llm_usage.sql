-- Token usage of every model call (sqa_papers/llm_usage.py, docs/develop/llm-calls.md "Usage recording").
--
-- One row per completed request to the llm-proxy: chat turns (each agent round), claim checks and
-- verification, the checker job, figure descriptions, embeddings and reranks. `project_id` and
-- `user_id` are those of the work the call belongs to (a chat turn, a job, an agent tool call, a
-- route), NULL when the call is not tied to one. `role` is the model role (chat, embed, rerank,
-- vision), `kind` the work (chat, claim_check, ingest_file, tool:verify_claim, …). Tokens are what
-- the provider reported (0 when it reported nothing). Read by the admin overview
-- (GET /api/admin/projects/usage).
CREATE TABLE llm_usage (
    id                bigserial PRIMARY KEY,
    at                timestamptz NOT NULL DEFAULT now(),
    project_id        uuid REFERENCES projects(id) ON DELETE SET NULL,
    user_id           uuid REFERENCES users(id) ON DELETE SET NULL,
    model             text NOT NULL,
    role              text NOT NULL,
    kind              text NOT NULL,
    prompt_tokens     integer NOT NULL DEFAULT 0,
    completion_tokens integer NOT NULL DEFAULT 0
);
CREATE INDEX llm_usage_project_idx ON llm_usage (project_id, at);
