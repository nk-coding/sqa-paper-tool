/**
 * Connects the project shell to the navigation history (stores/navHistory.ts;
 * docs/develop/navigation-history.md): tells it where the user is (route, active file and cursor,
 * PDF page), restores entries, and feeds it route changes, tab switches and PDF page changes.
 * Cursor moves come from each editor (editor/monaco/navActions.ts). Keys and mouse buttons:
 * navShortcuts.ts.
 *
 * Browser history: route changes stay `router.push` (the browser's back button keeps working,
 * deep links unchanged); our back/forward restore with `router.replace`, so they add no browser
 * entries; the browser's own back/forward moves our cursor to the nearest entry of the page it lands on.
 */
import { onBeforeUnmount, watch } from "vue";
import { useRouter, type LocationQuery, type RouteLocationNormalizedLoaded } from "vue-router";
import { useEventListener } from "@vueuse/core";
import type { EditorSession } from "@/components/editor/shell/session";
import { PROJECT_SETTINGS_QUERY, SETTINGS_QUERY } from "@/components/settings/dialogQuery";
import { EDITOR_KEY, type NavLocation } from "@/lib/navHistory";
import { useNavHistory, type NavHost } from "@/stores/navHistory";
import { usePdfStore } from "@/stores/pdf";
import { sectionById } from "./nav";
import { navKeyDirection, navMouseDirection } from "./navShortcuts";

const DIALOG_KEYS = new Set([SETTINGS_QUERY, PROJECT_SETTINGS_QUERY]);

/** The route's query as plain strings, without the settings dialogs (they are not places). */
function placeQuery(query: LocationQuery): Record<string, string> {
    const out: Record<string, string> = {};
    for (const k of Object.keys(query).sort()) {
        const v = query[k];
        if (!DIALOG_KEYS.has(k) && typeof v === "string") out[k] = v;
    }
    return out;
}

/** The manuscript area: the editor in the main area (no section, or one without a view of its own). */
function inEditorArea(route: RouteLocationNormalizedLoaded): boolean {
    const section = route.meta.section;
    return !section || !sectionById(section).view;
}

function locationHere(s: EditorSession, route: RouteLocationNormalizedLoaded): NavLocation | null {
    if (!route.matched.some((m) => m.meta.shell)) return null;
    const query = placeQuery(route.query);
    if (!s.manuscript.value || !inEditorArea(route)) {
        return { key: `${route.path}?${new URLSearchParams(query)}`, path: route.path, query };
    }
    const loc: NavLocation = { key: EDITOR_KEY, path: route.path, query };
    const id = s.tabs.activeFileId.value;
    const file = id ? s.files.value.find((f) => f.id === id) : null;
    if (file) {
        const pos = s.registry.get(file.id)?.editor.getPosition();
        loc.file = { id: file.id, path: file.path, line: pos?.lineNumber ?? 1, column: pos?.column ?? 1 };
    }
    const page = usePdfStore().currentPage[`project:${s.ctx.projectId}`];
    if (s.shownLayout.value !== "source" && page) loc.page = page; // not the PDF window's page
    return loc;
}

function useHost(s: EditorSession): NavHost {
    const router = useRouter();
    const here = () => locationHere(s, router.currentRoute.value);
    async function restore(loc: NavLocation): Promise<void> {
        if (here()?.key !== loc.key) await router.replace({ path: loc.path, query: loc.query }).catch(() => undefined);
        if (loc.file) await s.showFile(loc.file.id, { line: loc.file.line, column: loc.file.column - 1 });
        const pdf = usePdfStore();
        const kind = `project:${s.ctx.projectId}`;
        if (loc.page && pdf.currentPage[kind] !== loc.page) pdf.openAt(kind, loc.page);
    }
    return { here, restore };
}

/** Route changes, tab switches and PDF pages; the browser's own back/forward. */
function followChanges(s: EditorSession) {
    const router = useRouter();
    const nav = useNavHistory();
    let popped: "back" | "forward" | null = null;
    const stopListen = router.options.history.listen((_to, _from, info) => {
        popped = info.direction === "back" || info.direction === "forward" ? info.direction : null;
    });
    const stopAfter = router.afterEach((_to, _from, failure) => {
        const direction = popped;
        popped = null;
        if (failure) return;
        if (direction) nav.follow(direction);
        else nav.record(window.history.state?.replaced ? "replace" : "auto");
    });
    watch(s.tabs.activeFileId, () => nav.record("auto"));
    watch(() => usePdfStore().currentPage[`project:${s.ctx.projectId}`], () => nav.record("auto"));
    onBeforeUnmount(() => (stopListen(), stopAfter()));
}

/** Alt+← / Alt+→ (macOS: Ctrl+- / Ctrl+Shift+-) and the mouse's back/forward buttons. */
function takeShortcuts() {
    const nav = useNavHistory();
    const go = (dir: -1 | 1) => void (dir < 0 ? nav.back() : nav.forward());
    useEventListener(window, "keydown", (e: KeyboardEvent) => {
        const dir = navKeyDirection(e);
        if (!dir) return;
        e.preventDefault(); // never the browser's history inside the project
        e.stopPropagation();
        if (!(e.target as Element | null)?.closest?.("[role=dialog]")) go(dir);
    }, { capture: true });
    const mouse = (act: boolean) => (e: MouseEvent) => {
        const dir = navMouseDirection(e);
        if (!dir) return;
        e.preventDefault();
        if (act) go(dir);
    };
    useEventListener(window, "mousedown", mouse(false), { capture: true });
    useEventListener(window, "mouseup", mouse(true), { capture: true });
}

/** Call once in the project shell (ProjectWorkbench). */
export function useNavHistoryBinding(s: EditorSession): void {
    const nav = useNavHistory();
    const detach = nav.attach(s.ctx.projectId, useHost(s));
    followChanges(s);
    takeShortcuts();
    // The page the project opened on (once the project, and with it the manuscript flag, is known).
    watch(() => !!s.project.value, (loaded) => loaded && nav.record("auto"), { immediate: true });
    onBeforeUnmount(detach);
}
