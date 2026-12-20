import { describe, expect, it } from "vitest";
import { mount, RouterLinkStub } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import en from "@/i18n/locales/en/library";
import type { ProjectPaper } from "@/types";
import PaperRow from "./PaperRow.vue";

/** The project's note under a paper in the literature list is plain text: a click on it does not start
 *  editing (that happened by accident); editors change it through the note action, which also adds one. */
const paper: ProjectPaper = {
    id: "p1", ref: "arxiv:2601.00001", title: "A paper", authors: [], year: 2026, venue: null, doi: null,
    arxiv_id: "2601.00001", state: "ready", current_file_id: "f1", created_at: "", key: "paper2026",
    note: "Read section 4", confidential: false, source: "upload", added_at: null, claim_count: 0,
};

function row(canEdit: boolean) {
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { library: en } } });
    return mount(PaperRow, {
        props: { paper, to: "/", canEdit },
        attachTo: document.body,
        global: {
            plugins: [i18n],
            stubs: {
                RouterLink: RouterLinkStub,
                TooltipHint: { template: "<span><slot /></span>" },
                TooltipButton: { props: ["tooltip"], template: "<button type='button' :aria-label='tooltip'><slot /></button>" },
            },
        },
    });
}

describe("a paper's note opens for editing only from its action", () => {
    it("shows the note as text that a click does not turn into a field", async () => {
        const w = row(true);
        const note = w.find("[data-paper-note]");
        expect(note.text()).toBe("Read section 4");
        expect(note.element.tagName).not.toBe("BUTTON");
        await note.trigger("click");
        expect(w.find("input:not([type=file])").exists()).toBe(false);
        w.unmount();
    });

    it("lets an editor edit the note from the note action", async () => {
        const w = row(true);
        const action = w.find("[data-row-note]");
        expect(action.attributes("aria-label")).toBe("Edit the note");
        await action.trigger("click");
        expect((w.find("input:not([type=file])").element as HTMLInputElement).value).toBe("Read section 4");
        w.unmount();
    });

    it("offers readers no note action", () => {
        const w = row(false);
        expect(w.find("[data-row-note]").exists()).toBe(false);
        w.unmount();
    });
});
