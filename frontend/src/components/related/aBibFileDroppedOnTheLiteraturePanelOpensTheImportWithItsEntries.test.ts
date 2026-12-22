import { describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import collections from "@/i18n/locales/en/collections";
import shell from "@/i18n/locales/en/shell";
import type { RelatedApi } from "@/lib/relatedApi";
import BibtexImportDialog from "./BibtexImportDialog.vue";
import { isBibFile, sortDropped } from "./droppedFiles";

/**
 * docs/guide/related-work.md, "Adding papers": PDFs dropped on the Literature panel are added; a .bib
 * dropped there (or on the import dialog) opens the BibTeX import with its entries previewed.
 */
const file = (name: string, type = "") => ({ name, type });

describe("a .bib file dropped on the Literature panel opens the import with its entries", () => {
    it("tells PDFs and a BibTeX file apart and ignores the rest", () => {
        expect(isBibFile(file("refs.BIB"))).toBe(true);
        expect(isBibFile(file("refs.txt", "text/plain"))).toBe(false);
        const { pdfs, bib } = sortDropped([file("a.pdf", "application/pdf"), file("notes.docx"), file("refs.bib"), file("b.pdf")]);
        expect(pdfs.map((f) => f.name)).toEqual(["a.pdf", "b.pdf"]);
        expect(bib?.name).toBe("refs.bib");
        expect(sortDropped([file("a.pdf")]).bib).toBeNull();
    });

    it("previews the dropped entries as soon as the import opens", async () => {
        const bib = "@article{vaswani2017, title={Attention is all you need}, eprint={1706.03762}}";
        const bibtexPreview = vi.fn(async () => ({
            rows: [
                { key: "vaswani2017", title: "Attention is all you need", identifier: "arXiv:1706.03762", match: "new", has_pdf: false },
                { key: "site", title: "A website", identifier: null, match: "new", other: true, has_pdf: false },
            ],
            problems: [{ code: "duplicate_key", key: "vaswani2017", line: 9, detail: "" }],
        }));
        const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { collections, shell } } });
        mount(BibtexImportDialog, {
            props: { api: { bibtexPreview } as unknown as RelatedApi, initial: bib, open: true },
            global: { plugins: [i18n] },
            attachTo: document.body,
        });
        await flushPromises();
        expect(bibtexPreview).toHaveBeenCalledWith(bib);
        expect(document.body.textContent).toContain("Attention is all you need");
        // A website is listed but not ticked, and nothing the reader could not take goes unsaid.
        expect(document.body.textContent).toContain("Import 1 entry");
        expect(document.body.textContent).toContain("Line 9: vaswani2017 is defined again");
        document.body.innerHTML = "";
    });
});
