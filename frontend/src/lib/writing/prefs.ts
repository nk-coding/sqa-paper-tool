/**
 * What the editor remembers per project in localStorage (layout, open tabs, panels, open folders)
 * and the guest display name. Keys follow lib/storageKeys.ts (`sqa-papers-` prefix).
 */
export type EditorLayout = "source" | "both" | "pdf";

export interface ProjectPrefs {
    layout: EditorLayout;
    tabs: string[];
    active: string | null;
    /** The project rail's side panel is open (collapsed by clicking the active rail item). */
    sidePanel: boolean;
    problemsOpen: boolean;
    /** The root document this browser shows, the one compiled last (null: the project's main file). */
    target: string | null;
    /** The Files panel's outline is open (closed: only its header line, at the panel's bottom). */
    outlineOpen: boolean;
    /** The file tree's open folders (editor/tree/openFolders.ts); every other folder is closed. */
    openFolders: string[];
    /** The file whose folders the tree opened last, so a reload leaves them closed if they were closed since. */
    revealed: string | null;
}

export const GUEST_NAME_KEY = "sqa-papers-guest-name";
const PREFS_PREFIX = "sqa-papers-project-";

/** `auto-save-id` of the editor splitters of one project (reka keeps the sizes). */
export function splitterSaveId(projectId: string, which: string): string {
    return `sqa-papers-editor-${which}-${projectId}`;
}

const DEFAULTS: ProjectPrefs = { layout: "both", tabs: [], active: null, sidePanel: true, problemsOpen: false, target: null, outlineOpen: true, openFolders: [], revealed: null };

/** The document shown: the chosen root document while it exists, else the project's main
 *  file (`paths` null: the file list is not loaded yet, so the choice is trusted). */
export function compileTarget(chosen: string | null, mainPath: string, paths: readonly string[] | null): string {
    if (!chosen || (paths && !paths.includes(chosen))) return mainPath;
    return chosen;
}

function storage(): Storage | null {
    try {
        return typeof localStorage === "undefined" ? null : localStorage;
    } catch {
        return null;
    }
}

export function loadPrefs(projectId: string): ProjectPrefs {
    const raw = storage()?.getItem(PREFS_PREFIX + projectId);
    if (!raw) return { ...DEFAULTS };
    try {
        return { ...DEFAULTS, ...(JSON.parse(raw) as Partial<ProjectPrefs>) };
    } catch {
        return { ...DEFAULTS };
    }
}

export function savePrefs(projectId: string, patch: Partial<ProjectPrefs>): void {
    const s = storage();
    if (!s) return;
    s.setItem(PREFS_PREFIX + projectId, JSON.stringify({ ...loadPrefs(projectId), ...patch }));
}

export function loadGuestName(): string | null {
    return storage()?.getItem(GUEST_NAME_KEY)?.trim() || null;
}

export function saveGuestName(name: string): void {
    storage()?.setItem(GUEST_NAME_KEY, name.trim());
}

/** Hex, because the remote-cursor styles derive the selection tint by appending an alpha byte. */
const PALETTE = ["#2563eb", "#d97706", "#059669", "#db2777", "#7c3aed", "#0891b2", "#dc2626", "#65a30d"];

/** A stable colour per name for presence avatars and remote cursors. */
export function colorFor(name: string): string {
    let h = 0;
    for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    return PALETTE[h % PALETTE.length];
}
