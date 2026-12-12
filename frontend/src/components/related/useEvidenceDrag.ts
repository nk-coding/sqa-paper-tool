/**
 * Paper items as drag sources for citing by drag & drop (`@/lib/evidenceDrag`): only for people who
 * may edit the manuscript of this project (members with the editor role; never share-link guests,
 * never a project without a manuscript). `enabled` is false otherwise, and `start` does nothing.
 */
import { computed } from "vue";
import { setEvidenceDrag, type EvidenceDrag } from "@/lib/evidenceDrag";
import { useRelated } from "./context";

export interface DragPaper { id: string; ref: string }
export interface DragItem { key: string; kind?: string | null; text?: string | null; label?: string | null }

export function useEvidenceDrag() {
    const ctx = useRelated();
    const projectId = computed(() =>
        (ctx.canEdit.value && ctx.manuscript.value && !ctx.guest ? ctx.projectId.value : null));

    /** Start dragging one item (or, without a key, a PDF selection on `page`). */
    function start(event: DragEvent, paper: DragPaper, item: DragItem, page?: number): void {
        if (!projectId.value) return;
        const payload: EvidenceDrag = {
            projectId: projectId.value, paperId: paper.id, paperRef: paper.ref, itemKey: item.key,
            text: item.text || item.label || "", kind: item.kind || "sentence",
        };
        if (page) payload.page = page;
        setEvidenceDrag(event, payload);
    }

    return { enabled: computed(() => !!projectId.value), start };
}
