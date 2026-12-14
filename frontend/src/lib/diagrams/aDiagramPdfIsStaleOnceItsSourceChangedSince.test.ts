import { describe, expect, it } from "vitest";
import { isExportStale } from "./exportTarget";

/** Before a compile the browser renders the diagrams whose PDF is missing or older than the source. */
describe("stale diagram PDFs", () => {
    const source = { updated_at: "2026-12-14T10:00:00Z" };

    it("is stale when the PDF is missing or older than the source", () => {
        expect(isExportStale(source, undefined)).toBe(true);
        expect(isExportStale(source, { kind: "binary", updated_at: "2026-12-14T09:59:59Z" })).toBe(true);
    });

    it("is fresh when the PDF was written after the source", () => {
        expect(isExportStale(source, { kind: "binary", updated_at: "2026-12-14T10:00:01Z" })).toBe(false);
    });

    it("never overwrites a text file at the target", () => {
        expect(isExportStale(source, { kind: "text", updated_at: "2020-01-01T00:00:00Z" })).toBe(false);
    });
});
