import { describe, expect, it } from "vitest";
import selectionBar from "@/components/sources/SourceSelectionBar.vue?raw";
import { EVIDENCE_DRAG_MIME, readEvidenceDrag, setEvidenceDrag } from "./evidenceDrag";

function transfer(): DataTransfer {
    const data = new Map<string, string>();
    return {
        get types() { return [...data.keys()]; },
        setData: (k: string, v: string) => void data.set(k, v),
        getData: (k: string) => data.get(k) ?? "",
        effectAllowed: "none",
    } as unknown as DataTransfer;
}

describe("dragging evidence", () => {
    it("carries a paper item and its address as text", () => {
        const dt = transfer();
        const item = { projectId: "p1", paperId: "x", paperRef: "arxiv:1", itemKey: "s:2", text: "t", kind: "sentence" };
        setEvidenceDrag({ dataTransfer: dt } as DragEvent, item);
        expect(dt.getData("text/plain")).toBe("arxiv:1#s:2");
        expect(readEvidenceDrag(dt)).toEqual(item);
    });

    it("is not offered for a source's selection (it is linked in its own view), and a payload without a paper is refused", () => {
        expect(selectionBar).not.toMatch(/drag/i);
        expect(selectionBar).toContain("<LinkToClaimPopover");
        const dt = transfer();
        dt.setData(EVIDENCE_DRAG_MIME, JSON.stringify({ projectId: "p1", address: "src:eval-py@3f2a9c1b04de#L10-L42" }));
        expect(readEvidenceDrag(dt)).toBeNull();
    });
});
