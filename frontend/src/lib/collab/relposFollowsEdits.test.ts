import { describe, expect, it } from "vitest";
import * as Y from "yjs";
import { decodeRel, encodeRel } from "./relpos";

describe("relpos", () => {
    it("keeps a range on its text when text is inserted before it", () => {
        const doc = new Y.Doc();
        const t = doc.getText("content");
        t.insert(0, "Straße und Brücke");
        const start = encodeRel(t, 11, 0);
        const end = encodeRel(t, 17, -1);
        t.insert(0, "Über die ");
        const s = decodeRel(doc, start)!;
        const e = decodeRel(doc, end)!;
        expect(t.toString().slice(s, e)).toBe("Brücke");
    });

    it("decodes positions made in another replica of the document", () => {
        const a = new Y.Doc();
        a.getText("content").insert(0, "abc def");
        const b = new Y.Doc();
        Y.applyUpdate(b, Y.encodeStateAsUpdate(a));
        const rel = encodeRel(a.getText("content"), 4);
        b.getText("content").insert(0, "xx ");
        expect(decodeRel(b, rel)).toBe(7);
    });

    it("returns null for garbage or unknown positions", () => {
        const doc = new Y.Doc();
        expect(decodeRel(doc, "not base64!")).toBeNull();
        expect(decodeRel(doc, null)).toBeNull();
        const other = new Y.Doc();
        other.getText("content").insert(0, "x");
        expect(decodeRel(doc, encodeRel(other.getText("content"), 0))).toBeNull();
    });
});
