import { describe, expect, it } from "vitest";
import { findPaper, identifierLike, normaliseProjectPaper, relatedState } from "./relatedApi";

describe("related work", () => {
    it("shows a paper without a PDF as missing and queued work as processing", () => {
        expect(relatedState("registered")).toBe("missing");
        expect(relatedState("pdf_uploaded")).toBe("processing");
        expect(relatedState("processing")).toBe("processing");
        expect(relatedState("ready")).toBe("ready");
        expect(relatedState("failed")).toBe("failed");
    });

    it("sends identifiers as identifiers and everything else as a title search", () => {
        for (const s of ["10.1145/3368089.3409741", "2401.01234", "arXiv:2401.01234v2", "https://doi.org/10.1/x", "cs/0112017", "sqa:ab12"]) {
            expect(identifierLike(s), s).toBe(true);
        }
        expect(identifierLike("Attention is all you need")).toBe(false);
    });

    it("flattens nested project-paper rows and finds them by ref, key, DOI or arXiv id", () => {
        const p = normaliseProjectPaper({
            paper_id: "p1", key: "vaswani2017", note: "core", confidential: true,
            paper: { id: "p1", ref: "arxiv:1706.03762", title: "Attention", authors: [], arxiv_id: "1706.03762", doi: null, state: "ready" },
        });
        expect(p).toMatchObject({ id: "p1", ref: "arxiv:1706.03762", key: "vaswani2017", confidential: true, claim_count: 0 });
        expect(findPaper([p], "arxiv:1706.03762")?.id).toBe("p1");
        expect(findPaper([p], "vaswani2017")?.id).toBe("p1");
        expect(findPaper([p], "1706.03762")?.id).toBe("p1");
        expect(findPaper([p], "nope")).toBeNull();
    });
});
