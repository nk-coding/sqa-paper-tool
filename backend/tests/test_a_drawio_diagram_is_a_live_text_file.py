"""Guard: a draw.io diagram (``.drawio``, docs/develop/drawio.md) is uncompressed XML, so an
uploaded or pushed one becomes a live (Yjs) text document: the draw.io editor and the XML view share
it, agents edit it with the file tools, it is searchable and diffable. Its PDF stays a binary file."""

from __future__ import annotations

from sqa_papers.projects import paths, store

SOURCE = (
    b"<!-- export: figures/arch.pdf -->\n<mxfile>\n  <diagram id=\"p\" name=\"Page-1\">\n"
    b"    <mxGraphModel><root><mxCell id=\"0\" /></root></mxGraphModel>\n  </diagram>\n</mxfile>\n"
)


def test_a_drawio_file_is_stored_as_text():
    assert paths.is_text_name("figures/architecture.drawio")
    assert store.as_text("figures/architecture.drawio", SOURCE) == SOURCE.decode()
    assert paths.mime_for("figures/architecture.drawio", "text") == "application/vnd.jgraph.mxfile"
