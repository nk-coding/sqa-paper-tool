# Model calls and model switches

Every model sits behind the institute llm-proxy, but the GPU server behind it does not necessarily
keep all of them loaded. With llama-swap, Ollama with a small `OLLAMA_MAX_LOADED_MODELS`, or vLLM in
sleep mode, a request naming another model than the one before can mean unloading the chat model,
loading the embedding model, and loading the chat model again a second later (or at least evicting
its KV cache). On such a server the cost of our traffic is not the number of requests but the
number of **model switches**: consecutive requests that name different models. This page lists
where the tool calls which model, the sequences a chat turn, a claim check and an ingest produce,
and what keeps the switches down.

## Call sites

| Role (setting) | Where | When |
|---|---|---|
| chat (`LLM_MODEL`, or a turn's `model` from `LLM_CHAT_MODELS`) | `chat/graph.py` `agent_node` | every agent round of a chat turn (streamed) |
| chat (`LLM_SUBAGENT_MODEL`, else the turn's model) | `chat/subagents.py` | every round of a `compare_papers` reader (up to `AGENT_MAX_SUBAGENTS` in parallel threads) |
| chat (`LLM_FAST_MODEL`) | `chat/verify.py` | the verification pass after a cited answer |
| chat (`LLM_MODEL`) | `access/verify.py` `verify` | `verify_claim` (chat tool, MCP/REST tool, queued `verify_claim` job, manual claim check), after a search |
| chat (`LLM_MODEL`) | `access/ask.py` | `ask_paper` (MCP/REST): sorting the request (not for a short open paper), rewording if a confidential paper's answer copied |
| chat (`LLM_MODEL`) | `access/ask_reading.py` | `ask_paper` reading: one request for a short paper; up to 11 streamed rounds of an agent, with a search first and in its `search` calls; or one request per part (about 20000 characters, at most about 40, 4 at a time per process) and one to merge ([how it is chosen](./agent-api#how-the-paper-is-read)) |
| chat (`LLM_MODEL`) | `writing/link_check.py` `judge` | the background link checker (`claim_check` job) |
| chat (`LLM_MODEL`) | `writing/cited_quotes.py` `judge` | a quote search in a cited work (`cited_quotes` job, ADR 12 §6), after a search |
| embed (`EMBED_MODEL`) | `access/search.py` dense arm → `llm.embed_query` | every `search_file`: chat `search` with a `paper`, `verify_claim`, MCP/REST `search_paper`, the reader's search box and evidence picker, claim suggestions |
| embed (`EMBED_MODEL`) | `ingest/embed.py` | `ingest_file` (chunks, batches of 32) and `sqa-papers embed-missing` |
| rerank (`RERANK_MODEL`) | `access/search.py` `search_file` | every `search_file` (top 30 candidates of one file) |
| vision (`LLM_VISION_MODEL`) | `ingest/describe.py` → `llm.vision_completion` | the `describe_figures` job, one request per figure |
| vision (`LLM_VISION_MODEL`) | `sources/vision.py` → `llm.vision_completion` | the link checker (`claim_check` job, manual check), one request per cited image region; without the model image evidence is `cannot_judge` |

Not calling a model: cross-paper search (`search` without `paper`, `search_papers`: keyword arms
only), metadata lookups, git and compile jobs.

Each of these calls `llm_trace.record(role, model)` right before its request. `LLM_TRACE=1` logs
every switch (DEBUG on `sqa_papers.llm_trace`: `model switch embed-m -> chat-m …`); every chat turn
logs one INFO line with its calls and switches (`chat turn of <id>: 19 model calls, 9 model
switches (…)`), and so does every worker job that called a model. The counts are per process; the
server sees API and worker requests interleaved, so its count can only be higher.

## Usage recording

Every completed request writes one `llm_usage` row (migration 028, [data model](./data-model#model-usage))
with the tokens the provider reported, so admins see per project and model what the models cost
([project usage overview](./deployment#project-usage-overview)). The rows are written where the
requests leave the process, next to `llm_trace.record`:

| Path | Usage from |
|---|---|
| `llm.chat_completion`, `llm.vision_completion` | the response's `usage.prompt_tokens` / `completion_tokens` |
| `llm.embed`, `ingest/embed.py` (one row per batch request, retries included) | `usage.prompt_tokens` |
| `llm.rerank` | `usage.prompt_tokens`, else `usage.total_tokens` |
| LangChain models of `llm.make_llm` (chat rounds, readers, verification pass) | the `TraceHandler` callback's `on_llm_end`: the result message's `usage_metadata`, else `llm_output.token_usage` |

**Streaming.** `make_llm` sets `stream_usage=True`, so `langchain-openai` sends
`stream_options: {"include_usage": true}`; vLLM, llama.cpp and the llm-proxy then add one last chunk
with the request's usage. LangChain sums the chunks' `usage_metadata` into the message it hands to
`on_llm_end`, so a streamed round is recorded once, from that final chunk, after the stream ends;
nothing runs per token. A server that ignores `stream_options` yields a row with 0 tokens (the call is
still counted).

**Attribution.** `llm_usage.attribute(project_id, user_id, kind)` is a context variable set by the
unit of work: a chat turn (`chat`, the chat's project and owner; reader threads copy the context), a
worker job (`llm_usage.for_job`: the job kind, the payload's `project_id`, else the project owning its
`paper_id` or `file_id`, and `user_id`), an agent tool call (`tools.call`: `tool:<name>`, the token's
project and user) and the routes that call models directly (claim check, verify, suggest evidence,
search in a paper). The outermost attribution wins and inner ones only fill gaps, so a tool the chat
calls stays `chat`. Calls outside any attribution are recorded with `kind` = role and no project.

**Never in the way.** `record` puts the row on an in-process queue and returns; a daemon thread
inserts queued rows (one row per call, a batch per insert). A failed insert is logged (at most once a
minute) and dropped; a process that never opened its database pool (offline unit tests) records
nothing. A project or user deleted before the insert leaves the row unattributed. The mock provider
reports deterministic usage (`llm_mock.tokens`: one token per 4 characters), so tests assert exact
counts (guard `test_every_model_call_records_its_tokens_for_the_project_it_serves.py`).

## Sequences

Recorded through `llm_trace` with chat, embedding and rerank set to three different models
(`tests/llm_load_support.py`; `c` chat, `e` embed, `r` rerank, the number is the inputs of a batch).

**A chat turn** — round 1 searches two papers, round 2 runs `compare_papers` with two readers that
search once each, round 3 calls `verify_claim`, round 4 answers, then the verification pass:

| | Sequence | Calls | Switches |
|---|---|---|---|
| before | c e r e r c · c c e e r c r c · c e r c · c · c | 20 | 13 |
| after | c e2 r r c · c c e e r r c c · c e r c · c · c | 19 | 9 |

Each round that searches a paper costs at least chat → embed → rerank → chat, three switches,
because the next round depends on the results. What the client can remove is the alternation
inside a round: `tools_node` (and a reader's round) now embeds the queries of all its paper searches
and `verify_claim` calls in one request before the tools run (`chat/tools.py`
`prefetch_queries`), so the round is one embedding request followed by the reranks. Query vectors
are kept in a process-wide LRU cache (`llm.embed_queries`, 1024 entries keyed by model and text):
repeated queries (the agent re-asking, one claim searched in several papers, the reader's search
box) do not reach the embedding model again. Without `RERANK_MODEL` the same turn has 6 switches.

Parallel readers stream their rounds concurrently, so their requests interleave on the server
whatever the client does; only keeping the models resident helps there (below).

**A claim-check job** (`claim_check`, three claims whose links do not hold, one cited paper):

| | Sequence | Calls | Switches |
|---|---|---|---|
| before | c e r c · c e r c · c e r c | 12 | 9 (3 per claim) |
| after | c c c · e3 · r r r · c c c | 10 | 3 (per run) |

`link_check.check_project` runs in phases: judge every due claim (`judge_claim`), then for the claims
that want a fix embed all their sentences in one request and search the cited papers
(`search_cited`), then let the judge rule on the candidates (`finish_claim`, which passes them to
`access.verify.verify(candidates=…)`). The only difference in work: every cited paper of a failing
claim is searched up front (at most `MAX_FIX_PAPERS` = 3), where the old loop stopped searching at
the first paper that supported it. Verdicts and fixes are the same. A single on-demand check
(`check_claim`) runs the same steps for one claim.

**An ingest** (`ingest_file`, a paper with 150 passages and 8 figures, `LLM_VISION_MODEL` set):
GROBID and Docling (no model) → `e32 e32 e32 e32 e22` → the `describe_figures` job → `v v v v v v v
v`. The passages always went in batches of 32, never one by one; one paper costs one switch
(embedding → vision) plus the switch into and out of whatever ran before and after. A bulk upload
queues all `ingest_file` jobs first and the `describe_figures` jobs behind them, so the worker
already ran embeddings together and then vision.

## Background work

The worker shares the server with the chat. Two things made background requests land between the
requests of a chat turn:

- **Waiting too briefly.** `llm_priority.yield_to_turns()` held a background request back for at
  most 20 s while a turn streamed. An agent turn with several tool rounds runs for minutes, so an
  ingest slipped an embedding batch in every 20 s — every such wedge two switches. The cap is now
  `LLM_BACKGROUND_MAX_WAIT` (default 300 s), which covers a typical turn. A request that still had
  to give up opens a **burst** of `BURST` (60 s) in which the worker's further requests do not wait,
  so the leftover work goes as one group instead of one request per cap.
- **Jobs in arrival order.** Jobs ran oldest first, so an ingest, a claim check queued by the
  sweeper while someone types, a figure description and the next ingest alternated between
  embedding, chat and vision. Handlers now declare the model role they mostly call
  (`@jobs.handler("describe_figures", model="vision")`; `ingest_file` embed, `claim_check`,
  `verify_claim` and `ask_paper` chat); the worker remembers the model of its last job and claims due jobs of other
  models only after the due jobs of the same model (`jobs.claim(defer=…)`, `worker._ModelGroup`).
  Jobs without a model (metadata, git) keep their place; after `MAX_STREAK` (20) jobs of one model
  in a row the oldest job goes first again, so no model starves. Roles naming the same model (a
  multimodal chat model as `LLM_VISION_MODEL`) count as one group. An interleaved queue embed,
  vision, embed, vision now runs embed, embed, vision, vision: one switch instead of three.

## What belongs on the server

The client can group its requests, but a chat turn that searches a paper needs the chat, embedding
and rerank models within seconds of each other, and parallel readers and several users interleave
them anyway. The real fix is on the GPU server behind the llm-proxy:

- **Keep the embedding and rerank models resident next to the chat model.** They are small
  (`qwen-embed-4b`, `qwen-rank-4b`): llama-swap — put them in a group that does not swap the chat
  model out (`swap: false`, `exclusive: false`, or a persistent group); Ollama —
  `OLLAMA_MAX_LOADED_MODELS` ≥ 3 and a long `OLLAMA_KEEP_ALIVE`; vLLM — run them as their own
  always-on instances with a fixed `--gpu-memory-utilization` share (or on a small separate GPU)
  instead of sleep-mode swapping. Query embeddings are a few tokens; even a CPU instance serves them.
- **Use one chat model for every chat role.** `LLM_MODEL`, `LLM_FAST_MODEL` and
  `LLM_SUBAGENT_MODEL` default to the same model; each different one adds switches to every turn.
- **Vision**: a separate `LLM_VISION_MODEL` is one switch per paper (grouped by the worker); a
  multimodal chat model under the same name costs none.

On the client side the knobs are: `RERANK_MODEL` empty (no reranker: one model fewer per search,
the fused keyword + dense ranking stays), `EMBED_MODEL` empty (keyword-only search, no query
embeddings at all), `LLM_BACKGROUND_MAX_WAIT` (how long background work waits for chat turns),
`CHAT_VERIFY=0` (no verification pass; it uses the chat model, so it costs no switch when
`LLM_FAST_MODEL` equals `LLM_MODEL`).
