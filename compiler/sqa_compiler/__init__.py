"""SQA Paper Tool LaTeX compile service (stdlib only; runs in the TeX Live image).

See ``server.py`` for the HTTP API and ``sandbox.py`` for the bwrap/prlimit sandbox; ``k8s.py`` runs
each build in a pod of its own (``runner.py`` is the pod's side).
"""

__version__ = "0.0.0-dev"  # the release tag in released images (scripts/stamp-version.sh)
