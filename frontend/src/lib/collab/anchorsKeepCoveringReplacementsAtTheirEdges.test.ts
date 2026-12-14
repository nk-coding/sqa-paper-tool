import { describe, expect, it } from "vitest";
import * as Y from "yjs";
import { replaceInText } from "./replaceInText";
import { decodeRel, encodeRel } from "./relpos";

const TEXT = "Prior work. We reach 70.2 on X. Next sentence.";
const QUOTE = "We reach 70.2 on X";

/** The anchored text after replacing `find` (first occurrence) by `by` the way the editor does. */
function afterReplace(find: string, by: string, text = TEXT, quote = QUOTE): string {
    const doc = new Y.Doc();
    const t = doc.getText("content");
    t.insert(0, text);
    const a = text.indexOf(quote);
    const start = encodeRel(t, a, 0);
    const end = encodeRel(t, a + quote.length, -1);
    const at = text.indexOf(find);
    doc.transact(() => replaceInText(t, { start: at, end: at + find.length, text: by }));
    return t.toString().slice(decodeRel(doc, start)!, decodeRel(doc, end)!);
}

describe("replacements at an anchor's edge", () => {
    it("keep the end when the replaced text ends where the anchor ends", () => {
        expect(afterReplace("70.2", "70", TEXT, "We reach 70.2")).toBe("We reach 70");
        expect(afterReplace("70.2", "68.5", TEXT, "We reach 70.2")).toBe("We reach 68.5");
        expect(afterReplace("on X", "on Y", TEXT)).toBe("We reach 70.2 on Y");
        expect(afterReplace("X", "Z")).toBe("We reach 70.2 on Z");
    });

    it("keep the start when the first word is replaced or deleted and inserted again", () => {
        expect(afterReplace("We reach", "We get")).toBe("We get 70.2 on X");
        expect(afterReplace("We", "Our results")).toBe("Our results reach 70.2 on X");
        expect(afterReplace("We", "we")).toBe("we reach 70.2 on X");
        expect(afterReplace(". We", ". We")).toBe(QUOTE);
    });

    it("cover a replacement of the whole anchored text", () => {
        expect(afterReplace(QUOTE, "Totally new")).toBe("Totally new");
    });

    it("never split a surrogate pair", () => {
        const doc = new Y.Doc();
        const t = doc.getText("content");
        t.insert(0, "a 😀 b");
        replaceInText(t, { start: 2, end: 4, text: "😁" });
        expect(t.toString()).toBe("a 😁 b");
    });
});
