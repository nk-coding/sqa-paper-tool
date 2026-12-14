"""Guard: a HyLiMo diagram (``.hyl``, docs/develop/hylimo.md) is SyncScript text, so an uploaded or
pushed one becomes a live (Yjs) text document like a ``.tex`` file: editable in the hybrid editor,
by agents' file tools, searchable, diffable. Its PDF stays a binary file."""

from __future__ import annotations

from sqa_papers.projects import paths, store

SOURCE = b'// export: figures/arch.pdf\nclassDiagram {\n    class("Paper")\n}\n'


def test_a_hyl_file_is_stored_as_text():
    assert paths.is_text_name("figures/architecture.hyl")
    assert store.as_text("figures/architecture.hyl", SOURCE) == SOURCE.decode()
    assert paths.mime_for("figures/architecture.hyl", "text") == "text/x-hylimo"


def test_its_pdf_stays_binary():
    assert not paths.is_text_name("figures/arch.pdf")
    assert store.as_text("figures/arch.pdf", b"%PDF-1.3\n") is None
