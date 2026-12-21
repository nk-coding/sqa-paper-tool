import { describe, expect, it } from "vitest";
import { defineComponent, h } from "vue";
import { mount, RouterLinkStub } from "@vue/test-utils";
import { createPinia } from "pinia";
import { createI18n } from "vue-i18n";
import en from "@/i18n/locales/en/library";
import type { ProjectPaper } from "@/types";
import PaperRow from "./PaperRow.vue";

/** The project's note under a paper in the literature list is plain text: a click on it does not start
 *  editing (that happened by accident); editors change it from the row's menu ("…" or right-click),
 *  which also adds one. The row has no hover actions: its actions are that menu's entries. */
const paper: ProjectPaper = {
    id: "p1", ref: "arxiv:2601.00001", title: "A paper", authors: [], year: 2026, venue: null, doi: null,
    arxiv_id: "2601.00001", state: "ready", current_file_id: "f1", created_at: "", key: "paper2026",
    note: "Read section 4", confidential: false, source: "upload", added_at: null, claim_count: 0,
};

const slot = defineComponent({ setup: (_, { slots }) => () => h("div", slots.default?.()) });
const item = defineComponent({
    emits: ["select"],
    setup: (_, { slots, emit, attrs }) => () => h("button", { ...attrs, type: "button", onClick: () => emit("select", new Event("select")) }, slots.default?.()),
});

function row(canEdit: boolean) {
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { library: en } } });
    return mount(PaperRow, {
        props: { paper, to: "/", canEdit },
        attachTo: document.body,
        global: {
            plugins: [createPinia(), i18n],
            stubs: {
                RouterLink: RouterLinkStub,
                TooltipHint: slot,
                TooltipButton: true,
                ContextMenu: slot, ContextMenuTrigger: slot, ContextMenuContent: slot, ContextMenuItem: item, ContextMenuSeparator: true,
                DropdownMenu: slot, DropdownMenuTrigger: slot, DropdownMenuContent: slot, DropdownMenuItem: item, DropdownMenuSeparator: true,
            },
        },
    });
}
const field = (w: ReturnType<typeof row>) => w.find("input:not([type=file])");

describe("a paper's note opens for editing only from its action", () => {
    it("shows the note as text that a click does not turn into a field", async () => {
        const w = row(true);
        const note = w.find("[data-paper-note]");
        expect(note.text()).toBe("Read section 4");
        expect(note.element.tagName).not.toBe("BUTTON");
        await note.trigger("click");
        expect(field(w).exists()).toBe(false);
        w.unmount();
    });

    it("lets an editor edit the note from the row's menu", async () => {
        const w = row(true);
        const action = w.find("[data-row-note]");
        expect(action.text()).toBe("Edit the note");
        await action.trigger("click");
        expect((field(w).element as HTMLInputElement).value).toBe("Read section 4");
        w.unmount();
    });

    it("offers the same entries in the '…' menu and on right-click, and readers only the BibTeX entry", () => {
        const editor = row(true);
        for (const sel of ["[data-row-bibtex]", "[data-row-note]", "[data-confidential]", "[data-row-remove]"]) {
            expect(editor.findAll(sel)).toHaveLength(2);
        }
        editor.unmount();
        const reader = row(false);
        expect(reader.findAll("[data-row-bibtex]")).toHaveLength(2);
        expect(reader.find("[data-row-note]").exists()).toBe(false);
        expect(reader.find("[data-row-remove]").exists()).toBe(false);
        reader.unmount();
    });

    it("has no actions that appear on hover", () => {
        const w = row(true);
        expect(w.find("[data-row-actions]").exists()).toBe(false);
        expect(w.html()).not.toMatch(/group-hover:/);
        w.unmount();
    });
});
