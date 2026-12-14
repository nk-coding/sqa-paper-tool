/**
 * The PDF side of one open diagram: its export target (read from and written to the header line,
 * `lib/hylimo/diagrams.ts`), the "write the PDF now" action, and the automatic export a moment
 * after this browser's own last change (collaborators' changes are exported by their browsers;
 * whatever slips through, e.g. an agent's edit, the shell's sweep catches, `sweep.ts`).
 */
import { computed, onBeforeUnmount, ref, shallowRef, watch, type Ref, type ShallowRef } from "vue";
import type * as Y from "yjs";
import { exportTargetEdit, exportTargetOf } from "@/lib/hylimo/diagrams";
import type { EditorFile } from "@/lib/writing/types";
import { useSession } from "../shell/inject";
import { exportDiagram, type ExportOutcome } from "./exporter";
import type { BoundDiagram } from "./useDiagramServer";

/** Quiet time after this browser's last edit before the PDF is written. */
const AUTO_EXPORT_MS = 2000;

export function useDiagramExport(file: Ref<EditorFile>, bound: ShallowRef<BoundDiagram | null>, readOnly: Ref<boolean>) {
    const session = useSession();
    const source = ref("");
    const target = computed(() => exportTargetOf(source.value, file.value.path));
    const busy = ref(false);
    const outcome = shallowRef<ExportOutcome | null>(null);
    let exported: string | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function exportNow(): Promise<void> {
        const b = bound.value;
        if (!b || readOnly.value || busy.value) return;
        busy.value = true;
        const text = b.ytext.toString();
        try {
            outcome.value = await exportDiagram(b.server, session.api, file.value.path, text);
            if (outcome.value.status !== "failed") exported = text;
        } finally {
            busy.value = false;
        }
    }

    /** Writes `// export: <value>` into the header (one undoable, collaborative edit). */
    function setTarget(value: string): void {
        const b = bound.value;
        const model = b?.editor.getModel();
        if (!b || !model || readOnly.value) return;
        const edit = exportTargetEdit(model.getValue(), value);
        const [from, to] = [model.getPositionAt(edit.from), model.getPositionAt(edit.to)];
        b.editor.executeEdits("hylimo-target", [{
            range: { startLineNumber: from.lineNumber, startColumn: from.column, endLineNumber: to.lineNumber, endColumn: to.column }, text: edit.text,
        }]);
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
    watch(bound, (b) => {
        unfollow?.();
        unfollow = b ? follow(b.ytext) : null;
    }, { immediate: true });
    onBeforeUnmount(() => {
        clearTimeout(timer);
        unfollow?.();
    });

    return { target, busy, outcome, exportNow, setTarget };
}
