/**
 * A project paper's BibTeX entry (GET/PUT `/projects/:id/papers/:paperId/bibtex`) and the
 * pure helpers of its dialog: the key typed in the editor (a changed key that is cited needs
 * "rename citations too") and the line of a parse error ("Line 3: …" from the server).
 */
import type { BibtexPreviewRow } from "@/types";

export interface PaperBibtex {
    paper_id: string;
    /** `managed` = the paper's block in sqa-refs.bib (editable); `user` = an entry of a user .bib (read-only). */
    mode: "managed" | "user";
    key: string;
    text: string;
    /** Some `\cite` of the manuscript uses the key. */
    cited: boolean;
    bib_path: string;
    line: number | null;
    /** After a save: .tex files whose `\cite` keys were renamed. */
    renamed_in?: string[];
}

/** The citation key of the (first) entry in `text`, or null while it has none. */
export function entryKey(text: string): string | null {
    const m = /@\s*[A-Za-z]+\s*[{(]\s*([^,\s{}()]+)\s*,/.exec(text);
    return m ? m[1] : null;
}

/** 1-based line named by a server parse error ("Line 3: …"), or null. */
export function errorLine(detail: string): number | null {
    const m = /^Line (\d+):/.exec(detail.trim());
    return m ? Number(m[1]) : null;
}

/** The typed key differs from the stored one while the stored one is cited (saving must rename cites). */
export function renamesCitedKey(entry: Pick<PaperBibtex, "key" | "cited"> | null, text: string): boolean {
    const key = entryKey(text);
    return !!entry?.cited && !!key && key !== entry.key;
}

/** The entries an import ticks at first: every paper, not what is ambiguous or no paper. */
export function preselected(rows: BibtexPreviewRow[]): Set<string> {
    return new Set(rows.filter((r) => !r.other && r.match !== "ambiguous").map((r) => r.key));
}
