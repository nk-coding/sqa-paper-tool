import { beforeEach, describe, expect, it, vi } from "vitest";
import { computed, defineComponent, h, ref } from "vue";
import { TooltipProvider } from "reka-ui";
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { createMemoryHistory, createRouter } from "vue-router";
import { i18n } from "@/i18n";

/** Where the PDF would be, the reader of a paper without one lets an editor pick the file; who may
 *  not edit only reads that there is none. */
const PAPER = { id: "p1", ref: "arxiv:2401.01234", title: "A paper", key: "smith2024paper", state: "missing",
    current_file_id: null, confidential: false, authors: [], year: 2024 };
const canEdit = ref(true);
const upload = vi.fn();
const upsert = vi.fn();
const api = { upload };
vi.mock("@/components/related/useRelatedPapers", () => ({
    useRelatedPapers: () => ({
        ctx: { projectId: computed(() => "proj"), api: computed(() => api), canEdit, guest: false,
            shareToken: null, manuscript: computed(() => true), to: () => "/", openFile: async () => undefined },
        store: { byId: (id: string) => (id === PAPER.id ? PAPER : undefined), upsert },
    }),
}));

// Loaded here, not in a test: a cold load of the view counts against the first test's time limit.
const { default: RelatedPaperView } = await import("./RelatedPaperView.vue");

async function reader() {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/", component: { template: "<div />" } }] });
    await router.push("/");
    const Host = defineComponent(() => () => h(TooltipProvider, null, () => h(RelatedPaperView, { paperId: PAPER.id })));
    const wrapper = mount(Host, {
        global: { plugins: [i18n, router], stubs: { PdfViewer: true, StructurePanel: true, PaperBibtexDialog: true } },
        attachTo: document.body,
    });
    await flushPromises();
    return wrapper;
}

async function pick(wrapper: Awaited<ReturnType<typeof reader>>, file: File) {
    const input = wrapper.find<HTMLInputElement>("[data-paper-upload-input]");
    Object.defineProperty(input.element, "files", { value: [file], configurable: true });
    await input.trigger("change");
    await flushPromises();
}

describe("a paper without a PDF offers editors an upload button in the reader", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        i18n.global.locale.value = "en";
        canEdit.value = true;
        upload.mockReset();
        upsert.mockReset();
    });

    it("opens the file picker and uploads the chosen PDF for this paper", async () => {
        const updated = { ...PAPER, current_file_id: "f1" };
        upload.mockResolvedValue({ paper: updated });
        const wrapper = await reader();
        const opened = vi.spyOn(wrapper.find<HTMLInputElement>("[data-paper-upload-input]").element, "click");
        await wrapper.find("[data-paper-upload]").trigger("click");
        expect(opened).toHaveBeenCalledOnce();
        const file = new File(["%PDF-"], "paper.pdf", { type: "application/pdf" });
        await pick(wrapper, file);
        expect(upload).toHaveBeenCalledWith(file, { paperId: PAPER.id });
        expect(upsert).toHaveBeenCalledWith(updated);
        wrapper.unmount();
    });

    it("says why an upload failed and drops the message on the next try", async () => {
        const wrapper = await reader();
        const file = new File(["%PDF-"], "paper.pdf", { type: "application/pdf" });
        upload.mockRejectedValueOnce(new Error("too large"));
        await pick(wrapper, file);
        expect(wrapper.text()).toContain("too large");
        upload.mockResolvedValueOnce({ paper: PAPER });
        await pick(wrapper, file);
        expect(wrapper.text()).not.toContain("too large");
        wrapper.unmount();
    });

    it("shows no button to who may not edit", async () => {
        canEdit.value = false;
        const wrapper = await reader();
        expect(wrapper.find("[data-paper-upload]").exists()).toBe(false);
        expect(wrapper.text()).toContain("This paper has no PDF yet.");
        wrapper.unmount();
    });
});
