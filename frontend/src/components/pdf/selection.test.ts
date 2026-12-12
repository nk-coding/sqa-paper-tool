import { describe, expect, it } from "vitest";
import { cleanPdfSelection, MAX_QUOTE_CHARS, pageOfNode, pagesOfRange } from "./selection";
import { isPdfFile, validPageSpan, versionedUrl } from "./upload";

describe("cleanPdfSelection", () => {
    it("joins lines and repairs line-break hyphenation", () => {
        expect(cleanPdfSelection("Die Lauf-\nzeit sinkt\num 35 %.­")).toBe("Die Laufzeit sinkt um 35 %.");
    });

    it("keeps a real hyphen before a capital", () => {
        expect(cleanPdfSelection("Java-\nKlassen")).toBe("Java- Klassen");
    });

    it("caps very long selections at a word boundary", () => {
        const long = "wort ".repeat(1000);
        const out = cleanPdfSelection(long);
        expect(out.length).toBeLessThanOrEqual(MAX_QUOTE_CHARS + 4);
        expect(out.endsWith("[…]")).toBe(true);
    });
});

describe("pages of a selection", () => {
    function page(n: number, text: string) {
        const el = document.createElement("div");
        el.dataset.page = String(n);
        const span = document.createElement("span");
        span.textContent = text;
        el.appendChild(span);
        document.body.appendChild(el);
        return span.firstChild as Text;
    }

    it("reads data-page from the nearest page ancestor", () => {
        const a = page(3, "drei");
        expect(pageOfNode(a)).toBe(3);
        expect(pageOfNode(document.body)).toBeNull();
        expect(pageOfNode(null)).toBeNull();
    });

    it("spans start and end page, in order, with a fallback outside pages", () => {
        const a = page(4, "vier");
        const b = page(6, "sechs");
        expect(pagesOfRange({ startContainer: a, endContainer: b }, 1)).toEqual({ from: 4, to: 6 });
        expect(pagesOfRange({ startContainer: b, endContainer: a }, 1)).toEqual({ from: 4, to: 6 });
        expect(pagesOfRange({ startContainer: document.body, endContainer: document.body }, 9)).toEqual({
            from: 9,
            to: 9,
        });
    });
});

describe("upload helpers", () => {
    it("accepts PDFs by type, or by extension without a type", () => {
        expect(isPdfFile({ name: "a.pdf", type: "application/pdf" })).toBe(true);
        expect(isPdfFile({ name: "A.PDF", type: "" })).toBe(true);
        expect(isPdfFile({ name: "a.docx", type: "application/msword" })).toBe(false);
        expect(isPdfFile({ name: "a.pdf", type: "text/plain" })).toBe(false);
    });

    it("versions the file URL so a replaced document reloads", () => {
        expect(versionedUrl("/api/x/file", "2026-10-20T10:00:00")).toBe("/api/x/file?v=2026-10-20T10%3A00%3A00");
        expect(versionedUrl("/api/x/file?a=1", "v2")).toBe("/api/x/file?a=1&v=v2");
        expect(versionedUrl("/api/x/file", null)).toBe("/api/x/file");
    });

    it("validates page spans", () => {
        expect(validPageSpan(1, 1, 10)).toBe(true);
        expect(validPageSpan(3, 7, 10)).toBe(true);
        expect(validPageSpan(7, 3, 10)).toBe(false);
        expect(validPageSpan(0, 3, 10)).toBe(false);
        expect(validPageSpan(3, 11, 10)).toBe(false);
        expect(validPageSpan(1.5, 2, 10)).toBe(false);
    });
});
