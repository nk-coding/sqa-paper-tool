"""``code``: any UTF-8 text file up to 2 MB (an upload or a project file), cited by lines.

The language comes from the file name and only names the format; the browser highlights by the same file
name (``frontend/src/components/editor/monaco/setup.ts``), with this as its fallback. The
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
    "tf": "hcl", "tfvars": "hcl", "hcl": "hcl", "dart": "dart", "scss": "scss", "less": "less",
    "graphql": "graphql", "gql": "graphql", "proto": "proto", "ex": "elixir", "exs": "elixir",
    "clj": "clojure", "fs": "fsharp", "fsx": "fsharp", "vb": "vb", "pas": "pascal", "sol": "sol",
    "tcl": "tcl", "cjs": "javascript", "mts": "typescript", "cts": "typescript", "kts": "kotlin",
    "cxx": "cpp", "hxx": "cpp", "hh": "cpp", "mli": "ocaml", "mk": "makefile", "cmake": "cmake",
    "nix": "nix", "zig": "zig", "groovy": "groovy", "gradle": "groovy", "vue": "vue", "svelte": "svelte",
    "astro": "astro", "erl": "erlang", "hrl": "erlang", "f90": "fortran", "f95": "fortran",
    "lisp": "common-lisp", "lean": "lean", "cr": "crystal", "vhd": "vhdl", "vhdl": "vhdl", "awk": "awk",
    "fish": "fish", "jsonnet": "jsonnet", "prisma": "prisma", "feature": "gherkin", "do": "stata",
    "sas": "sas", "gleam": "gleam", "nu": "nushell", "asm": "asm", "diff": "diff", "patch": "diff",
    "txt": "plaintext", "log": "plaintext", "csv": "plaintext", "tsv": "plaintext",
}

FILE_NAMES = {"dockerfile": "dockerfile", "makefile": "makefile", "cmakelists.txt": "cmake",
              "jenkinsfile": "groovy"}


def language(name: str) -> str:
    base = (name or "").rsplit("/", 1)[-1].lower()
    if base in FILE_NAMES:
        return FILE_NAMES[base]
    ext = base.rsplit(".", 1)[-1] if "." in base else ""
    return LANGUAGES.get(ext, "plaintext")


class CodeResolver(LinesResolver):
    kind = "code"
    max_bytes = 2 * 1024 * 1024

    def prepare(self, data: bytes, name: str) -> Prepared:
        _text, prepared = self.prepare_text(data, name, "text/plain; charset=utf-8", language(name))
        return prepared


register(CodeResolver())
