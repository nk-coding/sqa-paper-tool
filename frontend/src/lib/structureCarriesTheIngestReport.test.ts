import { describe, expect, it } from "vitest";
import { normaliseStructure } from "./api";

describe("normaliseStructure", () => {
    it("keeps the ingest report so the Processing tab can show n of N passages searchable", () => {
        const s = normaliseStructure({
            paper_id: "p",
            ref: "sqa:x",
            processing: {
                status: "ready",
                steps: [{ kind: "ingest_file", status: "done" }],
                ingest: { warnings: ["embeddings: 1 of 9 passages without vector"], embedding: { embedded: 8, total: 9, failed: [4] } },
            },
        } as Parameters<typeof normaliseStructure>[0]);
        expect(s.processing?.ingest?.embedding).toEqual({ embedded: 8, total: 9, failed: [4] });
        expect(s.processing?.steps).toEqual([{ name: "ingest_file", status: "done" }]);
    });
});
