import { beforeEach, describe, expect, it } from "vitest";
import { countsFor, DEFAULT_MARGIN_FILTER, MARGIN_KEY_PREFIX, reviewMargin } from "./margin";
import type { AnnotationData } from "./ranges";

function memoryStorage(): Storage {
    const m = new Map<string, string>();
    return {
        get length() {
            return m.size;
        },
        clear: () => m.clear(),
        getItem: (k) => m.get(k) ?? null,
        key: (i) => [...m.keys()][i] ?? null,
        removeItem: (k) => void m.delete(k),
        setItem: (k, v) => void m.set(k, String(v)),
    };
}

const anchor = (file_id: string) => ({ file_id }) as AnnotationData["threads"][number]["anchor"];

describe("review margin state", () => {
    beforeEach(() => {
        Object.defineProperty(globalThis, "localStorage", { value: memoryStorage(), configurable: true });
        reviewMargin.projectId = null;
    });

    it("is closed by default and remembers a toggle per project", () => {
        reviewMargin.bind("p1");
        expect(reviewMargin.open).toBe(false);
        reviewMargin.toggle();
        expect(localStorage.getItem(`${MARGIN_KEY_PREFIX}p1`)).toBe("1");
        reviewMargin.bind("p2");
        expect(reviewMargin.open).toBe(false);
        reviewMargin.bind("p1");
        expect(reviewMargin.open).toBe(true);
    });

    it("opens by itself only for the first file with items, once per project", () => {
        reviewMargin.bind("p1");
        reviewMargin.autoOpen(0);
        expect(reviewMargin.open).toBe(false);
        reviewMargin.autoOpen(2);
        expect(reviewMargin.open).toBe(true);
        reviewMargin.setOpen(false);
        reviewMargin.autoOpen(3);
        expect(reviewMargin.open).toBe(false);
        reviewMargin.bind("p2");
        reviewMargin.toggle();
        reviewMargin.toggle();
        reviewMargin.bind("p1");
        reviewMargin.autoOpen(1);
        expect(reviewMargin.open).toBe(false);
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
