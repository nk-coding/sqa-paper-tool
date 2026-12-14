import { describe, expect, it } from "vitest";
import { EVIDENCE_DRAG_MIME, evidenceAddress, isSourceDrag, readEvidenceDrag, setEvidenceDrag } from "./evidenceDrag";

function transfer(): DataTransfer {
    const data = new Map<string, string>();
    return {
        get types() { return [...data.keys()]; },
        setData: (k: string, v: string) => void data.set(k, v),
        getData: (k: string) => data.get(k) ?? "",
        effectAllowed: "none",
    } as unknown as DataTransfer;
}

describe("dragging a source span", () => {
    it("carries its address (as text too) and reads back as a source drag", () => {
        const dt = transfer();
        const address = "src:eval-py@3f2a9c1b04de#L10-L42";
        setEvidenceDrag({ dataTransfer: dt } as DragEvent, { projectId: "p1", paperId: "", paperRef: "", itemKey: "", text: "", kind: "code", address });
        expect(dt.getData("text/plain")).toBe(address);
        const back = readEvidenceDrag(dt)!;
        expect(isSourceDrag(back)).toBe(true);
        expect(evidenceAddress(back)).toBe(address);
    });

    it("refuses a payload without a paper or a source address", () => {
        const dt = transfer();
        dt.setData(EVIDENCE_DRAG_MIME, JSON.stringify({ projectId: "p1", address: "arxiv:1#s:2" }));
        expect(readEvidenceDrag(dt)).toBeNull();
    });

    it("leaves paper items as they were", () => {
        const dt = transfer();
        setEvidenceDrag({ dataTransfer: dt } as DragEvent, { projectId: "p1", paperId: "x", paperRef: "arxiv:1", itemKey: "s:2", text: "t", kind: "sentence" });
        const back = readEvidenceDrag(dt)!;
        expect(isSourceDrag(back)).toBe(false);
        expect(evidenceAddress(back)).toBe("arxiv:1#s:2");
    });
});
