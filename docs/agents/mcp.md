<!--
  This page is the guide the server hands to agents (MCP tool get_agent_guide, resource
  sqa://agent-guide, GET /api/v1/agent/guide). Its one source ships with the backend:
  backend/src/sqa_papers/agent_guide/guide.md. Edit it there; the include below keeps this page
  identical (guard: backend/tests/test_the_agent_guide_has_one_source.py).
-->
<!--@include: ../../backend/src/sqa_papers/agent_guide/guide.md-->

## More for people

- Client configs for Claude Code, Codex, Cursor, OpenCode, Pi and others: [Connect your agent](connect);
  Claude Code in a VM next to the code a paper is about: [Claude Code in a VM](claude-code).
- What is deliberately left to people, and why: [Agent parity](../develop/agent-parity).
- How people review the claims agents link: [Verifying claims](../guide/verifying-claims); how source
  evidence (code, notes) is versioned, followed and judged: [Claim verification → Sources](../develop/claim-verification#sources).
- Caps, budget and audit in detail: [Agent API and exposure limits](../develop/agent-api).
