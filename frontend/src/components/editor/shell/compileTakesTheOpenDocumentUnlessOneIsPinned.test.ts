import { describe, expect, it } from "vitest";
import { computed, ref } from "vue";
import { extractStructure } from "../latex/extract";
import { compileRoot, type OutlineSource } from "../latex/outline";
import { useCompileTarget } from "./compileTarget";

/**
 * *Compile* builds the document the open file is or belongs to (docs/guide/writing-compile.md,
 * "Compile targets"); a document pinned in the menu wins; without a document for the file the one shown stays.
 */
const DOC = (...inputs: string[]) => `\\documentclass{article}\n\\begin{document}\n${inputs.map((i) => `\\input{${i}}`).join("\n")}\n\\end{document}\n`;
const FILES: Record<string, string> = {
    "main.tex": DOC("sections/intro", "sections/shared"),
    "poster.tex": DOC("sections/shared", "sections/poster-only"),
    "sections/intro.tex": "Intro.",
    "sections/shared.tex": "Shared.",
    "sections/poster-only.tex": "Poster.",
    "sections/orphan.tex": "Nobody inputs me. % \\documentclass{article}",
};
const sources: OutlineSource[] = Object.entries(FILES).map(([path, text]) => ({ fileId: path, path, structure: extractStructure(text) }));
const root = (open: string | null, shown = "main.tex") => compileRoot(sources, "main.tex", open, shown);

describe("the root document of the open file", () => {
    it("is the file itself when it has its own \\documentclass", () => {
        expect(root("poster.tex")).toBe("poster.tex");
        expect(root("main.tex", "poster.tex")).toBe("main.tex");
    });

    it("is the document that inputs it, the one shown before the main file", () => {
        expect(root("sections/poster-only.tex")).toBe("poster.tex");
        expect(root("sections/shared.tex")).toBe("main.tex");
        expect(root("sections/shared.tex", "poster.tex")).toBe("poster.tex");
        expect(root("sections/intro.tex", "poster.tex")).toBe("main.tex");
    });

    it("is none for a file no document inputs, and without an open .tex file", () => {
        expect(root("sections/orphan.tex")).toBeNull();
        expect(root(null)).toBeNull();
        expect(root("refs.bib")).toBeNull();
    });
});

function setup(open: string | null) {
    const chosen = ref<string | null>(null), pinned = ref<string | null>(null), openPath = ref(open);
    const paths = ref<string[] | null>(Object.keys(FILES));
    const c = useCompileTarget({
        chosen, pinned, mainPath: ref("main.tex"), paths: computed(() => paths.value),
        openDocument: async () => root(openPath.value, c.target.value),
    });
    /** A click on Compile, as session.ts does it. */
    const compile = async () => {
        c.show(await c.next());
        return c.target.value;
    };
    return { c, chosen, pinned, paths, openPath, compile };
}

describe("a click on Compile", () => {
    it("takes the open document; opening a file alone does not change what is shown", async () => {
        const s = setup("main.tex");
        expect(await s.compile()).toBe("main.tex");
        s.openPath.value = "poster.tex";
        expect(s.c.target.value).toBe("main.tex");
        expect(await s.compile()).toBe("poster.tex");
    });

    it("stays with the document shown when the open file has none", async () => {
        const s = setup("poster.tex");
        await s.compile();
        s.openPath.value = "sections/orphan.tex";
        expect(await s.compile()).toBe("poster.tex");
    });

    it("takes the pinned document whatever is open, until it is unpinned or gone", async () => {
        const s = setup("main.tex");
        s.c.pin("poster.tex");
        expect(await s.compile()).toBe("poster.tex");
        s.c.pin(null);
        expect(s.c.target.value).toBe("poster.tex"); // the next compile moves on
        expect(await s.compile()).toBe("main.tex");
        s.c.pin("poster.tex");
        s.paths.value = ["main.tex"];
        expect(s.c.pinnedTarget.value).toBeNull();
        expect(await s.compile()).toBe("main.tex");
    });
});
