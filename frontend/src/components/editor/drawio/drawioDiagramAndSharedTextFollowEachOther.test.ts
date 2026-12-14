import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as Y from "yjs";
import { DRAWIO_ORIGIN, DrawioSync, parsesAsDiagram } from "./sync";

const SOURCE = '<!-- export: a.pdf -->\n<mxfile>\n  <mxCell id="a" />\n</mxfile>\n';

function setup(readOnly = false) {
    const doc = new Y.Doc();
    const ytext = doc.getText();
    ytext.insert(0, SOURCE);
    const frame = { load: vi.fn(), merge: vi.fn() };
    const invalid = vi.fn();
    const sync = new DrawioSync(ytext, frame, { readOnly: () => readOnly, parses: parsesAsDiagram, invalid });
    return { doc, ytext, frame, invalid, sync };
}

/**
 * A draw.io frame and the file's live text (docs/develop/drawio.md, "Saving and collaboration"): the
 * diagram's saves go into the text below the header, other changes are merged into the diagram.
 */
describe("draw.io and the shared text", () => {
    beforeEach(() => vi.useFakeTimers());
    afterEach(() => vi.useRealTimers());

    it("loads the file and writes the diagram's saves below the header, as its own origin", () => {
        const { ytext, frame, sync, doc } = setup();
        sync.loadInto();
        expect(frame.load).toHaveBeenCalledWith(SOURCE);
        const origins: unknown[] = [];
        doc.on("afterTransaction", (tr: Y.Transaction) => origins.push(tr.origin));
        sync.saved('<mxfile host="x">\n  <mxCell id="a" />\n  <mxCell id="b" />\n</mxfile>');
        expect(ytext.toString()).toBe('<!-- export: a.pdf -->\n<mxfile>\n  <mxCell id="a" />\n  <mxCell id="b" />\n</mxfile>\n');
        expect(origins).toEqual([DRAWIO_ORIGIN]);
        vi.runAllTimers();
        expect(frame.merge).not.toHaveBeenCalled();
    });

    it("merges other changes into the diagram, once they parse and only if the diagram changed", () => {
        const { ytext, frame, sync, invalid } = setup();
        sync.loadInto();
        ytext.insert(0, "<!-- note -->\n");
        vi.runAllTimers();
        expect(frame.merge).not.toHaveBeenCalled();
        const at = ytext.toString().indexOf("</mxfile>");
        ytext.insert(at, "  <mxCell");
        vi.runAllTimers();
        expect(frame.merge).not.toHaveBeenCalled();
        expect(invalid).toHaveBeenLastCalledWith(true);
        ytext.insert(at + "  <mxCell".length, ' id="c" />\n');
        vi.runAllTimers();
        expect(frame.merge).toHaveBeenCalledWith(ytext.toString());
        expect(invalid).toHaveBeenLastCalledWith(false);
    });

    it("writes nothing for a reader, and nothing before the diagram was loaded", () => {
        const { ytext, sync } = setup(true);
        sync.saved("<mxfile/>");
        sync.loadInto();
        sync.saved("<mxfile/>");
        expect(ytext.toString()).toBe(SOURCE);
    });
});
