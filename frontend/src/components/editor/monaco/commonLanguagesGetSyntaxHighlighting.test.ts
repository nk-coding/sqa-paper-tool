import { describe, expect, it } from "vitest";

import { JSON_GRAMMAR, JSON_LANGUAGE } from "./json";
import { languageOf, type LanguageEntry } from "./options";
import setup from "./setup.ts?raw";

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
    const registered = [...basicLanguages(), JSON_LANGUAGE];

    it("maps the usual source, config and doc files to a highlighted language", () => {
        const expected: Record<string, string> = {
            "scripts/eval.py": "python", "src/App.java": "java", "lib/a.ts": "typescript", "types.d.ts": "typescript",
            "web/app.js": "javascript", "main.c": "c", "solver.cpp": "cpp", "Program.cs": "csharp", "main.go": "go",
            "lib.rs": "rust", "run.sh": "shell", "ci.yml": "yaml", "config.yaml": "yaml", "README.md": "markdown",
            "data.json": "json", "tsconfig.jsonc": "json", "query.sql": "sql", "page.html": "html", "style.css": "css",
            "analysis.R": "r", "Dockerfile": "dockerfile", "notes.xml": "xml", "build.kt": "kotlin", "app.rb": "ruby",
            "index.php": "php", "model.scala": "scala", "plot.jl": "julia", "setup.ini": "ini", "Main.swift": "swift",
        };
        for (const [path, id] of Object.entries(expected)) expect(languageOf(path, registered), path).toBe(id);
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
        expect(setup).toContain("registerJson(monaco)");
        expect(JSON_GRAMMAR.tokenizer.root.length).toBeGreaterThan(0);
    });
});
