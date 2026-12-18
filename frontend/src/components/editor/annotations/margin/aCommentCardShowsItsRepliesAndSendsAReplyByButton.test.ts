// Guard: a comment card shows its replies by default and folds them on request (remembered per
// thread), resolve sits at the card's top, and a reply can be sent with a button as well as Enter.
// Opening a card puts the cursor into its reply box, but never takes the focus from the editor.
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import { defineComponent, h, nextTick, ref } from "vue";
import { mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { TooltipProvider } from "reka-ui";
import en from "@/i18n/locales/en/annotations";
import { foldedThreads } from "@/lib/annotations/margin";
import type { Thread } from "@/lib/annotations/types";
import ThreadCard from "./ThreadCard.vue";

const comment = (id: string, body: string) => ({ id, author: { id: "u1", display_name: "Ada" }, guest_name: null, body, created_at: "2026-12-16T10:00:00Z", edited_at: null });
const thread = (resolved = false) => ({
    id: "th1",
    anchor: { id: "a1", file_id: "f1", path: "main.tex", start: 0, end: 4, quote: "text", state: "ok", confidence: 1, rel_start: null, rel_end: null },
    created_by: null, guest_name: null, created_at: "2026-12-16T10:00:00Z", resolved_at: resolved ? "2026-12-16T11:00:00Z" : null,
    comments: [comment("c1", "First"), comment("c2", "Second"), comment("c3", "Third")],
}) as Thread;

function card(props: { expanded?: boolean; resolved?: boolean } = {}) {
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { annotations: en } } });
    const Host = defineComponent({
        emits: ["reply", "resolve"],
        setup: (_, { emit }) => () => h(TooltipProvider, () => h(ThreadCard, {
            thread: thread(props.resolved), expanded: props.expanded ?? false, canComment: true, meId: "u1",
            onReply: (b: string) => emit("reply", b), onResolve: () => emit("resolve"),
        })),
    });
    return mount(Host, { global: { plugins: [i18n] }, attachTo: document.body });
}

// The card reads the live text of its passage from the annotations store (AnchorOriginNote).
beforeEach(() => setActivePinia(createPinia()));
afterEach(() => {
    foldedThreads.clear();
    document.body.innerHTML = "";
});

describe("a comment card", () => {
    it("shows every reply when not focused and folds them on request", async () => {
        const w = card();
        expect(w.findAll("[data-thread-comment]").map((c) => c.text())).toEqual([expect.stringContaining("First"), expect.stringContaining("Second"), expect.stringContaining("Third")]);
        await w.find("[data-testid=thread-replies-toggle]").trigger("click");
        expect(w.findAll("[data-thread-comment]")).toHaveLength(1);
        expect(w.find("[data-testid=thread-replies-toggle]").text()).toContain("Show 2 replies");
        expect(foldedThreads.has("th1")).toBe(true);
    });

    it("puts resolve in the first comment's header, above the replies", () => {
        const w = card({ expanded: true });
        const first = w.find("[data-thread-comment=first]");
        expect(first.find("[data-testid=thread-resolve]").exists()).toBe(true);
        expect(w.find("[data-thread-comment=reply] [data-testid=thread-resolve]").exists()).toBe(false);
        w.find("[data-testid=thread-resolve]").trigger("click");
        expect(w.emitted("resolve")).toHaveLength(1);
    });

    it("offers reopen at the top of a resolved card", () => {
        const w = card({ expanded: true, resolved: true });
        expect(w.find("[data-thread-comment=first] [data-testid=thread-reopen]").exists()).toBe(true);
        expect(w.find("textarea").exists()).toBe(false);
    });

    it("sends a reply with the send button", async () => {
        const w = card({ expanded: true });
        const send = w.find("[data-testid=thread-send-reply]");
        expect(send.attributes("disabled")).toBeDefined();
        await w.find("textarea").setValue("  Thanks  ");
        await nextTick();
        await send.trigger("click");
        expect(w.emitted("reply")).toEqual([["Thanks"]]);
        expect((w.find("textarea").element as HTMLTextAreaElement).value).toBe("");
    });

    it("sends a reply with Enter (the mention box hands the key on)", async () => {
        const w = card({ expanded: true });
        await w.find("textarea").setValue("Agreed");
        await w.find("textarea").trigger("keydown", { key: "Enter" });
        expect(w.emitted("reply")).toEqual([["Agreed"]]);
    });

    describe("opening it", () => {
        const opened = async (before: () => void) => {
            const expanded = ref(false);
            const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { annotations: en } } });
            const Host = defineComponent(() => () => h(TooltipProvider, () => h("article", { "data-margin-card": "th1" }, [
                h(ThreadCard, { thread: thread(), expanded: expanded.value, canComment: true, meId: "u1" }),
            ])));
            const w = mount(Host, { global: { plugins: [i18n] }, attachTo: document.body });
            before();
            expanded.value = true;
            await nextTick();
            await nextTick();
            return w;
        };

        it("puts the cursor into the reply box after a click on the card", async () => {
            const w = await opened(() => (document.activeElement as HTMLElement | null)?.blur());
            expect(document.activeElement).toBe(w.find("textarea").element);
        });

        it("leaves the cursor where it is when the highlight was clicked in the editor", async () => {
            const editor = document.body.appendChild(document.createElement("textarea"));
            await opened(() => editor.focus());
            expect(document.activeElement).toBe(editor);
        });
    });
});
