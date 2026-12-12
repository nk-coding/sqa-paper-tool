import { beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick, ref } from "vue";
import type { ProjectApi } from "@/lib/writing/api";
import { compileTarget, loadPrefs, savePrefs } from "@/lib/writing/prefs";
import type { Build } from "@/lib/writing/types";
import { useBuilds } from "./builds";

const build = (number: number, main_path: string): Build =>
    ({ number, main_path, status: "success", pdf_url: `/b/${number}`, diagnostics: [], counts: {} }) as unknown as Build;

describe("the compile target falls back to the main file", () => {
    beforeEach(() => localStorage.clear());

    it("defaults to the project's main file and remembers a choice per project", () => {
        expect(loadPrefs("p1").target).toBeNull();
        expect(compileTarget(null, "main.tex", ["main.tex", "v2.tex"])).toBe("main.tex");
        savePrefs("p1", { target: "v2.tex" });
        expect(loadPrefs("p1").target).toBe("v2.tex");
        expect(loadPrefs("p2").target).toBeNull();
        expect(compileTarget("v2.tex", "main.tex", ["main.tex", "v2.tex"])).toBe("v2.tex");
    });

    it("falls back to the main file when the chosen document is deleted, trusts it before the files load", () => {
        expect(compileTarget("v2.tex", "main.tex", ["main.tex"])).toBe("main.tex");
        expect(compileTarget("v2.tex", "main.tex", null)).toBe("v2.tex");
    });

    it("lists, compiles and follows events for the selected target only", async () => {
        const api = {
            builds: vi.fn(async (_limit: number, main?: string) => [build(main === "v2.tex" ? 7 : 6, main ?? "main.tex")]),
            build: vi.fn(),
            compile: vi.fn(async (main?: string) => build(8, main ?? "main.tex")),
        } as unknown as ProjectApi;
        const target = ref("main.tex");
        const builds = useBuilds(api, ref(true), target);
        await builds.loadLatest();
        expect(builds.lastBuild.value?.number).toBe(6);
        target.value = "v2.tex";
        await nextTick();
        await vi.waitFor(() => expect(builds.lastBuild.value?.number).toBe(7));
        expect(api.builds).toHaveBeenLastCalledWith(20, "v2.tex");
        builds.onBuildEvent({ number: 9, status: "running", main_path: "main.tex" });
        expect(api.builds).toHaveBeenCalledTimes(2);
        await builds.compile();
        expect(api.compile).toHaveBeenCalledWith("v2.tex");
        expect(builds.lastBuild.value?.main_path).toBe("v2.tex");
    });
});
