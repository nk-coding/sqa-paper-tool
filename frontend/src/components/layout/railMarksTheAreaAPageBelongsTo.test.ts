import { describe, expect, it } from "vitest";
import { router } from "@/router";
import { areaOf, defaultSection, visibleSections } from "./nav";
import { shellRouteName } from "./projectShell";

describe("the side rail marks the area a page belongs to", () => {
    it.each([
        ["/", "projects"],
        ["/admin/users", "admin"],
    ])("%s → %s", (path, id) => {
        expect(areaOf(path)?.id).toBe(id);
    });

    it("leaves project pages to the project rail and matches whole path segments only", () => {
        expect(areaOf("/p/abc/files")).toBeNull();
        expect(areaOf("/s/token")).toBeNull();
        expect(areaOf("/admin-not")).toBeNull();
    });
});

describe("the project rail is the project's activity bar", () => {
    const ids = (guest: boolean, manuscript: boolean) => visibleSections({ guest, manuscript }).map((s) => s.id);

    it("lists every section for members of a project with a manuscript", () => {
        expect(ids(false, true)).toEqual(["files", "search", "review", "related", "sources", "verify", "chat", "history", "share"]);
    });

    it("drops files, search, review and history from a related-work-only project", () => {
        expect(ids(false, false)).toEqual(["related", "sources", "chat", "share"]);
        expect(defaultSection(false)).toBe("related");
        expect(defaultSection(true)).toBe("files");
    });

    it("gives share-link guests files, search, review, related work, sources and the claims (read-only)", () => {
        expect(ids(true, true)).toEqual(["files", "search", "review", "related", "sources", "verify"]);
    });
});

describe("links inside a project work for members and share-link guests", () => {
    it.each([
        ["files", false, { projectId: "p1" }, "/p/p1/files"],
        ["paper", false, { projectId: "p1", paperId: "x" }, "/p/p1/related/x"],
        ["chat", false, { projectId: "p1" }, "/p/p1/chat"],
        ["chat", false, { projectId: "p1", chatId: "c" }, "/p/p1/chat/c"],
        ["report", false, { projectId: "p1", reportId: "r" }, "/p/p1/reports/r"],
        ["related", true, { token: "t" }, "/s/t/related"],
        ["sources", false, { projectId: "p1" }, "/p/p1/sources"],
        ["source", false, { projectId: "p1", sourceKey: "eval-py" }, "/p/p1/sources/eval-py"],
        ["source", true, { token: "t", sourceKey: "notes" }, "/s/t/sources/notes"],
        ["paper", true, { token: "t", paperId: "x" }, "/s/t/related/x"],
        ["verify", false, { projectId: "p1" }, "/p/p1/claims"],
        ["verify", true, { token: "t" }, "/s/t/claims"],
    ] as const)("%s (guest: %s)", (target, guest, params, path) => {
        expect(router.resolve({ name: shellRouteName(target, guest), params }).path).toBe(path);
    });

    it("sends old Verify links, with their query, and the old Claims tab of Literature to the Claims area, its References tab to the editor", () => {
        type Hook = (to: ReturnType<typeof router.resolve>) => unknown;
        const redirect = (path: string) => { const r = router.resolve(path); return (r.matched.at(-1)?.redirect as unknown as Hook)(r); };
        const enter = (path: string) => { const r = router.resolve(path); return (r.matched.at(-1)?.beforeEnter as unknown as Hook)(r); };
        expect(redirect("/p/p1/verify?item=c1&filter=all")).toEqual({ name: "project-verify", params: { projectId: "p1" }, query: { item: "c1", filter: "all" } });
        expect(redirect("/s/t/verify")).toMatchObject({ name: "shared-verify", params: { token: "t" } });
        expect(enter("/p/p1/related?tab=claims")).toEqual({ name: "project-verify", params: { projectId: "p1" } });
        expect(enter("/p/p1/related?tab=references")).toEqual({ name: "project", params: { projectId: "p1" } });
        expect(enter("/p/p1/related")).toBe(true);
    });

    it("sends old areas to the project list and old editor links into the project", () => {
        for (const old of ["/collections", "/collections/7", "/wanted", "/chat/3", "/reports", "/w"]) {
            expect(router.resolve(old).matched[0]?.redirect).toBe("/");
        }
        expect(router.resolve("/w/abc").matched[0]?.path).toBe("/w/:projectId/:rest(.*)*");
    });
});
