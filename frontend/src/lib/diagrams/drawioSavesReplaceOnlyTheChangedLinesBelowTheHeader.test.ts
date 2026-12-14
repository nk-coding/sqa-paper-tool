import { describe, expect, it } from "vitest";
import * as Y from "yjs";
import { diagramEdit, lineEdit, normalizeDrawioXml } from "./drawio";

function apply(source: string, edit: { from: number; to: number; text: string } | null): string {
    return edit ? source.slice(0, edit.from) + edit.text + source.slice(edit.to) : source;
}

/**
 * The draw.io editor saves its whole XML; the shared text takes it as one edit over the changed
 * lines only, so concurrent edits elsewhere in the file survive (docs/develop/drawio.md).
 */
describe("draw.io saves", () => {
    it("replace whole changed lines and nothing else", () => {
        const a = "one\ntwo\nthree\n";
        expect(lineEdit(a, a)).toBeNull();
        expect(lineEdit(a, "one\nTWO\nthree\n")).toEqual({ from: 4, to: 7, text: "TWO" });
        expect(lineEdit(a, "one\ntwo\nthree and more\n")).toEqual({ from: 8, to: 13, text: "three and more" });
        for (const next of ["", "\nx", "zero\none\ntwo\nthree\n", "one\nthree\n", "one\ntwo\n\nthree\n", "x"]) {
            expect(apply(a, lineEdit(a, next))).toBe(next);
            expect(apply(next, lineEdit(next, a))).toBe(a);
        }
    });

    it("drop what only describes the browser or the view", () => {
        const xml = '<mxfile host="127.0.0.1" agent="Mozilla" modified="2026" version="32.8.8" pages="2">\n  <diagram>\n    <mxGraphModel dx="694" dy="684" grid="0">\n</mxfile>';
        expect(normalizeDrawioXml(xml)).toBe('<mxfile pages="2">\n  <diagram>\n    <mxGraphModel grid="0">\n</mxfile>\n');
    });

    it("keep the header and merge with another person's edit to another shape", () => {
        const source = '<!-- export: a.pdf -->\n<mxfile>\n  <mxCell id="a" x="1"/>\n  <mxCell id="b" x="1"/>\n</mxfile>\n';
        const mine = new Y.Doc();
        const theirs = new Y.Doc();
        mine.getText().insert(0, source);
        Y.applyUpdate(theirs, Y.encodeStateAsUpdate(mine));
        const edit = (doc: Y.Doc, xml: string) => {
            const t = doc.getText();
            const e = diagramEdit(t.toString(), xml)!;
            doc.transact(() => {
                t.delete(e.from, e.to - e.from);
                t.insert(e.from, e.text);
            });
        };
        edit(mine, '<mxfile host="x">\n  <mxCell id="a" x="2"/>\n  <mxCell id="b" x="1"/>\n</mxfile>');
        edit(theirs, '<mxfile>\n  <mxCell id="a" x="1"/>\n  <mxCell id="b" x="3"/>\n</mxfile>');
        Y.applyUpdate(mine, Y.encodeStateAsUpdate(theirs));
        Y.applyUpdate(theirs, Y.encodeStateAsUpdate(mine));
        const merged = '<!-- export: a.pdf -->\n<mxfile>\n  <mxCell id="a" x="2"/>\n  <mxCell id="b" x="3"/>\n</mxfile>\n';
        expect(mine.getText().toString()).toBe(merged);
        expect(theirs.getText().toString()).toBe(merged);
    });
});
