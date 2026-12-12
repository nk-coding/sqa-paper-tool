"""Git bridge: every writing project is projected into a bare repository.

- ``repo``: location, creation and low-level access of ``DATA_DIR/git/<project_id>.git``.
- ``snapshot``: commit the live state (Yjs documents + binaries) with git plumbing.
- ``apply``: merge a pushed ``old..new`` range back into the live documents.
- ``history``: log, diff, file at commit, restore and named versions (tags ``v/<n>``).
- ``smart_http``: ``git http-backend`` as a CGI subprocess behind FastAPI.
- ``jobs``: ``git_snapshot`` / ``git_apply_push`` handlers and the idle sweeper.

Invariant: ``projects.git_head`` is the newest commit whose tree equals the live state as
of ``projects.git_synced_upto``. If ``refs/heads/main`` differs from it, a push has landed
that is not applied yet and snapshots wait.
"""
