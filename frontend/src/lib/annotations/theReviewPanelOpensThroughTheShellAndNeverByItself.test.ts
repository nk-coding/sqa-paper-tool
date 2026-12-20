import { beforeEach, describe, expect, it } from "vitest";
import { countsFor, DEFAULT_MARGIN_FILTER, reviewMargin } from "./margin";
import type { AnnotationData } from "./ranges";

const anchor = (file_id: string) => ({ file_id }) as AnnotationData["threads"][number]["anchor"];

/** ADR 11 §1: the Review panel is a side panel of the rail; the shell opens and closes it. */
describe("review panel state", () => {
    beforeEach(() => {
        reviewMargin.projectId = null;
        reviewMargin.open = false;
        reviewMargin.opener = null;
    });

    it("opens and closes through the shell's opener, which alone sets what is on screen", () => {
        const asked: boolean[] = [];
        const detach = reviewMargin.attach((open) => asked.push(open));
        reviewMargin.setOpen(true);
        reviewMargin.toggle();
        expect(asked).toEqual([true, true]);
        expect(reviewMargin.open).toBe(false);
        reviewMargin.open = true; // the shell: the Review panel is on screen now
        reviewMargin.toggle();
        expect(asked).toEqual([true, true, false]);
        detach();
        expect(reviewMargin.opener).toBeNull();
    });

    it("only sets the flag without a shell (the phone, tests)", () => {
        reviewMargin.setOpen(true);
        expect(reviewMargin.open).toBe(true);
    });

    it("has nothing that opens it by itself", () => {
        reviewMargin.bind("p1");
        expect(reviewMargin.open).toBe(false);
        expect("autoOpen" in reviewMargin).toBe(false);
    });

    it("resets the filter chips when the project changes", () => {
        reviewMargin.bind("p1");
        reviewMargin.filter = ["claim"];
        reviewMargin.showResolved = true;
        reviewMargin.bind("p1");
        expect(reviewMargin.filter).toEqual(["claim"]);
        reviewMargin.bind("p2");
        expect([reviewMargin.filter, reviewMargin.showResolved]).toEqual([DEFAULT_MARGIN_FILTER, false]);
    });

    it("counts open comments, claims and pending suggestions of one file", () => {
        const data = {
            threads: [
                { anchor: anchor("f"), resolved_at: null },
                { anchor: anchor("f"), resolved_at: "2026-12-01" },
                { anchor: anchor("g"), resolved_at: null },
            ],
            claims: [{ anchor: anchor("f") }, { anchor: anchor("f") }],
            suggestions: [{ anchor: anchor("f"), status: "pending" }, { anchor: anchor("f"), status: "accepted" }],
        } as unknown as AnnotationData;
        expect(countsFor(data, "f")).toEqual({ comments: 1, claims: 2, suggestions: 1, pending: 2, total: 4 });
        expect(countsFor(data, null).pending).toBe(0);
    });
});
