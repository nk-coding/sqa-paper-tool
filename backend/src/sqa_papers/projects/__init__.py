"""Writing projects: store (projects, members, file tree), access (members, share links,
agent tokens), events (NOTIFY project_events → SSE), materialize (live sources).

Text content lives in Yjs documents owned by ``sqa_papers.ydocs``; this package only keeps
the file tree and calls ``ydocs.service`` for text. See docs/CONTRACTS-WRITING.md (stream A).
"""
