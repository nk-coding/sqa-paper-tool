/**
 * The citation card over a project's manuscript PDF, wired to the project (citeHover.ts does the
 * timing and hit-testing): the cards come from the project's bibliography, the fallback without
 * hyperref's links finds the `\cite` through SyncTeX and the project's LaTeX index, and "Open in
 * Literature" opens the cited paper. Shared by the editor's PDF (PdfPane) and the Claims area's PDF
 * (verify/SentencePane), so a citation shows the same card in both.
 */
import type { PdfSyncObject } from "@/lib/synctex";
import { inverseSearch } from "@/lib/synctex";
import { findByPath } from "@/lib/writing/tree";
import type { EditorSession } from "../shell/session";
import { citeCardOf } from "../latex/citeCard";
import { latexProject } from "../latex/project";
import { citeKeysOnLine, useCiteHover } from "./citeHover";

export function useProjectCiteHover(opts: {
    session(): EditorSession | null;
    /** The shown build's SyncTeX (rejects without one: no fallback card). */
    syncTex(): Promise<PdfSyncObject>;
    /** The viewer's zoom. */
    scale(): number;
}) {
    const latex = () => {
        const s = opts.session();
        return s ? latexProject(s.ctx) : null;
    };
    const cite = useCiteHover({
        async entries(keys) {
            const project = latex();
            if (!project) return [];
            await project.loadBib();
            return keys.map((k) => citeCardOf(k, project.bibEntry(k)));
        },
        async keysAt(point) {
            const session = opts.session();
            const project = latex();
            if (!session || !project) return null;
            const src = inverseSearch(await opts.syncTex(), point.page, point.x, point.y);
            const file = src && findByPath(session.files.value, src.input);
            const entry = file && project.entries.value.get(file.id);
            return entry && src ? citeKeysOnLine(entry.structure.cites, src.line) : null;
        },
        scale: opts.scale,
    });

    /** The card's "Open in Literature". */
    function open(paperRef: string) {
        cite.dismiss();
        opts.session()?.ctx.openPaperItem(paperRef);
    }
    return { ...cite, open };
}
