import { describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import de from "@/i18n/locales/de/settings";
import en from "@/i18n/locales/en/settings";
import AdminProjectsView from "@/views/AdminProjectsView.vue";
import view from "@/views/AdminProjectsView.vue?raw";
import { i18n as appI18n } from "@/i18n";
import * as usage from "./projectUsage";
import {
    formatCount, formatDuration, quotaPercent, sortRows, totals,
    type LlmFigures, type ProjectUsage, type UsageOverview,
} from "./projectUsage";

const NO_LLM: LlmFigures = { prompt_30d: 0, completion_30d: 0, prompt: 0, completion: 0, models: [] };

function row(prefix: string, over: Partial<ProjectUsage> = {}): ProjectUsage {
    return {
        title_prefix: prefix,
        owner: { username: prefix.toLowerCase(), display_name: "" },
        storage: { files: 1, bytes: 0, paper_files: 0, paper_bytes: 0 },
        git_bytes: 0,
        llm: NO_LLM,
        builds: { count_30d: 0, ms_30d: 0, ms_total: 0 },
        agents: { calls_30d: 0, chars_30d: 0 },
        ...over,
    };
}

const big = row("Big…", { storage: { files: 3, bytes: 1000, paper_files: 1, paper_bytes: 5000 }, git_bytes: 10 });
const chatty = row("Cha…", {
    storage: { files: 2, bytes: 2000, paper_files: 0, paper_bytes: 0 },
    llm: { prompt_30d: 900, completion_30d: 100, prompt: 9000, completion: 1000,
        models: [{ model: "qwen", prompt_30d: 900, completion_30d: 100, prompt: 9000, completion: 1000 }] },
    agents: { calls_30d: 3, chars_30d: 1200 },
});

describe("the admin project usage overview", () => {
    it("sorts by storage (files plus paper PDFs) descending by default and by any other figure", () => {
        expect(sortRows([chatty, big], "storage").map((r) => r.title_prefix)).toEqual(["Big…", "Cha…"]);
        expect(sortRows([big, chatty], "tokens").map((r) => r.title_prefix)).toEqual(["Cha…", "Big…"]);
        expect(sortRows([big, chatty], "tokens", true).map((r) => r.title_prefix)).toEqual(["Big…", "Cha…"]);
        expect(sortRows([chatty, big], "git")[0]).toBe(big);
        expect(sortRows([big, chatty], "agents")[0]).toBe(chatty);
    });

    it("sums every project and the model calls tied to no project in the totals row", () => {
        const unattributed: LlmFigures = { prompt_30d: 10, completion_30d: 0, prompt: 10, completion: 0,
            models: [{ model: "embed", prompt_30d: 10, completion_30d: 0, prompt: 10, completion: 0 }] };
        const overview: UsageOverview = {
            window_days: 30, git_cache_seconds: 300, projects: [big, chatty], unattributed_llm: unattributed,
            disk: { blob_bytes: 0, database_bytes: 0 },
            quota: { project_max_mb: 2048, project_max_files: 20000, git_repo_max_mb: 1024 },
        };
        const sum = totals(overview);
        expect(sum.storage).toEqual({ files: 5, bytes: 3000, paper_files: 1, paper_bytes: 5000 });
        expect(sum.llm.prompt).toBe(9010);
        expect(sum.llm.models.map((m) => m.model)).toEqual(["embed", "qwen"]);
        expect(sum.agents).toEqual({ calls_30d: 3, chars_30d: 1200 });
    });

    it("shows in the totals row what the server really uses, a file several projects hold counted once", async () => {
        const MB = 1024 * 1024;
        const copy = (prefix: string) => row(prefix, { storage: { files: 1, bytes: 10 * MB, paper_files: 1, paper_bytes: 40 * MB } });
        vi.spyOn(usage, "loadUsage").mockResolvedValue({
            window_days: 30, git_cache_seconds: 300, projects: [copy("One…"), copy("Two…")], unattributed_llm: NO_LLM,
            quota: { project_max_mb: 2048, project_max_files: 20000, git_repo_max_mb: 1024 },
            disk: { blob_bytes: 50 * MB, database_bytes: 20 * MB },
        });
        appI18n.global.locale.value = "en";
        const wrapper = mount(AdminProjectsView, {
            global: { plugins: [appI18n], stubs: { AppHeader: true, PageShell: { template: "<div><slot /></div>" } } },
        });
        await flushPromises();
        expect(wrapper.get("[data-usage-disk]").text()).toBe(`${usage.formatBytes(70 * MB, "en")} on disk`);
        expect(wrapper.get("[data-usage-sum]").text()).toBe(`${usage.formatBytes(100 * MB, "en")} summed over projects`);
        wrapper.unmount();
    });

    it("formats tokens as k and M, build time in s, min and h, and quota shares in percent", () => {
        expect(formatCount(950, "en")).toBe("950");
        expect(formatCount(12_345, "en")).toBe("12.3k");
        expect(formatCount(4_100_000, "de")).toBe("4,1M");
        expect(formatDuration(45_000, "en")).toBe("45 s");
        expect(formatDuration(720_000, "en")).toBe("12 min");
        expect(formatDuration(3 * 3_600_000, "en")).toBe("3 h");
        expect(quotaPercent(1024 * 1024, 2048)).toBe(1);
        expect(quotaPercent(1024 * 1024 * 1024, 2048)).toBe(50);
        expect(quotaPercent(0, 2048)).toBe(0);
    });

    it("shows a project only by the prefix and owner the server sends, never asking for more", () => {
        expect(view).toContain("row.title_prefix");
        expect(view).not.toMatch(/row\.(title|id|slug|members|files)\b/);
    });

    it("has every label in German and English", () => {
        for (const messages of [de, en]) {
            const i18n = createI18n({ legacy: false, locale: "x", messages: { x: { settings: messages } } });
            for (const key of ["note", "storage", "git", "tokens30d", "tokens", "builds", "agents", "totals", "onDisk", "storedFiles", "database", "summed"]) {
                expect(i18n.global.te(`settings.admin.usage.${key}`)).toBe(true);
            }
            expect(i18n.global.t("settings.admin.usage.inOut", { in: "1k", out: "2" })).toMatch(/^1k \S+ · 2 \S+$/);
        }
    });
});
