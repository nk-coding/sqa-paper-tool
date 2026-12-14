import { afterEach, describe, expect, it } from "vitest";
import { mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import type { ProjectPaper } from "@/types";
import ChatStart from "./ChatStart.vue";

/**
 * The chat view without an open chat shows the composer, focused, instead of a "new chat"
 * button; the first message starts the chat over all papers unless some were picked
 * (docs/guide/chat.md).
 */
let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
});

const papers = [
    { id: "p1", ref: "arxiv:1", title: "One", state: "ready" },
    { id: "p2", ref: "arxiv:2", title: "Two", state: "ready" },
] as unknown as ProjectPaper[];

function mountStart(presetPapers?: string[]) {
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    wrapper = mount(ChatStart, { props: { papers, presetPapers }, global: { plugins: [i18n] }, attachTo: document.body });
    return wrapper;
}

async function type(w: VueWrapper, text: string) {
    const field = w.get("textarea");
    await field.setValue(text);
    await field.trigger("keydown", { key: "Enter" });
}

describe("starting a chat", () => {
    it("focuses the composer at once and has no new chat button", () => {
        const w = mountStart();
        expect(document.activeElement).toBe(w.get("textarea").element);
        expect(w.text()).not.toContain("New chat");
    });

    it("sends the first message with the whole project as scope by default", async () => {
        const w = mountStart();
        expect(w.get("[data-chat-scope]").text()).toContain("All papers (2)");
        await type(w, "What do they propose?");
        expect(w.emitted("start")).toEqual([["What do they propose?", {}]]);
    });

    it("keeps the papers picked beforehand as the chat's scope", async () => {
        const w = mountStart(["p2"]);
        expect(w.get("[data-chat-scope]").text()).toContain("1 paper");
        await type(w, "Summarise it");
        expect(w.emitted("start")).toEqual([["Summarise it", { paper_ids: ["p2"] }]]);
    });
});
