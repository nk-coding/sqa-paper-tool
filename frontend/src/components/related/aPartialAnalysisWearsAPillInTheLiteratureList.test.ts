import { describe, expect, it } from "vitest";
import { mount, RouterLinkStub } from "@vue/test-utils";
import { createPinia } from "pinia";
import { createI18n } from "vue-i18n";
import en from "@/i18n/locales/en/library";
import type { ProjectPaper } from "@/types";
import PaperRow from "./PaperRow.vue";

/** A ready paper analysed without GROBID (backend `ingest/gaps.py`, `missing_layers`) is marked partial in
 *  the literature list; a complete one and one still processing are not. */
const paper = (state: ProjectPaper["state"], missing: string[] | undefined): ProjectPaper => ({
    id: "p1", ref: "arxiv:2601.00001", title: "A paper", authors: [], year: 2026, venue: null, doi: null,
    arxiv_id: "2601.00001", state, current_file_id: "f1", created_at: "", key: "paper2026", note: "",
    confidential: false, source: "upload", added_at: null, claim_count: 0, missing_layers: missing,
});

function pill(p: ProjectPaper) {
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { library: en } } });
    const w = mount(PaperRow, {
        props: { paper: p, to: "/", canEdit: false },
        global: { plugins: [createPinia(), i18n], stubs: { RouterLink: RouterLinkStub, TooltipHint: { template: "<span><slot /></span>" }, TooltipButton: true } },
    });
    return w.find("[data-partial]");
}

describe("a partial analysis wears a pill in the literature list", () => {
    it("marks a ready paper whose analysis lacks GROBID's layers", () => {
        expect(pill(paper("ready", ["sections", "references", "citations"])).text()).toBe("Partial");
    });

    it("leaves complete papers, unknown ones and papers not ready unmarked", () => {
        expect(pill(paper("ready", [])).exists()).toBe(false);
        expect(pill(paper("ready", undefined)).exists()).toBe(false);
        expect(pill(paper("processing", ["sections", "references", "citations"])).exists()).toBe(false);
    });
});
