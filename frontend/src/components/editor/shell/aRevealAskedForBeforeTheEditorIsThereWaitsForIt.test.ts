import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import { createPinia, setActivePinia } from "pinia";
import type { EditorLayout } from "@/lib/writing/prefs";
import type { EditorFile } from "@/lib/writing/types";
import { useNavigation } from "./navigation";
import { EditorRegistry, type OpenEditor } from "./registry";
import { STABLE_FRAMES } from "./reveal";

// A text of 4 lines of 50 characters: offset o is on line 1 + o / 50.
const model = {
    getValueLength: () => 200,
    getPositionAt: (o: number) => ({ lineNumber: 1 + Math.floor(o / 50), column: 1 + (o % 50) }),
    getLineCount: () => 4,
    getLineMaxColumn: () => 51,
    getOffsetAt: (p: { lineNumber: number; column: number }) => (p.lineNumber - 1) * 50 + p.column - 1,
};

/** A Monaco editor as far as a reveal sees it: on screen or not, its size, what it was asked to do. */
function fakeEditor() {
    const screen = { shown: false, height: 0 };
    const calls: string[] = [];
    const editor = {
        getModel: () => model,
        getDomNode: () => ({ isConnected: true, getClientRects: () => (screen.shown ? [{}] : []) }),
        getLayoutInfo: () => ({ width: 600, height: screen.height }),
        setSelection: (s: { selectionStartLineNumber: number; positionLineNumber: number }) =>
            calls.push(`select ${s.selectionStartLineNumber}-${s.positionLineNumber} at height ${screen.height}`),
        revealRangeInCenterIfOutsideViewport: () => calls.push("reveal"),
        focus: () => calls.push("focus"),
    };
    return { editor, screen, calls };
}

const FILE: EditorFile = { id: "f1", path: "main.tex", kind: "text" } as EditorFile;
/** Frames run on timers here: enough of them for a size to count as settled. */
const frames = async (n = STABLE_FRAMES + 2) => {
    for (let i = 0; i < n; i++) await vi.advanceTimersByTimeAsync(16);
};

describe("a reveal asked for before the editor is there waits for it", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "requestAnimationFrame", "Date"] });
    });
    afterEach(() => vi.useRealTimers());

    it("waits for the file list, the editor area, the editor, its text and its layout, then selects and centres the passage", async () => {
        const files = ref<EditorFile[]>([]);
        const opened: string[] = [];
        let areaShown = 0;
        const registry = new EditorRegistry("me");
        const nav = useNavigation({
            files, registry, layout: ref<EditorLayout>("pdf"),
            tabs: { open: (id: string) => void opened.push(id) },
            pdfWindow: { detached: ref(false), focusWindow: () => undefined },
            showEditorArea: async () => void areaShown++,
        });

        // Cold start: Verify asks before the project's files have arrived.
        nav.openFile("f1", { from: 120, to: 140 }, { pdf: true });
        await vi.advanceTimersByTimeAsync(1000);
        expect(opened).toEqual([]);

        files.value = [FILE];
        await vi.advanceTimersByTimeAsync(0);
        expect(areaShown).toBe(1);
        expect(opened).toEqual(["f1"]);

        // The editor is created (hidden, text not synced yet): nothing is revealed in it yet.
        const { editor, screen, calls } = fakeEditor();
        let synced!: () => void;
        registry.register("f1", { editor, ytext: {}, awareness: null, synced: new Promise<void>((r) => (synced = r)) } as unknown as OpenEditor);
        await frames();
        expect(calls).toEqual([]);
        synced();
        await frames();
        expect(calls).toEqual([]);

        // Shown, but still growing (panels open around it): the reveal waits until the size holds.
        screen.shown = true;
        screen.height = 5;
        await vi.advanceTimersByTimeAsync(16);
        screen.height = 400;
        await vi.advanceTimersByTimeAsync(16);
        screen.height = 780;
        expect(calls).toEqual([]);
        await frames();
        expect(calls).toEqual(["select 3-3 at height 780", "reveal", "focus"]);
        // …and the PDF follows the passage's line.
        expect(nav.pdfRequest.value).toMatchObject({ path: "main.tex", line: 3 });
    });

    it("gives up waiting for a layout that never comes and reveals anyway", async () => {
        const files = ref<EditorFile[]>([FILE]);
        const registry = new EditorRegistry("me");
        const nav = useNavigation({
            files, registry, layout: ref<EditorLayout>("both"), tabs: { open: () => undefined },
            pdfWindow: { detached: ref(false), focusWindow: () => undefined }, showEditorArea: async () => undefined,
        });
        const { editor, calls } = fakeEditor();
        registry.register("f1", { editor, ytext: {}, awareness: null, synced: Promise.resolve() } as unknown as OpenEditor);
        nav.openFile("f1", { line: 2 });
        await vi.advanceTimersByTimeAsync(6000);
        expect(calls[0]).toBe("select 2-2 at height 0");
        expect(nav.pdfRequest.value).toBeNull(); // no `pdf`: the PDF stays where it is
    });
});
