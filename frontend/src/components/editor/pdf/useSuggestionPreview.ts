/**
 * The switch "Current | With suggestions" of the manuscript PDF: while it is on, the server is asked for
 * the preview of this moment (it reuses the last one when nothing changed) and asked again shortly after
 * the suggestions, the text (each finished build) or the document shown change. The last preview with a
 * PDF stays on screen while the next one is made or when that one has none.
 */
import { computed, onScopeDispose, ref, shallowRef, watch, type Ref } from "vue";
import { errorText } from "@/lib/api";
import type { SuggestionPreview } from "@/lib/suggestionPreview";

/** Several changes at once (accept all, typing) make one request. */
export const REFRESH_AFTER_MS = 700;

export interface PreviewDeps {
    make: (target: string) => Promise<SuggestionPreview>;
    target: Ref<string>;
    /** Changes when the finished build does (the text changed). */
    build: () => string | number | null;
    suggestions: () => readonly { id: string; replacement: string; updated_at?: string | null }[];
}

export function useSuggestionPreview(deps: PreviewDeps) {
    const on = ref(false);
    const marks = ref(true);
    const latest = shallowRef<SuggestionPreview | null>(null);
    const shown = shallowRef<SuggestionPreview | null>(null);
    const loading = ref(false);
    const error = ref<string | null>(null);
    let run = 0;
    let timer = 0;

    async function refresh(): Promise<void> {
        const mine = ++run;
        loading.value = true;
        try {
            const next = await deps.make(deps.target.value);
            if (mine !== run) return;
            latest.value = next;
            error.value = null;
            if (next.pdf_url && next.id !== shown.value?.id) shown.value = next;
        } catch (err) {
            if (mine === run) error.value = errorText(err);
        } finally {
            if (mine === run) loading.value = false;
        }
    }

    function forget(): void {
        run++;
        window.clearTimeout(timer);
        latest.value = shown.value = null;
        loading.value = false;
        error.value = null;
    }

    const state = computed(() => JSON.stringify([deps.build(), deps.suggestions().map((s) => [s.id, s.replacement, s.updated_at])]));
    watch(on, (now) => (now ? void refresh() : forget()));
    watch(deps.target, () => {
        forget();
        if (on.value) void refresh();
    });
    watch(state, () => {
        window.clearTimeout(timer);
        if (on.value) timer = window.setTimeout(() => void refresh(), REFRESH_AFTER_MS);
    });
    onScopeDispose(forget);

    return { on, marks, latest, shown, loading, error };
}

export type PreviewState = ReturnType<typeof useSuggestionPreview>;
