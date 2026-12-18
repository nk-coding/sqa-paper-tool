import { describe, expect, it } from "vitest";
import {
    groupByTag, loadTagView, nextColour, pruneTagView, saveTagView, UNTAGGED, withEveryTag, type ProjectTag,
} from "./projectTags";

/**
 * Personal project tags on the list (docs/develop/data-model.md, "Personal project tags"): selecting
 * tags shows the projects carrying every selected one; grouping puts a project under each of its
 * tags and the untagged ones last; the view is remembered per user, never shared between users.
 */
const thesis: ProjectTag = { id: "t1", name: "Thesis", colour: "blue" };
const review: ProjectTag = { id: "t2", name: "Review", colour: "green" };
const a = { id: "a", tags: [thesis, review] };
const b = { id: "b", tags: [thesis] };
const c = { id: "c", tags: [] };

class MemoryStorage {
    data = new Map<string, string>();
    getItem = (k: string) => this.data.get(k) ?? null;
    setItem = (k: string, v: string) => void this.data.set(k, v);
}

describe("personal project tags on the project list", () => {
    it("shows the projects that carry every selected tag", () => {
        expect(withEveryTag([a, b, c], [])).toEqual([a, b, c]);
        expect(withEveryTag([a, b, c], ["t1"]).map((p) => p.id)).toEqual(["a", "b"]);
        expect(withEveryTag([a, b, c], ["t1", "t2"]).map((p) => p.id)).toEqual(["a"]);
    });

    it("groups a project under each of its tags and the untagged ones last", () => {
        const groups = groupByTag([a, b, c], [review, thesis, { id: "t3", name: "Empty", colour: "red" }]);
        expect(groups.map((g) => [g.key, g.projects.map((p) => p.id)])).toEqual([
            ["t2", ["a"]], ["t1", ["a", "b"]], [UNTAGGED, ["c"]],
        ]);
    });

    it("remembers the view per user and forgets tags that are gone", () => {
        const storage = new MemoryStorage() as unknown as Storage;
        saveTagView("ada", { selected: ["t1", "gone"], grouped: true, collapsed: [UNTAGGED] }, storage);
        expect(loadTagView("bob", storage)).toEqual({ selected: [], grouped: false, collapsed: [] });
        const ada = loadTagView("ada", storage);
        expect(ada.grouped).toBe(true);
        expect(pruneTagView(ada, [thesis]).selected).toEqual(["t1"]);
        expect(pruneTagView(ada, [thesis]).collapsed).toEqual([UNTAGGED]);
    });

    it("offers the least used colour for a new tag", () => {
        expect(nextColour([])).toBe("grey");
        expect(nextColour([{ ...thesis, colour: "grey" }])).toBe("blue");
    });
});
