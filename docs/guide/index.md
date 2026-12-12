# Introduction

In SQA Paper Tool the **project** is the unit: it holds its literature (the papers), an
optional LaTeX manuscript, chats, reports, claims, comments and agent tokens. Each PDF is
analysed once for the whole house into **items**: sections, sentences, figures, tables, equations and references, each
with an address such as `arxiv:2401.01234#fig:3` and its position on the page.

Three ways to work with it:

- **In the browser** — per project the [Literature](./related-work) with reader and
  structure panel, a [chat](./chat) that writes reports with verifiable citations, and
  the manuscript.
- **From an external agent** — Claude Code, Codex, Cursor, OpenCode, Pi or any MCP client
  ([connect](../agents/connect)) asks for a figure, a passage or a
  claim check with a token of the project (it sees only that project). It may read the project's
  open papers whole; confidential ones only in capped excerpts.
- **From scripts** — the same tools as REST under `/api/v1/agent/`.

Papers belong to the projects that hold them; a paper that is already in the house is
offered for reuse when you add it, without revealing where it came from. Chats are
private; reports are shared with the project.

> Status: under construction. Pages mark features that are not built yet as *planned*.
