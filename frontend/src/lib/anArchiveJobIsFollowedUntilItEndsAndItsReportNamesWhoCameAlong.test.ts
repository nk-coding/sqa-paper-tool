import { describe, expect, it } from "vitest";
import { droppedCount, followJob, percent, unmatched, type ArchiveJob, type ImportReport } from "./projectArchive";

const job = (status: ArchiveJob["status"], progress?: ArchiveJob["progress"]): ArchiveJob => ({ id: 1, status, progress });

describe("project archive jobs (ADR 8)", () => {
    it("asks until the job is done or failed and stops when the dialog closes", async () => {
        const answers = [job("queued"), job("running", { stage: "tables", done: 3, total: 36 }), job("done")];
        const seen: string[] = [];
        const done = await followJob(async () => answers.shift()!, (j) => seen.push(j.status), { sleep: async () => {} });
        expect(done?.status).toBe("done");
        expect(seen).toEqual(["queued", "running", "done"]);

        const stop = new AbortController();
        stop.abort();
        expect(await followJob(async () => job("running"), () => {}, { signal: stop.signal })).toBeNull();
    });

    it("counts tables as the first half of the work and files as the second", () => {
        expect(percent(null)).toBe(0);
        expect(percent(job("queued"))).toBe(0);
        expect(percent(job("running", { stage: "tables", done: 18, total: 36 }))).toBe(25);
        expect(percent(job("running", { stage: "files", done: 1, total: 2 }))).toBe(75);
        expect(percent(job("failed"))).toBe(100);
    });

    it("names the authors nobody here matches and counts the rows left out", () => {
        const report = {
            invited: [{ username: "ada", display_name: "Ada" }],
            by_name: [{ username: "ada", display_name: "Ada", matched: true }, { username: "bob", display_name: "Bob", matched: false }],
            dropped: { claim_evidence: 2, chunks: 1 },
        } as unknown as ImportReport;
        expect(unmatched(report).map((p) => p.username)).toEqual(["bob"]);
        expect(droppedCount(report)).toBe(3);
    });
});
