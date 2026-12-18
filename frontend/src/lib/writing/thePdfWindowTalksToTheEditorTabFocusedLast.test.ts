// Guard (docs/develop/pdf-window.md): with several editor tabs of a project open, the PDF window
// sends double-clicks and drafts to one of them — the one focused last among those whose PDF pane
// is mounted — and shows that tab's mark, and only when it was found in the build the window shows.
import { describe, expect, it } from "vitest";
import type { PdfMark } from "@/components/pdf/mark";
import { ALIVE_MS, EditorsSeen, type EditorHello } from "./pdfWindow";

const editor = (id: string, focusedAt: number, serving = true): { type: "editor"; editor: EditorHello } => ({
    type: "editor", editor: { id, focusedAt, hidden: false, serving, target: "main.tex", kinds: ["comment"] },
});
const mark = (nonce: number): PdfMark => ({ pages: [{ page: 1, rects: [[0, 0, 10, 10]] }], segments: [], tone: "cursor", nonce });

describe("the PDF window's view of the editor tabs", () => {
    it("talks to the editor tab focused last", () => {
        const seen = new EditorsSeen();
        expect(seen.receive(editor("a", 100), 0)).toBe(true);
        seen.receive(editor("b", 200), 0);
        expect(seen.active(0)?.id).toBe("b");
        seen.receive(editor("a", 300), 10);
        expect(seen.active(10)?.id).toBe("a");
    });

    it("passes over a tab whose PDF pane is not mounted, and one that left or fell silent", () => {
        const seen = new EditorsSeen();
        seen.receive(editor("a", 100), 0);
        seen.receive(editor("b", 200, false), 0);
        expect(seen.active(0)?.id).toBe("a");
        seen.receive(editor("c", 300), 0);
        seen.receive({ type: "editor-gone", id: "c" }, 1);
        expect(seen.active(1)?.id).toBe("a");
        expect(seen.active(ALIVE_MS)).toBeNull();
    });

    it("shows the active tab's mark for the build it was found in", () => {
        const seen = new EditorsSeen();
        seen.receive(editor("a", 100), 0);
        seen.receive(editor("b", 200), 0);
        seen.receive({ type: "mark", from: "a", build: 4, mark: mark(1) }, 0);
        seen.receive({ type: "mark", from: "b", build: 4, mark: mark(2) }, 0);
        expect(seen.markFor(0, 4)?.nonce).toBe(2);
        expect(seen.markFor(0, 5)).toBeNull(); // another build: its boxes would be off
        seen.receive({ type: "editor-gone", id: "b" }, 1);
        expect(seen.markFor(1, 4)?.nonce).toBe(1);
    });
});
