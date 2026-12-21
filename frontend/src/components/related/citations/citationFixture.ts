/**
 * Shared set-up of the reference card guards: a project context whose API serves one paper's markers
 * and references (one reference is a paper of the project, one is not), router, pinia and i18n.
 */
import { computed, defineComponent, h, type Component } from "vue";
import { vi } from "vitest";
import { mount } from "@vue/test-utils";
import { createPinia } from "pinia";
import { createI18n } from "vue-i18n";
import en from "@/i18n/locales/en/library";
import type { PaperCitations } from "@/lib/paperCitations";

export const CITATIONS: PaperCitations = {
    paper_id: "citing",
    markers: [{ sentence: "s:4", ref_key: "ref:2", marker: "[2]", label: "[2]", page: 1, rects: [[100, 200, 112, 210]] }],
    references: [
        {
            key: "ref:1", label: "[1]", page: 9, locator: { page: 9, rects: [[50, 60, 500, 70]] },
            reference: { authors: ["A. Vaswani"], title: "Attention is all you need", year: 2017, arxiv: "1706.03762" },
            match: { paper_id: "attention", ref: "arxiv:1706.03762", title: "Attention is all you need", year: 2017, how: "arxiv" },
        },
        {
            key: "ref:2", label: "[2]", page: 9, locator: { page: 9, rects: [[50, 80, 500, 90]] },
            reference: { authors: ["K. Cho"], title: "Learning phrase representations", year: 2014, doi: "10.3115/v1/D14-1179" },
            match: null,
        },
    ],
};

export function citationApi() {
    return {
        citations: vi.fn(async () => CITATIONS),
        add: vi.fn(async () => ({ paper: { id: "cho", ref: "doi:10.3115/v1/d14-1179", title: "Learning phrase representations", year: 2014 }, reused: false })),
    };
}

/** The project context (`useRelated`, mocked by the guards) serving `api`. */
export function projectContext(api: ReturnType<typeof citationApi>, canEdit = true) {
    return {
        projectId: computed(() => "p1"),
        api: computed(() => api),
        canEdit: computed(() => canEdit),
        guest: false,
        to: (target: string, params: Record<string, string> = {}, query: Record<string, string> = {}) => ({ target, params, query }),
    };
}

/** Mounts `inner` (a render function) with i18n and pinia, attached to the document (the card teleports). */
export function mountInPage(inner: () => ReturnType<typeof h>) {
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { library: en } } });
    const Root: Component = defineComponent({ setup: () => inner });
    return mount(Root, { attachTo: document.body, global: { plugins: [i18n, createPinia()] } });
}
