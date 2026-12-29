import { afterEach, describe, expect, it, vi } from "vitest";
import { ref, shallowRef } from "vue";
import * as Y from "yjs";
import type { EditorContext, EditorFile } from "@/components/editor/context";
import { EditorRegistry, type OpenEditor } from "../shell/registry";
import { emptyStructure } from "./structure";
import { latexProject } from "./project";

vi.mock("./parseClient", async () => {
    const { extractStructure } = await import("./extract");
    return { parseLatex: async (text: string) => extractStructure(text) };
});

/** The editor publishes a first parse of its still empty model; Compile must not take the file for a fragment. */
const file = (id: string, path: string) => ({ id, path, kind: "text", updated_at: "1" }) as EditorFile;

function project() {
    const files = ref([file("m", "main.tex"), file("p", "poster.tex")]);
    const text = new Y.Doc().getText("content");
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify("\\documentclass{article}"), { headers: { "content-type": "application/json" } })));
    const ctx = {
        projectId: "p1", files, activeFileId: ref("p"), mainPath: ref("main.tex"), shareToken: null, guestName: ref(null), lastBuild: shallowRef(null),
        onEvent: () => () => undefined, getEditor: (id: string) => (id === "p" ? {} : null), getYText: (id: string) => (id === "p" ? text : null),
    } as unknown as EditorContext;
    return { index: latexProject(ctx), text, files };
}
afterEach(() => vi.unstubAllGlobals());

describe("compiling right after opening a file", () => {
    it("reads the open file's live text, not the empty parse of its first moment", async () => {
        const { index, text, files } = project();
        index.setFromEditor(files.value[1], emptyStructure(0));
        expect(await index.openDocument("main.tex")).toBeNull(); // nothing arrived: no document known
        text.insert(0, "\\documentclass{article}\n\\begin{document}Poster\\end{document}");
        expect(await index.openDocument("main.tex")).toBe("poster.tex");
    });

    it("waits for the open editors to sync, but not for ever", async () => {
        const registry = new EditorRegistry("me");
        let arrive = () => {};
        registry.register("p", { awareness: null, synced: new Promise<void>((r) => (arrive = r)) } as unknown as OpenEditor);
        let done = false;
        const waiting = registry.synced(5000).then(() => (done = true));
        await new Promise((r) => setTimeout(r, 10));
        expect(done).toBe(false);
        arrive();
        await waiting;
        registry.register("q", { awareness: null, synced: new Promise<void>(() => {}) } as unknown as OpenEditor);
        await registry.synced(10);
    });
});
