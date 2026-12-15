import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import type { ExcerptBudgetUse } from "@/lib/writing/types";

/**
 * ADR 3 §8: the project owner sees, per member and confidential paper, how much of its lifetime
 * excerpt budget (a quarter of the paper's text) the member's agent tokens used, and resets it.
 */
const row: ExcerptBudgetUse = {
    user_id: "u-1", username: "ada", display_name: "Ada", paper_id: "p-1", paper_title: "Secret paper",
    paper_ref: "sqa:1", used: 750, cap: 1000, last_at: "2026-12-15T10:00:00Z",
};
const state = vi.hoisted(() => ({ usage: [] as unknown[], resets: [] as [string, string][] }));
vi.mock("@/lib/writing/api", () => ({
    projectApi: () => ({
        excerptBudgets: async () => ({ share: 0.25, usage: state.usage }),
        resetExcerptBudget: async (userId: string, paperId: string) => {
            state.resets.push([userId, paperId]);
            state.usage = [];
            return { used_before: 750 };
        },
    }),
}));

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
});

async function open() {
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const ExcerptBudgets = (await import("./ExcerptBudgets.vue")).default;
    wrapper = mount(ExcerptBudgets, { props: { projectId: "pr-1" }, global: { plugins: [i18n] } });
    await flushPromises();
    return wrapper;
}

describe("excerpt budgets in the project settings", () => {
    it("lists a member's use of a confidential paper and resets it", async () => {
        state.usage = [row];
        state.resets = [];
        const w = await open();
        const item = w.get("[data-testid=excerpt-budget-row]");
        expect(item.text()).toContain("Secret paper");
        expect(item.text()).toContain("Ada");
        expect(item.text()).toContain("75 %");
        await item.get("button").trigger("click");
        await flushPromises();
        expect(state.resets).toEqual([["u-1", "p-1"]]);
        expect(w.findAll("[data-testid=excerpt-budget-row]")).toHaveLength(0);
    });

    it("says so when no agent read a confidential paper", async () => {
        state.usage = [];
        const w = await open();
        expect(w.text()).toContain("No agent has read a confidential paper");
    });
});
