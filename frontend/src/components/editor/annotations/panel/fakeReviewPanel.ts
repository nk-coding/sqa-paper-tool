/**
 * Test helper for the Review panel's guards: a project with two files (`intro.tex` typeset first,
 * then `main.tex`), a store with items in both, and the parts of the annotations and the session
 * that `useReviewPanel` reads, all spied on. Not a test itself.
 */
import { effectScope, reactive, ref, shallowRef } from "vue";
import { vi } from "vitest";
import { reviewMargin } from "@/lib/annotations/margin";
import { reviewScope, setReviewScope, type ReviewScope } from "@/lib/annotations/reviewPanel";
import type { EditorLayout } from "@/lib/writing/prefs";
import { useReviewPanel } from "./useReviewPanel";

const anchor = (file_id: string | null, start: number, state = "ok") => ({ file_id, start, end: start + 4, state, path: null, quote: "q" });

export function fakeReviewPanel(opts: { layout?: EditorLayout; active?: string | null; scope?: ReviewScope; claims?: string[]; focus?: { kind: string; id: string } } = {}) {
    reviewMargin.projectId = null;
    reviewScope.projectId = null;
    localStorage.clear();
    if (opts.scope) {
        reviewScope.projectId = "p1";
        setReviewScope(opts.scope);
    }
    const store = reactive({
        threads: [
            { id: "t-main", anchor: anchor("main", 50), resolved_at: null, comments: [] },
            { id: "t-intro", anchor: anchor("intro", 10), resolved_at: null, comments: [] },
            { id: "t-lost", anchor: anchor("main", 0, "orphaned"), resolved_at: null, comments: [] },
        ],
        claims: (opts.claims ?? []).map((id) => ({ id, anchor: anchor("main", 30) })) as unknown[],
        suggestions: [{ id: "s-main", anchor: anchor("main", 5), status: "pending", replacement: "x" }],
        focus: (opts.focus ? { ...opts.focus, nonce: 1 } : null) as { kind: string; id: string; nonce: number } | null,
        draft: null,
        clearFocus: vi.fn(() => (store.focus = null)),
        focusItem: vi.fn((kind: string, id: string) => (store.focus = { kind, id, nonce: Date.now() })),
    });
    const paths: Record<string, string> = { main: "main.tex", intro: "chapters/intro.tex" };
    const activeFileId = ref<string | null>(opts.active === undefined ? "main" : opts.active);
    const a = {
        store,
        ctx: { projectId: "p1", activeFileId },
        pathOf: (id: string | null) => (id ? paths[id] ?? "" : ""),
        reveal: vi.fn((kind: string, id: string) => store.focusItem(kind, id)),
    };
    const layout = ref<EditorLayout>(opts.layout ?? "both");
    const session = {
        shownLayout: layout,
        builds: { shown: shallowRef(null) },
        api: { positionsUrl: () => "" },
    };
    const list = ref<HTMLElement | null>(null);
    const scope = effectScope();
    // The composable reads only what is faked here.
    const panel = scope.run(() => useReviewPanel(a as never, session as never, list))!;
    return { panel, store, a, layout, activeFileId, stop: () => scope.stop() };
}
