import { describe, expect, it } from "vitest";
import { citeKeyOf, destPoint, linkTargetOf, pageLinks, resolveDest, type DestDocument } from "./pdfLinks";

// An A4 page at scale 1, unrotated: PDF user space has its origin bottom-left.
const H = 842;
const viewport = {
    width: 595,
    height: H,
    convertToViewportPoint: (x: number, y: number) => [x, H - y],
};

describe("a PDF link scrolls to its destination or opens its address", () => {
    it("reads web addresses and destinations from link annotations, nothing else", () => {
        expect(linkTargetOf({ subtype: "Link", url: "https://doi.org/10.1/x" })).toEqual({ kind: "url", url: "https://doi.org/10.1/x" });
        expect(linkTargetOf({ subtype: "Link", url: "mailto:a@b.c" })?.kind).toBe("url");
        expect(linkTargetOf({ subtype: "Link", dest: "cite.knuth84" })).toEqual({ kind: "dest", dest: "cite.knuth84" });
        expect(linkTargetOf({ subtype: "Link", dest: [{ num: 7, gen: 0 }, { name: "XYZ" }, 72, 700, null] })?.kind).toBe("dest");
        // Not a link, an unsafe scheme, a link that leads nowhere.
        expect(linkTargetOf({ subtype: "Widget", url: "https://x.org" })).toBeNull();
        expect(linkTargetOf({ subtype: "Link", url: "javascript:alert(1)" })).toBeNull();
        expect(linkTargetOf({ subtype: "Link", url: "file:///etc/passwd" })).toBeNull();
        expect(linkTargetOf({ subtype: "Link" })).toBeNull();
    });

    it("places each link as shares of its page, top-left origin, whatever order its corners come in", () => {
        const [link] = pageLinks([{ subtype: "Link", dest: "section.2", rect: [297.5, 421, 0, 842 - 84.2] }], viewport);
        expect(link.left).toBeCloseTo(0, 9);
        expect(link.top).toBeCloseTo(0.1, 9);
        expect(link.width).toBeCloseTo(0.5, 9);
        expect(link.height).toBeCloseTo(0.4, 9);
        expect(pageLinks([{ subtype: "Link", dest: "x" }, { subtype: "Text", rect: [0, 0, 1, 1] }], viewport)).toEqual([]);
    });

    it("finds the cited key behind hyperref's citation destinations (natbib and biblatex)", () => {
        expect(citeKeyOf({ kind: "dest", dest: "cite.knuth84" })).toBe("knuth84");
        expect(citeKeyOf({ kind: "dest", dest: "cite.0@lamport:latex" })).toBe("lamport:latex");
        expect(citeKeyOf({ kind: "dest", dest: "section.3" })).toBeNull();
        expect(citeKeyOf({ kind: "url", url: "https://x.org" })).toBeNull();
        expect(citeKeyOf({ kind: "dest", dest: [0, { name: "Fit" }] })).toBeNull();
    });

    it("reads the point of every kind of explicit destination; whole-page ones mean the page's top", () => {
        expect(destPoint([0, { name: "XYZ" }, 72, 700, null])).toEqual({ x: 72, y: 700 });
        expect(destPoint([0, { name: "XYZ" }, null, null, null])).toBeNull();
        expect(destPoint([0, { name: "FitH" }, 500])).toEqual({ x: 0, y: 500 });
        expect(destPoint([0, { name: "FitBH" }, 500])).toEqual({ x: 0, y: 500 });
        expect(destPoint([0, { name: "FitR" }, 10, 20, 300, 400])).toEqual({ x: 10, y: 400 });
        expect(destPoint([0, { name: "Fit" }])).toBeNull();
    });

    it("resolves named and explicit destinations to a page and a top in points from the page's top", async () => {
        const refs = new Map([[7, 11]]);
        const doc: DestDocument = {
            numPages: 20,
            getDestination: async (id) => (id === "cite.knuth84" ? [{ num: 7, gen: 0 }, { name: "XYZ" }, 72, 700, null] : null),
            getPageIndex: async (ref: never) => refs.get((ref as { num: number }).num) ?? Promise.reject(new Error("bad ref")),
            getPage: async () => ({ getViewport: () => viewport }),
        };
        expect(await resolveDest(doc, "cite.knuth84")).toEqual({ page: 12, top: 142 });
        expect(await resolveDest(doc, [3, { name: "Fit" }])).toEqual({ page: 4, top: null });
        // Unknown names, broken references and pages beyond the document lead nowhere.
        expect(await resolveDest(doc, "cite.missing")).toBeNull();
        expect(await resolveDest(doc, [{ num: 99, gen: 0 }, { name: "Fit" }])).toBeNull();
        expect(await resolveDest(doc, [40, { name: "Fit" }])).toBeNull();
    });
});
