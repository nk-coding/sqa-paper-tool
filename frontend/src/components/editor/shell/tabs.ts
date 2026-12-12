/**
 * Open tabs of a project: which files are open, in which order, which one is active;
 * remembered per project. Pure state over refs (no DOM).
 */
import { ref, watch, type Ref } from "vue";
import { loadPrefs, savePrefs } from "@/lib/writing/prefs";
import type { EditorFile } from "@/lib/writing/types";

export function useTabs(projectId: string, files: Ref<EditorFile[]>) {
    const prefs = loadPrefs(projectId);
    const openIds = ref<string[]>(prefs.tabs);
    const activeFileId = ref<string | null>(prefs.active);

    function open(fileId: string): void {
        if (!openIds.value.includes(fileId)) {
            const i = activeFileId.value ? openIds.value.indexOf(activeFileId.value) : -1;
            openIds.value.splice(i < 0 ? openIds.value.length : i + 1, 0, fileId);
        }
        activeFileId.value = fileId;
    }

    function close(fileId: string): void {
        const i = openIds.value.indexOf(fileId);
        if (i < 0) return;
        openIds.value.splice(i, 1);
        if (activeFileId.value === fileId) activeFileId.value = openIds.value[Math.min(i, openIds.value.length - 1)] ?? null;
    }

    function move(fileId: string, toIndex: number): void {
        const from = openIds.value.indexOf(fileId);
        if (from < 0) return;
        openIds.value.splice(from, 1);
        openIds.value.splice(Math.max(0, Math.min(toIndex, openIds.value.length)), 0, fileId);
    }

    /** Drop tabs of files that are gone (deleted, or folders); open the main file if nothing is open. */
    function reconcile(mainPath: string | null): void {
        const openable = new Set(files.value.filter((f) => f.kind !== "folder").map((f) => f.id));
        openIds.value = openIds.value.filter((id) => openable.has(id));
        if (activeFileId.value && !openable.has(activeFileId.value)) activeFileId.value = openIds.value[0] ?? null;
        if (!openIds.value.length && mainPath) {
            const main = files.value.find((f) => f.path === mainPath);
            if (main) open(main.id);
        }
        if (!activeFileId.value) activeFileId.value = openIds.value[0] ?? null;
    }

    watch([openIds, activeFileId], () => savePrefs(projectId, { tabs: openIds.value, active: activeFileId.value }), { deep: true });

    return { openIds, activeFileId, open, close, move, reconcile };
}

export type Tabs = ReturnType<typeof useTabs>;
