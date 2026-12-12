"""Item access for agents and the UI: resolution, structure, search, exposure caps, audit, verify.

Every external-agent entry point (REST mirror, MCP) goes through :mod:`.tools`, which
applies the invariants from CLAUDE.md: confidential papers are invisible to tokens,
responses are capped, budgets are charged and every call is audited.
"""
