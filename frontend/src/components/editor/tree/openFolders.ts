/**
 * Which folders of a project's file tree are open, remembered per project in this browser
 * (lib/writing/prefs.ts); the desktop tree and the phone's share it. Every folder starts closed, so the
 * OPEN ones are what is kept: a folder that appears later is closed too.
 */
import { ref, type Ref } from "vue";
import { loadPrefs, savePrefs } from "@/lib/writing/prefs";
import { isInside } from "@/lib/writing/tree";

/** At most this many paths are kept, the ones opened last (deleted folders drop out in time). */
export const MAX_OPEN_FOLDERS = 200;

export interface OpenFolders {
    open: Readonly<Ref<ReadonlySet<string>>>;
    set(paths: string[], open: boolean): void;
    /** A folder was renamed or moved: it and the folders in it stay as they were. */
    moved(from: string, to: string): void;
}

export function useOpenFolders(projectId: string): OpenFolders {
    const open = ref<ReadonlySet<string>>(new Set(loadPrefs(projectId).openFolders));

    function keep(paths: Iterable<string>): void {
        open.value = new Set(paths);
        savePrefs(projectId, { openFolders: [...open.value].slice(-MAX_OPEN_FOLDERS) });
    }
    function set(paths: string[], isOpen: boolean): void {
        if (paths.every((p) => open.value.has(p) === isOpen)) return;
        const rest = [...open.value].filter((p) => !paths.includes(p));
        keep(isOpen ? [...rest, ...paths] : rest);
    }
    function moved(from: string, to: string): void {
        if (![...open.value].some((p) => isInside(p, from))) return;
        keep([...open.value].map((p) => (isInside(p, from) ? to + p.slice(from.length) : p)));
    }
    return { open, set, moved };
}
