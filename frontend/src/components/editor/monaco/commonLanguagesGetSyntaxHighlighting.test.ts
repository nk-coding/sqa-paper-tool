import { describe, expect, it } from "vitest";

import { JSON_GRAMMAR, JSON_LANGUAGE } from "./json";
import { languageOf, type LanguageEntry } from "./options";
import { MORE_FILES, OWN_LANGUAGES } from "./ownGrammars";
import setup from "./setup.ts?raw";
import backendCode from "../../../../../backend/src/sqa_papers/sources/resolve/code.py?raw";
import { TEXTMATE_LANGUAGES } from "./textmateLanguages";

const contribution = Object.values(
    import.meta.glob<string>("/node_modules/monaco-editor/esm/vs/basic-languages/monaco.contribution.js", { query: "?raw", import: "default", eager: true }),
)[0];
const registers = import.meta.glob<string>("/node_modules/monaco-editor/esm/vs/languages/definitions/*/register.js", {
    query: "?raw",
    import: "default",
    eager: true,
});

/** The language registrations Monaco's basic-languages contribution makes, read from its sources. */
function basicLanguages(): LanguageEntry[] {
    const files = [...contribution.matchAll(/definitions\/([\w-]+)\/register\.js/g)].map(([, dir]) => registers[`/node_modules/monaco-editor/esm/vs/languages/definitions/${dir}/register.js`]);
    return files.flatMap((file) => file.split("registerLanguage(").slice(1)).map((src) => {
        const list = (key: string) => [...(src.match(new RegExp(`${key}: \\[([^\\]]*)\\]`))?.[1] ?? "").matchAll(/"([^"]+)"/g)].map((m) => m[1]);
        return { id: src.match(/id: "([^"]+)"/)![1], extensions: list("extensions"), filenames: list("filenames") };
    });
}

describe("common languages get syntax highlighting", () => {
    const registered: LanguageEntry[] = [...basicLanguages(), JSON_LANGUAGE, ...OWN_LANGUAGES, ...MORE_FILES, ...TEXTMATE_LANGUAGES];

    it("maps the usual source, config and doc files to a highlighted language", () => {
        const expected: Record<string, string> = {
            "scripts/eval.py": "python", "src/App.java": "java", "lib/a.ts": "typescript", "types.d.ts": "typescript",
            "web/app.js": "javascript", "main.c": "c", "solver.cpp": "cpp", "Program.cs": "csharp", "main.go": "go",
            "lib.rs": "rust", "run.sh": "shell", "ci.yml": "yaml", "config.yaml": "yaml", "README.md": "markdown",
            "data.json": "json", "tsconfig.jsonc": "json", "query.sql": "sql", "page.html": "html", "style.css": "css",
            "analysis.R": "r", "Dockerfile": "dockerfile", "notes.xml": "xml", "build.kt": "kotlin", "app.rb": "ruby",
            "index.php": "php", "model.scala": "scala", "plot.jl": "julia", "setup.ini": "ini", "Main.swift": "swift",
            "infra/main.tf": "hcl", "prod.tfvars": "hcl", "app.dart": "dart", "style.scss": "scss", "api.proto": "proto", "schema.graphql": "graphql",
            "build.gradle.kts": "kotlin", "setup.cfg": "ini", "run.zsh": "shell", "Eval.ipynb": "json",
            "pyproject.toml": "toml", "uv.lock": "toml", "analysis.m": "matlab", "parser.ml": "ocaml", "Main.hs": "haskell", "Makefile": "makefile",
            "CMakeLists.txt": "cmake", "flake.nix": "nix", "main.zig": "zig", "build.gradle": "groovy", "Jenkinsfile": "groovy", "App.vue": "vue",
            "solver.f90": "fortran", "fix.patch": "diff", ".env": "dotenv", "regress.do": "stata",
        };
        for (const [path, id] of Object.entries(expected)) expect(languageOf(path, registered), path).toBe(id);
    });

    it("knows every language the backend names for a code source", () => {
        const table = backendCode.split("def language")[0];
        const named = new Set([...table.matchAll(/"[\w.]+": "([\w-]+)"/g)].map((m) => m[1]));
        const known = [...registered.map((l) => l.id), "latex", "bibtex", "plaintext"];
        expect(named.size).toBeGreaterThan(50);
        expect([...named].filter((id) => !known.includes(id))).toEqual([]);
    });

    it("keeps LaTeX and BibTeX ours and unknown files plain", () => {
        expect(languageOf("main.tex", registered)).toBe("latex");
        expect(languageOf("refs.bib", registered)).toBe("bibtex");
        expect(languageOf("notes.txt", registered)).toBe("plaintext");
        expect(languageOf("Makefile.unknownext", registered)).toBe("plaintext");
        expect(languageOf(".py", registered)).toBe("plaintext");
    });

    it("registers the basic languages and JSON in the editor build", () => {
        expect(setup).toContain('import "monaco-editor/basic-languages/monaco.contribution.js"');
        for (const call of ["registerJson(monaco)", "registerOwnGrammars(monaco)", "registerTextmateLanguages(monaco)"]) expect(setup).toContain(call);
        const ids = basicLanguages().map((l) => l.id);
        for (const own of [...OWN_LANGUAGES, ...TEXTMATE_LANGUAGES]) expect(ids, "Monaco has a grammar of its own").not.toContain(own.id);
        expect(JSON_GRAMMAR.tokenizer.root.length).toBeGreaterThan(0);
    });
});
