import { describe, expect, it } from "vitest";

import { bibKeyMarkdown } from "./bib";
import { CITE_HOVER_TRUST, OPEN_PAPER_COMMAND, citeMarkdown } from "./hover";
import type { BibEntry, LatexProject } from "./project";

/** A .bib path another member chose: a trusted Monaco hover would turn it into a clickable command. */
const EVIL_PATH = "refs/[Accept](command:sqa.suggestion.accept?%5B%22s1%22%5D).bib";

function project(entries: Record<string, Partial<BibEntry>>): LatexProject {
    return {
        ctx: { projectId: "p1" },
        bibEntry: (key: string) => entries[key] as BibEntry | undefined,
    } as unknown as LatexProject;
}

/** An unescaped `[` or `]` (no backslash before it) could open a Markdown link. */
const RAW_BRACKET = /(?<!\\)[[\]]/;

describe("the bib hover escapes file paths and keys (M11c, ADR 3 §12)", () => {
    it("shows a shadowing file's path as text, never as a link", () => {
        const out = bibKeyMarkdown(project({ k: { bib_path: EVIL_PATH } }), "refs/main.bib", "k");
        expect(out).not.toMatch(RAW_BRACKET);
        expect(out).not.toMatch(/(?<!\\)\(command:/);
        expect(out.replace(/\\(.)/g, "$1")).toContain(EVIL_PATH);
    });

    it("keeps a key with a backtick from ending its code span", () => {
        const out = bibKeyMarkdown(project({ "a`[x](command:y)": { bib_path: "other.bib" } }), "main.bib", "a`[x](command:y)");
        expect(out).not.toMatch(RAW_BRACKET);
        expect(citeMarkdown(project({}), "b`[x](command:y)", undefined)).not.toMatch(RAW_BRACKET);
    });

    it("trusts only the open-paper command", () => {
        expect(CITE_HOVER_TRUST).toEqual({ enabledCommands: [OPEN_PAPER_COMMAND] });
    });
});
