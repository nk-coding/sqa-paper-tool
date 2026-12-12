import { describe, expect, it } from "vitest";

/**
 * A row in a list shows its focus as the 1 px inset line of `row-focus` (index.css), never as
 * the 3 px button ring: on a row the ring is a thick grey box inside the row, and an arrow key
 * after a click is all it takes to see it. Rows are marked `data-row` (lib/rowList.ts).
 */
const sources = import.meta.glob<string>("/src/**/*.vue", { query: "?raw", import: "default", eager: true });

/** The opening tag that starts at `start`, quotes respected (handlers hold `=>`). */
function tagAt(src: string, start: number): string {
    let quote: string | null = null;
    for (let i = start; i < src.length; i++) {
        const c = src[i];
        if (quote) quote = c === quote ? null : quote;
        else if (c === '"' || c === "'") quote = c;
        else if (c === ">") return src.slice(start, i + 1);
    }
    return src.slice(start);
}

/** Every opening tag in a file's template carrying the attribute `attr` (exactly). */
function tagsWith(src: string, attr: string): string[] {
    const template = src.slice(src.indexOf("<template"));
    const re = new RegExp(`\\s${attr}(?=[\\s>/=])`, "g");
    return [...template.matchAll(re)].map((m) => tagAt(template, template.lastIndexOf("<", m.index)));
}

const rows = Object.entries(sources).flatMap(([file, src]) => tagsWith(src, "data-row").map((tag) => ({ file, tag })));
const mains = Object.entries(sources).flatMap(([file, src]) => tagsWith(src, "data-row-main").map((tag) => ({ file, tag })));

describe("list rows", () => {
    it("are marked in the lists that walk with the arrows", () => {
        const files = new Set(rows.map((r) => r.file.replace(/^.*\//, "")));
        for (const f of ["PaperRow.vue", "QueueList.vue", "ProjectSearch.vue", "ProjectsView.vue", "ChatList.vue", "StructurePanel.vue", "CommitRow.vue"]) {
            expect(files, f).toContain(f);
        }
    });

    it.each(rows.map((r) => [r.file, r.tag]))("in %s wear row-focus: %s", (_file, tag) => {
        expect(tag).toMatch(/\brow-focus\b/);
    });

    it("never wear the button ring, neither the row nor its main link", () => {
        const ringed = [...rows, ...mains].filter((r) => /focus-visible:ring-(?!0)/.test(r.tag));
        expect(ringed.map((r) => `${r.file}: ${r.tag}`)).toEqual([]);
    });

    it("include the file tree's rows, which have their own keys but the same look", () => {
        const tree = Object.entries(sources).find(([f]) => f.endsWith("/tree/FileTreeNode.vue"))![1];
        expect(tree).toMatch(/\brow-focus\b/);
        expect(tree).not.toMatch(/focus-visible:ring-(?!0)/);
    });
});
