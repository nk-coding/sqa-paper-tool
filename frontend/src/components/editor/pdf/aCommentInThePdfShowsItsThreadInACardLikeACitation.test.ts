import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { effectScope, reactive } from "vue";
import { i18n } from "@/i18n";
import { CARD_HIDE_MS, CARD_SHOW_MS } from "@/components/pdf/hoverCard";
import type { Suggestion, Thread } from "@/lib/annotations/types";
import { useItemHover } from "./itemHover";
import PdfItemCard from "./PdfItemCard.vue";

const comment = (n: number) => ({ id: `c${n}`, author: { id: "u", display_name: "Sam" }, guest_name: null, body: `text ${n}`, created_at: "2026-12-31T12:00:00Z", edited_at: null });
const thread = (id: string, n: number) => ({ id, anchor: {}, comments: Array.from({ length: n }, (_, i) => comment(i + 1)), resolved_at: null }) as unknown as Thread;
const BOX = new DOMRect(10, 20, 100, 12);

beforeEach(() => {
    vi.useFakeTimers();
    setActivePinia(createPinia());
});
afterEach(() => {
    vi.useRealTimers();
    document.body.innerHTML = "";
});

describe("a comment in the PDF shows its thread in a card like a citation", () => {
    it("after the pointer rested on its mark, until it left; a claim shows none; a deleted one goes", () => {
        const store = reactive({ threads: [thread("t", 1)], suggestions: [] as Suggestion[] });
        const scope = effectScope();
        const h = scope.run(() => useItemHover(store))!;
        h.onItemHover("claim", BOX);
        vi.advanceTimersByTime(CARD_SHOW_MS);
        expect(h.card.value).toBeNull();
        h.onItemHover("t", BOX);
        expect(h.card.value).toBeNull();
        vi.advanceTimersByTime(CARD_SHOW_MS);
        expect(h.card.value).toMatchObject({ kind: "thread", thread: { id: "t" } });
        h.onItemHover(null, null);
        vi.advanceTimersByTime(CARD_HIDE_MS);
        expect(h.card.value).toBeNull();
        h.onItemHover("t", BOX);
        vi.advanceTimersByTime(CARD_SHOW_MS);
        store.threads = [];
        expect(h.card.value).toBeNull();
        scope.stop();
    });

    it("with its first comment, the latest replies and its actions", async () => {
        const w = mount(PdfItemCard, { props: { card: { kind: "thread", thread: thread("t", 6), box: BOX }, canResolve: true }, global: { plugins: [i18n] } });
        const card = document.querySelector<HTMLElement>("[data-pdf-item-card]")!;
        expect(card.textContent).toContain("Sam");
        expect([1, 2, 3, 4, 5, 6].filter((n) => card.textContent!.includes(`text ${n}`))).toEqual([1, 4, 5, 6]);
        const buttons = card.querySelectorAll("button");
        expect(buttons).toHaveLength(2);
        buttons[0].click();
        buttons[1].click();
        expect(w.emitted("open")).toHaveLength(1);
        expect(w.emitted("resolve")).toEqual([["t"]]);
        await w.setProps({ canResolve: false });
        expect(card.querySelectorAll("button")).toHaveLength(1);
        w.unmount();
    });
});
