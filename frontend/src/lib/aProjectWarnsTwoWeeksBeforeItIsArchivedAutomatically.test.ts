import { describe, expect, it } from "vitest";
import { archivesInDays } from "./autoArchive";

/** The project list warns ("archives in N days") once automatic archiving is two weeks away or less. */
const now = new Date("2026-12-18T12:00:00Z");
const inDays = (d: number) => new Date(now.getTime() + d * 86_400_000).toISOString();

describe("the automatic-archiving warning on the project list", () => {
    it("counts whole days from two weeks before", () => {
        expect(archivesInDays(inDays(20), now)).toBeNull();
        expect(archivesInDays(inDays(14), now)).toBe(14);
        expect(archivesInDays(inDays(3.2), now)).toBe(4);
        expect(archivesInDays(inDays(-1), now)).toBe(0); // due: the next hourly run
    });

    it("says nothing when automatic archiving is off or the project is archived", () => {
        expect(archivesInDays(null, now)).toBeNull();
        expect(archivesInDays(undefined, now)).toBeNull();
    });
});
