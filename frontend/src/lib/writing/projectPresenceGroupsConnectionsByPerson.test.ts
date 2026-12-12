import { describe, expect, it } from "vitest";
import { groupPresence, presenceEntries } from "./presence";

const e = (name: string, file_id: string | null, key = `${name}-${file_id}`) => ({ key, name, color: "#2563eb", file_id });

describe("project presence groups connections by person", () => {
    it("merges the files of one person and sorts people by name", () => {
        const users = groupPresence([e("Zoe", "a"), e("Ada", "b"), e("Zoe", "c"), e("Zoe", "a", "z2")], "Me", []);
        expect(users).toEqual([
            { name: "Ada", color: "#2563eb", files: ["b"] },
            { name: "Zoe", color: "#2563eb", files: ["a", "c"] },
        ]);
    });

    it("takes out one own connection per own open file, but keeps a second tab of the same person", () => {
        const entries = [e("Me", "a"), e("Me", "a", "tab2"), e("Me", "b"), e("Ada", "a")];
        const users = groupPresence(entries, "Me", ["a", "b"]);
        expect(users.map((u) => [u.name, u.files])).toEqual([["Ada", ["a"]], ["Me", ["a"]]]);
    });

    it("keeps people whose file was deleted (file_id null) without files", () => {
        expect(groupPresence([e("Ada", null)], "Me", [])).toEqual([{ name: "Ada", color: "#2563eb", files: [] }]);
    });

    it("reads the event data defensively", () => {
        expect(presenceEntries({})).toBeNull();
        expect(presenceEntries({ users: [{ key: 1, name: "Ada", file_id: 3 }, null] })).toEqual([
            { key: "1", name: "Ada", color: "", file_id: null },
        ]);
    });
});
