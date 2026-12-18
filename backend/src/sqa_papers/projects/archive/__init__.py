"""Project archives: a whole project exported to one file and imported again as a new project, on this
instance or another (ADR 8; docs/develop/project-archive.md).

- ``tables``: what travels (and what stays, with the reason); ``catalogue``: the live schema.
- ``export``: the zip (tables as JSON lines, blobs, people, git bundle, manifest, signature).
- ``reading``: opening an untrusted archive; ``importing``, ``rows``, ``idmap``, ``hooks``, ``people``,
  ``fingerprints``: the import.
- ``service``: the worker jobs ``project_export`` / ``project_import`` and their files.
"""
