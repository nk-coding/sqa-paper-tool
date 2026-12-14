import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createNoteSaver, NOTE_SAVE_DEBOUNCE_MS, type SaveState } from "./noteSaver";

describe("saving a note (every save is a version)", () => {
    let saves: string[];
    let states: SaveState[];
    const make = () => createNoteSaver(async (text) => void saves.push(text), (s) => states.push(s));

    beforeEach(() => {
        vi.useFakeTimers();
        saves = [];
        states = [];
    });
    afterEach(() => vi.useRealTimers());

    it("saves once after typing stops, not on every key", async () => {
        const saver = make();
        saver.reset("a");
        for (const text of ["ab", "abc", "abcd"]) {
            saver.change(text);
            await vi.advanceTimersByTimeAsync(NOTE_SAVE_DEBOUNCE_MS / 2);
        }
        expect(saves).toEqual([]);
        await vi.advanceTimersByTimeAsync(NOTE_SAVE_DEBOUNCE_MS);
        expect(saves).toEqual(["abcd"]);
        expect(saver.state()).toBe("saved");
    });

    it("saves pending text at once when a selection is about to be cited", async () => {
        const saver = make();
        saver.reset("");
        saver.change("decision");
        expect(saver.state()).toBe("dirty");
        await saver.flush();
        expect(saves).toEqual(["decision"]);
        await vi.advanceTimersByTimeAsync(NOTE_SAVE_DEBOUNCE_MS * 2);
        expect(saves).toEqual(["decision"]);
    });

    it("makes no version for text the server has already", async () => {
        const saver = make();
        saver.reset("same");
        saver.change("other");
        saver.change("same");
        await vi.advanceTimersByTimeAsync(NOTE_SAVE_DEBOUNCE_MS);
        await saver.flush();
        expect(saves).toEqual([]);
        expect(states.at(-1)).toBe("saved");
    });

    it("keeps the text after a failed save and saves it with the next try", async () => {
        let fail = true;
        const saver = createNoteSaver(async (text) => {
            if (fail) throw new Error("offline");
            saves.push(text);
        }, (s) => states.push(s));
        saver.reset("");
        saver.change("x");
        await saver.flush();
        expect(saver.state()).toBe("failed");
        fail = false;
        await saver.flush();
        expect(saves).toEqual(["x"]);
    });
});
