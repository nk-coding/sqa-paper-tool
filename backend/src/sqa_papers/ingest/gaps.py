"""What a paper's analysis lacks because GROBID did not run on it (docs/develop/ingest.md, "A partial
analysis").

GROBID gives the section structure, the parsed bibliography and the in-text citations; without it the
analysis has the text layer's sentences and Docling's figures, tables and equations, but none of those
three. Such a paper is still ``ready`` (worth having), so the gap is told wherever the paper is shown: a
pill in the literature list, a notice in the reader's structure panel, ``missing_layers`` and a ``note``
in the agent tools. It is derived from what the analysis recorded (``papers.metadata.ingest.sources``),
so a re-analysis with GROBID clears it and papers analysed before this rule are covered too.
"""

from __future__ import annotations

WITHOUT_GROBID = ("sections", "references", "citations")

# SQL twin of ``missing_layers`` over a paper row ``p`` (``ingest.reanalysis.partial``).
PARTIAL_SQL = ("p.state = 'ready' AND jsonb_typeof(p.metadata->'ingest'->'sources') = 'array' "
               "AND NOT (p.metadata->'ingest'->'sources') ? 'grobid'")


def missing_layers(paper: dict) -> list[str]:
    """The layers the current analysis of a ready ``paper`` lacks; [] for a complete analysis, a paper
    not analysed yet, and one whose analysis recorded no sources."""
    if paper.get("state") != "ready":
        return []
    sources = ((paper.get("metadata") or {}).get("ingest") or {}).get("sources")
    if not isinstance(sources, list) or "grobid" in sources:
        return []
    return list(WITHOUT_GROBID)


def note(paper: dict) -> str | None:
    """One sentence for an agent or a reader about what is missing and why; None when nothing is."""
    if not missing_layers(paper):
        return None
    return (f"Partial analysis: {_why(paper)}, so this paper has no section structure, parsed references or "
            "in-text citations; its sentences, figures and tables are there. An admin can re-analyse it.")


def _why(paper: dict) -> str:
    warnings = ((paper.get("metadata") or {}).get("ingest") or {}).get("warnings") or []
    reason = next((w for w in warnings if isinstance(w, str) and w.startswith("grobid:")), None)
    if reason is None:
        return "GROBID did not run"
    if any(s in reason for s in ("unreachable", "not reachable", "busy (503)")):
        return "GROBID was unreachable"
    return "GROBID could not read the PDF"
