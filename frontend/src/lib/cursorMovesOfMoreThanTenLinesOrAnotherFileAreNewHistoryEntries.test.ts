import { describe, expect, it } from "vitest";
import { navKeyDirection, navMouseDirection } from "@/components/layout/navShortcuts";
import { emptyNav, NAV_LINES, recordAt, type NavLocation } from "./navHistory";

const at = (fileId: string, line: number): NavLocation => ({
    key: "editor", path: "/p/x/files", query: {}, file: { id: fileId, path: `${fileId}.tex`, line, column: 1 },
});
const lines = (entries: NavLocation[]) => entries.map((e) => `${e.file?.id}:${e.file?.line}`);

describe("cursor moves in the navigation history", () => {
    it("updates the current entry for moves of up to ten lines", () => {
        const s = emptyNav();
        recordAt(s, at("main", 100), "auto", 0);
        recordAt(s, at("main", 100 + NAV_LINES), "auto", 0);
        recordAt(s, at("main", 100 + 2 * NAV_LINES), "auto", 0); // step by step: still one entry
        expect(lines(s.entries)).toEqual(["main:120"]);
    });

    it("records a move of more than ten lines as a new entry", () => {
        const s = emptyNav();
        recordAt(s, at("main", 100), "auto", 0);
        recordAt(s, at("main", 100 + NAV_LINES + 1), "auto", 0);
        expect(lines(s.entries)).toEqual(["main:100", "main:111"]);
    });

    it("records a switch to another file as a new entry", () => {
        const s = emptyNav();
        recordAt(s, at("main", 100), "auto", 0);
        recordAt(s, at("intro", 100), "auto", 0);
        expect(lines(s.entries)).toEqual(["main:100", "intro:100"]);
    });

    it("never adds an entry while typing, however far the cursor goes", () => {
        const s = emptyNav();
        recordAt(s, at("main", 1), "auto", 0);
        recordAt(s, at("main", 400), "track", 0); // a long paste
        recordAt(s, at("other", 3), "track", 0); // a hidden editor: not the current place
        expect(lines(s.entries)).toEqual(["main:400"]);
    });

    it("gives the first file to an entry of the editor recorded before the files had loaded", () => {
        const s = emptyNav();
        recordAt(s, { key: "editor", path: "/p/x/files", query: {} }, "auto", 0);
        recordAt(s, at("main", 300), "auto", 0);
        expect(lines(s.entries)).toEqual(["main:300"]);
    });
});

describe("navigation shortcuts", () => {
    const key = (k: Partial<KeyboardEvent>) => ({ key: "", code: "", altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, ...k });

    it("take Alt+arrows on Windows and Linux and Ctrl+minus on macOS", () => {
        expect(navKeyDirection(key({ key: "ArrowLeft", altKey: true }), false)).toBe(-1);
        expect(navKeyDirection(key({ key: "ArrowRight", altKey: true }), false)).toBe(1);
        expect(navKeyDirection(key({ key: "ArrowLeft", altKey: true, shiftKey: true }), false)).toBeNull();
        expect(navKeyDirection(key({ key: "ArrowLeft", altKey: true }), true)).toBeNull(); // word move on macOS
        expect(navKeyDirection(key({ code: "Minus", ctrlKey: true }), true)).toBe(-1);
        expect(navKeyDirection(key({ code: "Minus", ctrlKey: true, shiftKey: true }), true)).toBe(1);
    });

    it("take the mouse's back and forward buttons", () => {
        expect(navMouseDirection({ button: 3 })).toBe(-1);
        expect(navMouseDirection({ button: 4 })).toBe(1);
        expect(navMouseDirection({ button: 0 })).toBeNull();
    });
});
