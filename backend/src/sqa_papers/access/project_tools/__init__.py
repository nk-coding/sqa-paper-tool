"""Project tools for external agents beyond the core set in :mod:`sqa_papers.access.tools`, so a
project-token agent can do every writing step a member can (docs/develop/agent-parity.md).

Importing the package registers the tools in ``access.tools.TOOLS`` (MCP and REST alike)."""

from . import files, groups, history, literature, output, papers, review  # noqa: F401 - registers the tools
