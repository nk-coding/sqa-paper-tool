/**
 * The PDF pane's side of the PDF window (pdfWindowEditor.ts): while the pane is mounted it answers
 * the window's double-clicks and selection drafts like its own, sends the mark it computes (with the
 * build it was found in) and, when the window closes, opens its own viewer at the page the reader
 * was on there.
 */
import { onBeforeUnmount, watch, type Ref } from "vue";
import type { PdfMark } from "@/components/pdf/mark";
import type { PagePoint, PdfSelection } from "@/components/pdf/selection";
import type { DraftKind } from "@/lib/annotations/store";
import type { Build } from "@/lib/writing/types";
import type { PdfWindowEditor } from "./pdfWindowEditor";

export function bridgePdfWindow(o: {
    link: PdfWindowEditor;
    mark: Ref<PdfMark | null>;
    shown: Ref<Build | null>;
    kinds: Ref<DraftKind[]>;
    inverse: (point: PagePoint, around: { before: string; after: string }) => Promise<void>;
    draft: (kind: DraftKind, selection: PdfSelection) => Promise<void>;
    /** The pane's viewer takes over at this page. */
    reopenAt: (page: number) => void;
}): void {
    watch([o.mark, o.shown], ([mark, build]) => o.link.sendMark(build?.number ?? null, mark), { immediate: true });
    watch(o.kinds, () => o.link.announce());
    const stop = o.link.serve({
        kinds: () => o.kinds.value,
        inverse: (point, before, after) => {
            window.focus(); // best effort: most browsers keep the focus where the user clicked
            void o.inverse(point, { before, after });
        },
        draft: (kind, selection) => void o.draft(kind, selection),
    });
    onBeforeUnmount(stop);
    watch(o.link.detached, (detached) => {
        const page = detached ? null : o.link.takeLastPage();
        if (page) o.reopenAt(page);
    });
}
