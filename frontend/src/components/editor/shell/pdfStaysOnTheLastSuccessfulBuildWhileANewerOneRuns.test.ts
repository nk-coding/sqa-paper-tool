import { describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import type { ProjectApi } from "@/lib/writing/api";
import type { Build } from "@/lib/writing/types";
import { newerBuild, useBuilds } from "./builds";

const build = (number: number, status: Build["status"], pdf = status !== "running"): Build =>
    ({ number, status, pdf_url: pdf ? `/b/${number}/output.pdf` : null, diagnostics: [], counts: {} }) as unknown as Build;

function fakeApi(list: Build[]) {
    return {
        builds: vi.fn(async (limit: number) => list.slice(0, limit)),
        build: vi.fn(async (n: number) => list.find((b) => b.number === n)!),
        compile: vi.fn(),
    } as unknown as ProjectApi & { compile: ReturnType<typeof vi.fn> };
}

describe("the PDF stays on the last successful build while a newer one runs", () => {
    it("opening a project whose newest build runs shows the previous PDF and a running build", async () => {
        const builds = useBuilds(fakeApi([build(3, "running"), build(2, "failed", false), build(1, "success")]), ref(true), ref("main.tex"));
        await builds.loadLatest();
        expect(builds.lastBuild.value?.number).toBe(3);
        expect(builds.running.value).toBe(true);
        expect(builds.pdfBuild.value?.number).toBe(1);
    });

    it("a failed build without PDF keeps the PDF; a finished build with one replaces it", async () => {
        const list = [build(4, "failed", false), build(3, "success")];
        const builds = useBuilds(fakeApi(list), ref(true), ref("main.tex"));
        await builds.loadLatest();
        expect([builds.lastBuild.value?.number, builds.pdfBuild.value?.number]).toEqual([4, 3]);
        expect(builds.running.value).toBe(false);
        list.unshift(build(5, "success"));
        builds.onBuildEvent({ number: 5, status: "success" });
        await vi.waitFor(() => expect(builds.pdfBuild.value?.number).toBe(5));
        expect(builds.lastBuild.value).toBe(builds.pdfBuild.value);
    });

    it("a late answer never turns a finished or newer build back", () => {
        expect(newerBuild(build(5, "success"), build(5, "running"))).toBe(false);
        expect(newerBuild(build(5, "running"), build(5, "success"))).toBe(true);
        expect(newerBuild(build(5, "success"), build(4, "success"))).toBe(false);
        expect(newerBuild(null, build(1, "running"))).toBe(true);
    });

    it("edits do not compile in the browser (the server builds automatically)", () => {
        const api = fakeApi([]);
        const builds = useBuilds(api, ref(true), ref("main.tex"));
        expect("edited" in builds).toBe(false);
        expect(api.compile).not.toHaveBeenCalled();
    });
});

describe("the PDF shown after a switch of the document", () => {
    it("stays the old document's until the new one has a PDF, so the file tree's eye names the PDF on screen", async () => {
        const of = (main_path: string, b: Build): Build => ({ ...b, main_path });
        const lists: Record<string, Build[]> = { "main.tex": [of("main.tex", build(1, "success"))], "poster.tex": [of("poster.tex", build(2, "running"))] };
        const api = { ...fakeApi([]), builds: vi.fn(async (_limit: number, main: string) => lists[main]) } as unknown as ProjectApi;
        const target = ref("main.tex");
        const builds = useBuilds(api, ref(true), target);
        await builds.loadLatest();
        expect(builds.shown.value?.main_path).toBe("main.tex");
        target.value = "poster.tex";
        await vi.waitFor(() => expect(builds.lastBuild.value?.number).toBe(2));
        expect(builds.shown.value?.main_path).toBe("main.tex");
        lists["poster.tex"] = [of("poster.tex", build(2, "success"))];
        builds.onBuildEvent({ number: 2, main_path: "poster.tex" });
        await vi.waitFor(() => expect(builds.shown.value?.main_path).toBe("poster.tex"));
    });
});
