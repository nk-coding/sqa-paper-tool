"""``code``: any UTF-8 text file up to 2 MB (an upload or a project file), cited by lines.

The language comes from the extension and only names the format (highlighting in the viewer); the
tool never executes, imports, builds or language-serves a source.
"""

from __future__ import annotations

from . import Prepared, register
from .lines import LinesResolver

LANGUAGES = {
    "py": "python", "ipynb": "json", "r": "r", "jl": "julia", "m": "matlab", "js": "javascript",
    "mjs": "javascript", "ts": "typescript", "tsx": "typescript", "jsx": "javascript", "java": "java",
    "kt": "kotlin", "scala": "scala", "c": "c", "h": "c", "cc": "cpp", "cpp": "cpp", "hpp": "cpp",
    "cs": "csharp", "go": "go", "rs": "rust", "rb": "ruby", "php": "php", "swift": "swift",
    "sh": "shell", "bash": "shell", "zsh": "shell", "ps1": "powershell", "sql": "sql", "hs": "haskell",
    "ml": "ocaml", "lua": "lua", "pl": "perl", "tex": "latex", "bib": "bibtex", "md": "markdown",
    "yaml": "yaml", "yml": "yaml", "toml": "toml", "ini": "ini", "cfg": "ini", "json": "json",
    "xml": "xml", "html": "html", "css": "css", "dockerfile": "dockerfile", "makefile": "makefile",
    "txt": "plaintext", "log": "plaintext", "csv": "plaintext", "tsv": "plaintext",
}


def language(name: str) -> str:
    base = (name or "").rsplit("/", 1)[-1].lower()
    if base in ("dockerfile", "makefile"):
        return base
    ext = base.rsplit(".", 1)[-1] if "." in base else ""
    return LANGUAGES.get(ext, "plaintext")


class CodeResolver(LinesResolver):
    kind = "code"
    max_bytes = 2 * 1024 * 1024

    def prepare(self, data: bytes, name: str) -> Prepared:
        _text, prepared = self.prepare_text(data, name, "text/plain; charset=utf-8", language(name))
        return prepared


register(CodeResolver())
