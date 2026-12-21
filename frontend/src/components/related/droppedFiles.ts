/**
 * Files dropped on the Literature panel: PDFs are added as papers, a BibTeX file opens the import with
 * its entries (docs/guide/related-work.md, "Adding papers"). Anything else is ignored.
 */
import { isPdfFile } from "@/components/pdf/upload";

/** A BibTeX file by its name (browsers give `.bib` no reliable type). */
export function isBibFile(file: Pick<File, "name" | "type">): boolean {
    return /\.bib$/i.test(file.name) || file.type === "application/x-bibtex" || file.type === "text/x-bibtex";
}

/** The PDFs and the first BibTeX file of a drop. */
export function sortDropped<F extends Pick<File, "name" | "type">>(files: readonly F[]): { pdfs: F[]; bib: F | null } {
    return { pdfs: files.filter(isPdfFile), bib: files.find(isBibFile) ?? null };
}
