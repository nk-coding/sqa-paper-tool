"""Project sources (ADR 2, docs/develop/claim-verification.md "Sources"): evidence beyond papers.

- :mod:`.address` parses ``src:<key>@<version>#<selector>`` and the ``file:<path>#…`` alias;
- :mod:`.model` stores sources and their immutable, content-hashed versions (bytes in ``blobs``);
- :mod:`.resolve` has one resolver per kind (``code``, ``note``, ``html``, ``data``);
- :mod:`.number_check` compares a sentence's numbers with cited data (pure);
- :mod:`.evidence` is ``claim_source_evidence`` (attach, detach, the union items, fingerprint keys);
- :mod:`.follow` moves evidence onto a new head version (or marks it lost);
- :mod:`.project_files` snapshots project files cited as sources;
- :mod:`.service` holds the operations the REST routes, agent tools and project chat share;
- :mod:`.artefacts` publishes HTML artefacts and builds the sandboxed viewer's payload.
"""
