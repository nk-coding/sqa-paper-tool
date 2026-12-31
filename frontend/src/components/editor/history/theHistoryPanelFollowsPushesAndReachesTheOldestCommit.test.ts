import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import { TooltipProvider } from "@/components/ui/tooltip";
import { i18n } from "@/i18n";
import type { Commit } from "@/lib/writing/types";
import { EDITOR_SESSION } from "../shell/inject";
import type { EditorSession } from "../shell/session";
import HistoryPanel from "./HistoryPanel.vue";

const commitsOf = (n: number, prefix = "c"): Commit[] =>
    Array.from({ length: n }, (_, i) => ({ sha: `${prefix}-${n - i}-`.padEnd(40, "0"), message: `${prefix} ${n - i}`, authors: ["A"], at: "2026-01-01T00:00:00Z", files: [] }));

async function panel(initial: Commit[]) {
    const server = { commits: initial };
    const history = vi.fn(async (limit: number, skip = 0) => server.commits.slice(skip, skip + limit));
    let announce = () => {};
    const session = {
        api: { git: async () => ({ clone_url: "https://x/git/p.git" }), history, versions: async () => [] },
        ctx: { canEdit: ref(false), onEvent: (_: string, fn: () => void) => ((announce = fn), () => {}) },
    } as unknown as EditorSession;
    const w = mount({ components: { HistoryPanel, TooltipProvider }, template: "<TooltipProvider><HistoryPanel /></TooltipProvider>" },
        { global: { plugins: [i18n], provide: { [EDITOR_SESSION as symbol]: session }, stubs: { GitSetupHint: true } } });
    await flushPromises();
    return { w, server, history, push: () => announce(), rows: () => w.findAll("[data-row]") };
}

describe("the history panel", () => {
    beforeEach(() => {
        i18n.global.locale.value = "en";
    });

    it("loads older commits page by page down to the first one", async () => {
        const { w, rows } = await panel(commitsOf(120));
        expect(rows()).toHaveLength(50);
        await w.get("[data-history-older]").trigger("click");
        await flushPromises();
        expect(rows()).toHaveLength(100);
        await w.get("[data-history-older]").trigger("click");
        await flushPromises();
        expect(rows()).toHaveLength(120);
        expect(rows()[119].text()).toContain("c 1");
        expect(w.find("[data-history-older]").exists()).toBe(false);
    });

    it("shows a pushed history at once, even when an older answer arrives last", async () => {
        const { server, history, push, rows } = await panel(commitsOf(1, "starter"));
        let late: (c: Commit[]) => void = () => {};
        history.mockImplementationOnce(() => new Promise((r) => (late = r)));
        push();
        server.commits = commitsOf(3, "pushed");
        push();
        await flushPromises();
        late(commitsOf(1, "starter"));
        await flushPromises();
        expect(rows().map((r) => r.text().includes("pushed"))).toEqual([true, true, true]);
    });
});
