/**
 * `openSource` for a phone (ADR 7: no source editor there): a PDF selection's draft is anchored on the
 * LaTeX source like the desktop's, but the file is read from the server (its current version) instead
 * of opened in an editor. Plain offsets, no live document: the server anchors them on that version.
 */
import { fetchProjectText } from "@/components/editor/pdf/useManuscriptPdf";
import type { EditorSession, SourceHandle } from "@/components/editor/shell/session";
import { findByPath } from "@/lib/writing/tree";

export function serverSourceReader(session: Pick<EditorSession, "api" | "files">) {
    return async function openSource(path: string): Promise<SourceHandle | null> {
        const file = findByPath(session.files.value, path);
        if (!file || file.kind !== "text") return null;
        try {
            const text = await fetchProjectText(session, file.id, file.updated_at ?? null);
            return { file, text, ytext: null, show: () => undefined };
        } catch {
            return null;
        }
    };
}
