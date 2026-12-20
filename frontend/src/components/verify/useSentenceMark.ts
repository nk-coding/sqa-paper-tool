/**
 * Verify mode, "PDF" view of the sentence: the compiled manuscript (the latest build with a PDF) and
 * the claim's sentence marked in it (exactly from the build's positions by the anchor id, else SyncTeX
 * over the anchor's lines and the words found in the text layer; see components/editor/pdf/reviewMark).
 * Walking the queue moves the mark (a new nonce per item); a rebuild only recomputes it. Without a PDF, SyncTeX or boxes for the sentence the state is
 * "none" and the pane shows the sentence's source instead (a claim may sit in any text file, ADR 9).
 */
import { computed, type Ref } from "vue";
import { useStorage } from "@vueuse/core";
import { followMark, type MarkTarget } from "@/components/editor/pdf/reviewMark";
import { loadSyncTex } from "@/lib/synctex";
import { useProjectShell } from "@/components/layout/projectShell";
import type { VerifyItem } from "@/lib/annotations/types";
import { STORAGE_KEYS } from "@/lib/storageKeys";

/** `source`: the lines of the sentence's file, whatever its type; `pdf`: the compiled manuscript (ADR 9). */
export type SentenceView = "source" | "pdf";

/** The sentence's mark target: its source lines (from the queue's context) and its LaTeX. */
export function sentenceTarget(item: VerifyItem | null, nonce: number): MarkTarget | null {
    const a = item?.anchor;
    if (!item || !a || a.state === "orphaned" || !a.path || !item.context) return null;
    const from = item.context.line;
    return { path: a.path, from, to: Math.max(from, item.context.end_line), text: a.quote, tone: "claim", nonce, anchorId: a.id };
}

/** The view a stored value names; the values before ADR 9 (`latex`, `document`) included. */
export const sentenceViewOf = (v: string | null | undefined): SentenceView => (v === "pdf" || v === "document" ? "pdf" : "source");

/** The remembered choice Source | PDF (this browser, every project). */
export function useSentenceView(): Ref<SentenceView> {
    const stored = useStorage<string>(STORAGE_KEYS.verifySentenceView, "source");
    return computed({ get: () => sentenceViewOf(stored.value), set: (v) => (stored.value = v) });
}

/** The PDF view marks every listed claim in its state's colour (ADR 9), remembered in this browser. */
export function useMarkAllClaims(): Ref<boolean> {
    return useStorage<boolean>(STORAGE_KEYS.verifyMarkAll, true);
}

export function useSentenceMark(item: Ref<VerifyItem | null>, view: Ref<SentenceView>) {
    const shell = useProjectShell();
    const session = computed(() => shell?.session.value ?? null);
    const build = computed(() => session.value?.builds.pdfBuild.value ?? null);
    const pdfUrl = computed(() => (build.value?.pdf_url && session.value ? session.value.api.pdfUrl(build.value.number) : null));
    const synctexUrl = computed(() =>
        build.value?.synctex_url && session.value ? session.value.api.synctexUrl(build.value.number) : null,
    );
    const positionsUrl = computed(() =>
        build.value?.positions && session.value ? session.value.api.positionsUrl(build.value.number) : null,
    );
    let nonce = 0;
    let lastId: string | null = null;
    const followed = followMark(
        [() => item.value?.id, view, synctexUrl],
        () => {
            if (view.value !== "pdf" || !item.value) return null;
            if (item.value.id !== lastId) {
                lastId = item.value.id;
                nonce++;
            }
            return sentenceTarget(item.value, nonce);
        },
        () => synctexUrl.value,
        loadSyncTex,
        { url: () => positionsUrl.value },
    );
    return { pdfUrl, synctexUrl, positionsUrl, session, mark: followed.mark, state: followed.state };
}
