// Guard (ADR 6 §2): after `@` the comment box offers members by username or a word of their name, a
// choice puts `@username ` in its place, and a saved comment shows only the mentions the server
// resolved as pills (any other `@word` stays text, a sentence's full stop is not part of the name).
import { describe, expect, it } from "vitest";
import { bodyParts, insertMention, matchingPeople, mentionAt } from "./mentions";

const ada = { id: "1", username: "ada", display_name: "Ada Lovelace" };
const ben = { id: "2", username: "ben.k", display_name: "Ben Kurz" };

describe("mentions in comment boxes", () => {
    it("finds the @query the caret is in, and not inside an e-mail address", () => {
        expect(mentionAt("Hi @ad", 6)).toEqual({ start: 3, query: "ad" });
        expect(mentionAt("@", 1)).toEqual({ start: 0, query: "" });
        expect(mentionAt("mail a@b.c", 10)).toBeNull();
        expect(mentionAt("Hi @ada there", 13)).toBeNull();
    });

    it("offers members by username or a word of their name", () => {
        expect(matchingPeople([ada, ben], "ku")).toEqual([ben]);
        expect(matchingPeople([ada, ben], "ad")).toEqual([ada]);
        expect(matchingPeople([ada, ben], "")).toEqual([ada, ben]);
    });

    it("puts the chosen username in with a space after it", () => {
        expect(insertMention("Hi @ad please", { start: 3, query: "ad" }, "ada")).toEqual({ text: "Hi @ada please", caret: 8 });
    });

    it("shows only resolved mentions as pills", () => {
        expect(bodyParts("@ada, ask @nobody and @ben.k.", [ada, ben])).toEqual([
            { person: ada }, { text: ", ask @nobody and " }, { person: ben }, { text: "." },
        ]);
        expect(bodyParts("plain @ada", [])).toEqual([{ text: "plain @ada" }]);
    });
});
