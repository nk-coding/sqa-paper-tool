import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import collections from "@/i18n/locales/en/collections";
import editor from "@/i18n/locales/en/editor";
import shell from "@/i18n/locales/en/shell";
import ImportProjectDialog from "./ImportProjectDialog.vue";

/**
 * docs/guide/writing.md, "Import from Overleaf or a folder": the same dialog takes an ordinary LaTeX ZIP. It
 * says which main file and engine it guessed and what it left out, and offers *Move to Literature* per .bib
 * without moving anything itself.
 */
const report = {
    kind: "latex", project: { id: "np", slug: "np", title: "My Paper" }, files: 4,
    main: "paper.tex", documents: ["paper.tex", "letter.tex"], engine: "pdflatex", engine_from: "default", notes: ["latexmkrc"],
    literature: 0, bibs: [{ id: "b1", path: "refs.bib", papers: 3 }],
    skipped: [{ path: "-old.tex", reason: "name" }], converted: ["paper.tex"],
};
const archive = vi.hoisted(() => ({ startImport: vi.fn(async () => ({ id: 7 })), importStatus: vi.fn() }));
const plan = vi.hoisted(() => vi.fn(async () => ({ path: "refs.bib", rows: [], problems: [], loads: [], asks: false })));
const move = vi.hoisted(() => vi.fn());
vi.mock("@/lib/projectArchive", async (orig) => ({ ...(await orig<object>()), archiveApi: archive }));
vi.mock("@/lib/relatedApi", async (orig) => ({ ...(await orig<object>()), relatedApi: () => ({ bibMovePlan: plan, bibMove: move }) }));
vi.mock("vue-router", () => ({ useRouter: () => ({ push: vi.fn() }) }));

describe("a LaTeX ZIP imports in the same dialog as a project archive", () => {
    afterEach(() => { document.body.innerHTML = ""; });

    it("shows what it guessed and left out, and moves references only when asked", async () => {
        archive.importStatus.mockResolvedValue({ id: 7, status: "done", report });
        const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { collections, editor, shell } } });
        const file = new File(["zip"], "My_Paper.zip", { type: "application/zip" });
        const w = mount(ImportProjectDialog, { props: { open: true, file }, global: { plugins: [i18n] }, attachTo: document.body });
        await flushPromises();
        const shown = document.querySelector("[data-latex-import-report]")!;
        expect(shown.querySelector("[data-latex-import-main]")!.textContent).toContain("paper.tex");
        expect(shown.querySelector("[data-latex-import-engine]")!.textContent).toContain("pdflatex");
        expect(shown.textContent).toContain("does not say which compiler was set there");
        expect(shown.textContent).toContain("Converted to UTF-8: paper.tex");
        expect(shown.querySelector("[data-latex-import-skipped]")!.textContent).toContain("-old.tex");
        expect(w.emitted("imported")).toHaveLength(1);
        expect(plan).not.toHaveBeenCalled();
        shown.querySelector<HTMLButtonElement>("[data-latex-import-move='refs.bib']")!.click();
        await flushPromises();
        expect(plan).toHaveBeenCalledWith("b1");
        expect(move).not.toHaveBeenCalled();
    });
});
