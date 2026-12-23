import { describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import editor from "@/i18n/locales/en/editor";
import shell from "@/i18n/locales/en/shell";
import ImportProjectDialog from "./ImportProjectDialog.vue";
import { isProjectZip } from "./archiveFile";

/**
 * docs/guide/writing.md, "Import project": a project archive dropped on the project list (or on the
 * import dialog) is imported at once, as one chosen with *Choose archive*; other files are ignored.
 */
const api = vi.hoisted(() => ({
    startImport: vi.fn(async () => ({ id: 7 })),
    importStatus: vi.fn(async () => ({
        id: 7, status: "done",
        report: { project: { id: "np", slug: "np", title: "Moved" }, trusted: true, trust: "signed", members: [], invited: [], by_name: [], rows: {}, dropped: {}, embeddings: "none" },
    })),
}));
vi.mock("@/lib/projectArchive", async (orig) => ({ ...(await orig<object>()), archiveApi: api }));
vi.mock("vue-router", () => ({ useRouter: () => ({ push: vi.fn() }) }));

describe("a project archive dropped on the project list is imported", () => {
    it("takes any .zip, which the import job tells apart by content", () => {
        expect(isProjectZip({ name: "thesis.sqaproj.zip", type: "" })).toBe(true);
        expect(isProjectZip({ name: "paper.pdf", type: "application/pdf" })).toBe(false);
    });

    it("imports the dropped archive as soon as the dialog opens", async () => {
        const file = new File(["zip"], "thesis.sqaproj.zip", { type: "application/zip" });
        const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { editor, shell } } });
        const w = mount(ImportProjectDialog, { props: { open: true, file }, global: { plugins: [i18n] }, attachTo: document.body });
        await flushPromises();
        expect(api.startImport).toHaveBeenCalledWith(file);
        expect(document.body.querySelector("[data-import-report]")?.textContent).toContain("Moved");
        expect(w.emitted("imported")).toHaveLength(1);
        document.body.innerHTML = "";
    });
});
