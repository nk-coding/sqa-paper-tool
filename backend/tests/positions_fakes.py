"""Fakes for the position-build guards: a compile service whose ordinary build returns ``real`` and whose
background (shadow) build returns ``shadow`` plus a position record for every marker in the sources it
was sent (``\\sqaPOS{n}``/``\\sqaPOE{n}``), or declines (``client.Busy``) ``busy`` times first."""

from __future__ import annotations

import gzip
import re

from pdf_writer import stacked, text_pdf

from sqa_papers.builds import client, positions

MARK = re.compile(rb"\\sqaPO[SE]\{(\d+)\}")
SYNCTEX = gzip.compress(b"SyncTeX Version:1\nInput:1:main.tex\n")
PAGE_H = 842.0
SENTENCE = "Transformers replace recurrence with attention everywhere."


def pdf(lines: list[str], dy: float = 0.0, pages: int = 1) -> bytes:
    """A PDF with ``lines`` of text on every page (``dy`` moves them down)."""
    return text_pdf([stacked(72, 100 + dy, lines, 14)] * pages, size=(595, PAGE_H))


REAL = pdf(["Introduction", SENTENCE])


class FakeCompiler:
    def __init__(self, real: bytes = REAL, shadow: bytes | None = None, busy: int = 0):
        self.real, self.shadow, self.busy = real, real if shadow is None else shadow, busy
        self.calls: list[tuple[str, bool]] = []

    def __call__(self, project_id, engine, main, sources, timeout, background=False):
        self.calls.append((project_id, background))
        result = {"status": "success", "exit_code": 0, "duration_ms": 10, "latexmk_output": ""}
        if not background:
            return result, {"output.pdf": self.real, "output.synctex.gz": SYNCTEX}
        if self.busy:
            self.busy -= 1
            raise client.Busy("compile service refused (429): busy")
        numbers = sorted({int(m.group(1)) for data in sources.values() for m in MARK.finditer(data)})
        sp = positions.SP_PER_BP
        records = "".join(f"{n} 1 {(72 + n) * sp:.0f} {(PAGE_H - 114) * sp:.0f} 12.0pt\n" for n in numbers)
        return result, {"output.pdf": self.shadow, "output.sqapos": records.encode()}


def project_with_thread(owner, pid: str) -> tuple[str, str]:
    """Add ``SENTENCE`` to the introduction and a comment thread on it; ``(file id, anchor id)``."""
    files = {f["path"]: f for f in owner.get(f"/api/projects/{pid}/files").json()}
    intro = files["sections/introduction.tex"]["id"]
    text = owner.get(f"/api/projects/{pid}/files/{intro}/raw").text + f"\n{SENTENCE}\n"
    assert owner.post(f"/api/projects/{pid}/files/upload", data={"path": "sections/introduction.tex"},
                      files={"file": ("introduction.tex", text.encode())}).status_code < 300
    start = text.index(SENTENCE)
    thread = owner.post(f"/api/projects/{pid}/threads", json={
        "file_id": intro, "start": start, "end": start + len(SENTENCE), "body": "Source?"})
    assert thread.status_code == 201, thread.text
    return intro, thread.json()["anchor"]["id"]
