import { describe, expect, it } from "vitest";
import { entryKey, errorLine, renamesCitedKey } from "./bibtexEntry";

describe("paper BibTeX dialog helpers", () => {
    it("reads the key of the entry being edited", () => {
        expect(entryKey("% note\n@inproceedings{vaswani2017attention,\n  title = {A},\n}")).toBe("vaswani2017attention");
        expect(entryKey("@Article ( doe:2020/x ,title={A})")).toBe("doe:2020/x");
        expect(entryKey("@article{,\n title = {A}}")).toBeNull();
        expect(entryKey("title = {A}")).toBeNull();
    });

    it("finds the line of a server parse error", () => {
        expect(errorLine("Line 4: Expected comma after entry key, but found =")).toBe(4);
        expect(errorLine("expected exactly one entry, found 2")).toBeNull();
    });

    it("asks to rename citations only for a changed key that is cited", () => {
        const entry = { key: "old2020", cited: true };
        expect(renamesCitedKey(entry, "@misc{new2021, title={A}}")).toBe(true);
        expect(renamesCitedKey(entry, "@misc{old2020, title={B}}")).toBe(false);
        expect(renamesCitedKey({ ...entry, cited: false }, "@misc{new2021, title={A}}")).toBe(false);
        expect(renamesCitedKey(entry, "@misc{, title={A}}")).toBe(false);
    });
});
