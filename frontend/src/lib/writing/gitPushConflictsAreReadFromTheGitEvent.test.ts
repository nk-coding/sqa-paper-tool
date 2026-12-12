import { describe, expect, it } from "vitest";
import { gitConflictOf } from "./events";

describe("git push conflicts are read from the git event", () => {
    it("reports the affected files of a conflicts warning", () => {
        expect(gitConflictOf({ warning: "conflicts", paths: ["main.tex", 3, "a/b.tex"], head: "abc" })).toEqual({
            paths: ["main.tex", "a/b.tex"],
            head: "abc",
        });
    });

    it("ignores every other git event", () => {
        expect(gitConflictOf({ head: "abc", version: 2 })).toBeNull();
        expect(gitConflictOf({ warning: "other" })).toBeNull();
    });
});
