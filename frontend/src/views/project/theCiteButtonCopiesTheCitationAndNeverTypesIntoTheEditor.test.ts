import { beforeEach, describe, expect, it, vi } from "vitest";
import { computed, defineComponent, h } from "vue";
import { TooltipProvider } from "reka-ui";
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { createMemoryHistory, createRouter } from "vue-router";
import { i18n } from "@/i18n";

/** The reader's *Cite* button puts `\cite{key}` on the clipboard and never edits the manuscript: the
 *  editor's cursor may be anywhere, so the person pastes the citation where it belongs. */
const copied = vi.hoisted(() => [] as string[]);
vi.mock("@/lib/paper", async (orig) => ({
    ...(await orig<typeof import("@/lib/paper")>()),
    copyText: async (text: string) => (copied.push(text), true),
}));

const PAPER = { id: "p1", ref: "arxiv:2401.01234", title: "A paper", key: "smith2024paper", state: "ready",
    current_file_id: null, confidential: false, authors: [], year: 2024 };
vi.mock("@/components/related/useRelatedPapers", () => ({
    useRelatedPapers: () => ({
        ctx: { projectId: computed(() => "proj"), api: computed(() => null), canEdit: computed(() => true), guest: false,
            shareToken: null, manuscript: computed(() => true), to: () => "/", openFile: async () => undefined },
        store: { byId: (id: string) => (id === PAPER.id ? PAPER : undefined), upsert: () => undefined },
    }),
}));

describe("the Cite button copies the citation and never types into the editor", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        i18n.global.locale.value = "en";
        copied.length = 0;
    });

    it("copies \\cite{key} and says so", async () => {
        const { default: RelatedPaperView } = await import("./RelatedPaperView.vue");
        const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/", component: { template: "<div />" } }] });
        await router.push("/");
        const Host = defineComponent(() => () => h(TooltipProvider, null, () => h(RelatedPaperView, { paperId: PAPER.id })));
        const wrapper = mount(Host, {
            global: { plugins: [i18n, router], stubs: { PdfViewer: true, StructurePanel: true, PaperBibtexDialog: true } },
            attachTo: document.body,
        });
        await flushPromises();
        const button = wrapper.find("[data-cite]");
        expect(button.exists()).toBe(true);
        await button.trigger("click");
        await flushPromises();
        expect(copied).toEqual(["\\cite{smith2024paper}"]);
        expect(button.text()).toContain("Copied");
        wrapper.unmount();
    });
});
