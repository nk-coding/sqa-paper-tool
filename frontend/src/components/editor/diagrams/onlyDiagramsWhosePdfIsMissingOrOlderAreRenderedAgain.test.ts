import { describe, expect, it } from "vitest";
import type { EditorFile } from "@/lib/writing/types";
import { staleDiagrams } from "./sweep";

/**
 * The shell's sweep (`sweep.ts`) renders a diagram again only when its PDF (named by the header,
 * else beside it) is missing or older than the source; no target, other files and skipped
 * versions are left alone.
 */
const file = (path: string, kind: EditorFile["kind"], updated_at: string): EditorFile => ({
    id: path, path, kind, size: null, mime: null, generated: null, updated_at,
});

describe("stale diagram sweep", () => {
    const sources: Record<string, string> = {
        "a.hyl": "// export: figures/a.pdf\nclassDiagram {}\n",
        "b.hyl": "classDiagram {}\n",
        "c.hyl": "// export: none\nclassDiagram {}\n",
        "d.hyl": "classDiagram {}\n",
    };
    const files = [
        file("a.hyl", "text", "2026-12-14T10:00:00Z"),
        file("figures/a.pdf", "binary", "2026-12-14T09:00:00Z"), // older than a.hyl
        file("b.hyl", "text", "2026-12-14T10:00:00Z"), // b.pdf missing
        file("c.hyl", "text", "2026-12-14T10:00:00Z"), // export off
        file("d.hyl", "text", "2026-12-14T10:00:00Z"),
        file("d.pdf", "binary", "2026-12-14T11:00:00Z"), // fresh
        file("main.tex", "text", "2026-12-14T12:00:00Z"),
    ];
    const read = async (f: EditorFile) => sources[f.path];

    it("picks the diagrams whose PDF is missing or older than the source", async () => {
        const stale = await staleDiagrams(files, read);
        expect(stale.map((d) => d.file.path)).toEqual(["a.hyl", "b.hyl"]);
        expect(stale[0].source).toBe(sources["a.hyl"]);
    });

    it("leaves out versions it was told to skip (a source that did not render)", async () => {
        const stale = await staleDiagrams(files, read, new Set(["a.hyl@2026-12-14T10:00:00Z"]));
        expect(stale.map((d) => d.file.path)).toEqual(["b.hyl"]);
    });
});
