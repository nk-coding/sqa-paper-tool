/**
 * The PDF side of one open diagram, for every diagram language (docs/develop/diagrams.md): its
 * export target (read from and written to the source, `lib/diagrams/formats.ts`), the "write the
 * PDF now" action, and the automatic export a moment after this browser's own last change
 * (collaborators' changes are exported by their browsers; whatever slips through, e.g. an agent's
 * edit, the shell's sweep catches, `sweep.ts`).
 */
import { computed, onBeforeUnmount, ref, shallowRef, watch, type Ref } from "vue";
import type * as Y from "yjs";
import type { TextEdit } from "@/lib/diagrams/exportTarget";
import { exportTargetEdit, exportTargetOf } from "@/lib/diagrams/formats";
import type { EditorFile } from "@/lib/writing/types";
import { useSession } from "../shell/inject";
import { writeDiagramPdf, type ExportOutcome, type RenderPdf } from "./export";

/** What an open diagram editor hands the export: the shared text, its edits, its renderer. */
export interface ExportableDiagram {
    ytext: Y.Text;
    /** Applies `edit` to the source as one undoable, collaborative change. */
    applyEdit(edit: TextEdit, origin: string): void;
    renderPdf: RenderPdf;
}

/** Quiet time after this browser's last edit before the PDF is written: short, because the server
 *  builds the document the moment the PDF arrives (backend `builds/auto.py`). */
const AUTO_EXPORT_MS = 1000;

export function useDiagramExport(file: Ref<EditorFile>, diagram: Readonly<Ref<ExportableDiagram | null>>, readOnly: Ref<boolean>) {
    const session = useSession();
    const source = ref("");
    const target = computed(() => exportTargetOf(source.value, file.value.path));
    const busy = ref(false);
    const outcome = shallowRef<ExportOutcome | null>(null);
    let exported: string | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function exportNow(): Promise<void> {
        const d = diagram.value;
        if (!d || readOnly.value || busy.value) return;
        busy.value = true;
        const text = d.ytext.toString();
        try {
            outcome.value = await writeDiagramPdf(session.api, exportTargetOf(text, file.value.path), () => d.renderPdf(text));
            if (outcome.value.status !== "failed") exported = text;
        } finally {
            busy.value = false;
        }
        // An edit made while this export ran found it busy: export again for it.
        if (d.ytext.toString() !== text && !readOnly.value) void exportNow();
    }

    /** Makes the source declare `value` as its target. */
    function setTarget(value: string): void {
        const d = diagram.value;
        if (!d || readOnly.value) return;
        const edit = exportTargetEdit(d.ytext.toString(), file.value.path, value);
        if (edit) d.applyEdit(edit, "diagram-export-target");
    }

    function follow(ytext: Y.Text): () => void {
        const onChange = (_: unknown, tr: Y.Transaction) => {
            source.value = ytext.toString();
            if (!tr.local || readOnly.value) return;
            clearTimeout(timer);
            timer = setTimeout(() => ytext.toString() !== exported && void exportNow(), AUTO_EXPORT_MS);
        };
        source.value = ytext.toString();
        ytext.observe(onChange);
        return () => ytext.unobserve(onChange);
    }

    let unfollow: (() => void) | null = null;
    watch(() => diagram.value?.ytext, (ytext) => {
        unfollow?.();
        unfollow = ytext ? follow(ytext) : null;
    }, { immediate: true });
    onBeforeUnmount(() => {
        clearTimeout(timer);
        unfollow?.();
    });

    return { target, busy, outcome, exportNow, setTarget };
}

export type DiagramExport = ReturnType<typeof useDiagramExport>;
