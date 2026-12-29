import { beforeEach, describe, expect, it, vi } from "vitest";
import { computed, effectScope, nextTick, ref } from "vue";
import type { EditorFile } from "@/lib/writing/types";
import { loadPrefs, savePrefs } from "@/lib/writing/prefs";
import { MAX_OPEN_FOLDERS, useOpenFolders } from "./openFolders";
import { useFileTree } from "./useFileTree";

const file = (path: string): EditorFile => ({ id: path, path, kind: "text", size: null, mime: null, generated: null, updated_at: "" });
const FILES = ["main.tex", "sections/intro.tex", "sections/old/a.tex", "figures/plot.tex"].map(file);

/** The tree of a project as a (re)loaded page builds it, with `active` as the open file. */
function openTree(active: string | null, projectId = "p1") {
    const activeFileId = ref(active);
    const session = {
        files: ref(FILES), tabs: { activeFileId }, builds: { shown: ref(null) },
        ctx: { projectId, canEdit: computed(() => true), mainPath: ref("main.tex"), shareToken: null, openFile: vi.fn() },
    };
    const scope = effectScope();
    const tree = scope.run(() => useFileTree(session as never, {} as never, ref(null), vi.fn()))!;
    const press = (path: string) => tree.context.press(tree.byPath.value.get(path)!);
    return { order: () => tree.order.value, press, activeFileId, close: () => scope.stop() };
}
const CLOSED = ["figures", "sections", "main.tex"];

beforeEach(() => localStorage.clear());

describe("the file tree's folders", () => {
    it("start closed, and the open ones come back after a reload, per project", () => {
        const first = openTree("main.tex");
        expect(first.order()).toEqual(CLOSED);
        first.press("figures");
        first.close();
        expect(openTree("main.tex").order()).toEqual(["figures", "figures/plot.tex", "sections", "main.tex"]);
        expect(openTree("main.tex", "p2").order()).toEqual(CLOSED);
    });

    it("open for the file that becomes active, but not again on a reload once closed", async () => {
        const first = openTree("main.tex");
        first.activeFileId.value = "sections/intro.tex";
        await nextTick();
        expect(first.order()).toContain("sections/intro.tex");
        first.press("sections");
        first.close();
        const again = openTree("sections/intro.tex");
        expect(again.order()).toEqual(CLOSED);
        again.close();
        // Another file was opened while the tree was away (a search result): that one is shown.
        expect(openTree("figures/plot.tex").order()).toContain("figures/plot.tex");
    });

    it("stay open under their new name when renamed or moved, with the folders inside", () => {
        const folders = useOpenFolders("p1");
        folders.set(["sections", "sections/old", "sectionsB"], true);
        folders.moved("sections", "text/chapters");
        expect([...folders.open.value]).toEqual(["text/chapters", "text/chapters/old", "sectionsB"]);
    });

    it("keep a limited list and leave the project's other settings alone", () => {
        savePrefs("p1", { layout: "pdf" });
        useOpenFolders("p1").set(Array.from({ length: MAX_OPEN_FOLDERS + 5 }, (_, i) => `d${i}`), true);
        expect(loadPrefs("p1").openFolders).toHaveLength(MAX_OPEN_FOLDERS);
        expect(loadPrefs("p1").openFolders.at(-1)).toBe(`d${MAX_OPEN_FOLDERS + 4}`);
        expect(loadPrefs("p1").layout).toBe("pdf");
    });
});
