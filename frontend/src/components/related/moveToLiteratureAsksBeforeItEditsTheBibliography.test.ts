import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import collections from "@/i18n/locales/en/collections";
import shell from "@/i18n/locales/en/shell";
import type { RelatedApi } from "@/lib/relatedApi";
import type { BibMovePlan } from "@/types";
import MoveBibDialog from "./MoveBibDialog.vue";

/**
 * docs/guide/writing-references.md, "Move a .bib to Literature": sqa-refs joins the bibliography only
 * after an explicit yes. Nothing is preselected, and a "no" is sent as a copy.
 */
const plan = (managed: boolean): BibMovePlan => ({
    path: "refs.bib", asks: !managed, problems: [],
    loads: [{ path: "main.tex", line: 7, command: "bibliography", managed }],
    rows: [
        { key: "smith", title: "BERT", identifier: null, match: "new", has_pdf: false },
        { key: "site", title: "A website", identifier: null, match: "new", other: true, has_pdf: false },
    ],
});
const result = { added: 1, created: 1, moved: [], kept: [], copied_only: true, changed: [], emptied: false, problems: [] };

async function open(managed: boolean) {
    const bibMove = vi.fn(async () => result);
    const api = { bibMovePlan: vi.fn(async () => plan(managed)), bibMove } as unknown as RelatedApi;
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { collections, shell } } });
    mount(MoveBibDialog, { props: { api, fileId: "f1", open: true }, global: { plugins: [i18n] }, attachTo: document.body });
    await flushPromises();
    const run = document.querySelector<HTMLButtonElement>("[data-move-bib-run]")!;
    return { bibMove, run };
}

describe("Move to Literature asks before it edits the bibliography", () => {
    afterEach(() => { document.body.innerHTML = ""; });

    it("waits for an answer, and a no only copies", async () => {
        const { bibMove, run } = await open(false);
        expect(document.querySelector("[data-move-bib-ask]")!.textContent).toContain("main.tex (line 7)");
        expect(document.querySelector("[role=radio][data-state=checked]")).toBeNull();
        expect(run.disabled).toBe(true);
        document.querySelector<HTMLButtonElement>("[data-move-bib-copy]")!.click();
        await flushPromises();
        expect(run.disabled).toBe(false);
        run.click();
        await flushPromises();
        expect(bibMove).toHaveBeenCalledWith("f1", ["smith"], false);
        expect(document.querySelector("[data-move-bib-result]")!.textContent).toContain("refs.bib was not changed.");
    });

    it("has nothing to ask when the documents load sqa-refs already", async () => {
        const { bibMove, run } = await open(true);
        expect(document.querySelector("[data-move-bib-ask]")).toBeNull();
        run.click();
        await flushPromises();
        expect(bibMove).toHaveBeenCalledWith("f1", ["smith"], false);
    });
});
