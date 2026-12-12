import { beforeEach, describe, expect, it } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import { emptyNav, followBrowser, NAV_CAP, recordAt, type NavLocation } from "@/lib/navHistory";
import { useNavHistory } from "./navHistory";

const page = (path: string): NavLocation => ({ key: path, path, query: {} });
const at = (fileId: string, line: number, extra: Partial<NavLocation> = {}): NavLocation => ({
    key: "editor", path: "/p/x/files", query: {}, file: { id: fileId, path: `${fileId}.tex`, line, column: 1 }, ...extra,
});
const keys = (entries: NavLocation[]) => entries.map((e) => e.file ? `${e.file.id}:${e.file.line}` : e.key);

describe("the navigation history", () => {
    it("pushes a new entry for every new place and coalesces equal ones", () => {
        const s = emptyNav();
        recordAt(s, page("/paper"), "auto", 0);
        recordAt(s, page("/verify"), "auto", 0);
        recordAt(s, page("/verify"), "auto", 0);
        recordAt(s, page("/verify"), "jump", 0);
        expect(keys(s.entries)).toEqual(["/paper", "/verify"]);
        expect(s.index).toBe(1);
    });

    it("drops the forward tail when a new place follows going back", () => {
        const s = emptyNav();
        for (const p of ["/a", "/b", "/c"]) recordAt(s, page(p), "auto", 0);
        s.index = 0; // went back twice
        recordAt(s, page("/d"), "auto", 0);
        expect(keys(s.entries)).toEqual(["/a", "/d"]);
        expect(s.index).toBe(1);
    });

    it("keeps only the last entries up to the cap", () => {
        const s = emptyNav();
        for (let i = 0; i < NAV_CAP + 7; i++) recordAt(s, page(`/p${i}`), "auto", 0);
        expect(s.entries).toHaveLength(NAV_CAP);
        expect(s.entries[0].key).toBe("/p7");
        expect(s.index).toBe(NAV_CAP - 1);
    });

    it("lets a router replace overwrite the current entry", () => {
        const s = emptyNav();
        recordAt(s, page("/chat"), "auto", 0);
        recordAt(s, page("/chat/1"), "replace", 0);
        expect(keys(s.entries)).toEqual(["/chat/1"]);
    });

    it("makes a jump a new entry even a few lines away, unless it lands on the same line and page", () => {
        const s = emptyNav();
        recordAt(s, at("main", 10), "auto", 0);
        recordAt(s, at("main", 13), "jump", 0);
        recordAt(s, at("main", 13), "jump", 0);
        recordAt(s, at("main", 13, { page: 4 }), "jump", 0);
        expect(keys(s.entries)).toEqual(["main:10", "main:13", "main:13"]);
        expect(s.entries[2].page).toBe(4);
    });

    it("counts the next change after recordJump as a jump until the window closes", () => {
        const s = emptyNav();
        recordAt(s, at("main", 10, { page: 1 }), "auto", 0);
        s.jumpUntil = 1000;
        recordAt(s, at("main", 10, { page: 6 }), "auto", 500); // forward search landed on page 6
        recordAt(s, at("main", 10, { page: 7 }), "auto", 600); // scrolling afterwards
        expect(s.entries.map((e) => e.page)).toEqual([1, 7]);
    });

    it("follows the browser's back button to the nearest entry of the page it lands on", () => {
        const s = emptyNav();
        for (const loc of [page("/verify"), at("main", 10), at("intro", 50)]) recordAt(s, loc, "auto", 0);
        followBrowser(s, page("/verify"), "back", 0);
        expect(s.index).toBe(0);
        followBrowser(s, at("intro", 50), "forward", 0);
        expect(s.index).toBe(1);
        followBrowser(s, page("/chat"), "back", 0);
        expect(keys(s.entries)).toEqual(["/verify", "intro:50", "/chat"]);
    });
});

describe("the navigation history store", () => {
    let here: NavLocation;
    const restored: NavLocation[] = [];

    beforeEach(() => {
        setActivePinia(createPinia());
        restored.length = 0;
        useNavHistory().attach("p1", {
            here: () => here,
            restore: async (loc) => void (restored.push(loc), (here = loc)),
        });
    });

    it("walks back and forward through the places without recording the restores", async () => {
        const nav = useNavHistory();
        for (const loc of [page("/paper"), page("/verify"), at("main", 40)]) (here = loc), nav.record();
        expect(nav.canBack).toBe(true);
        expect(nav.canForward).toBe(false);
        await nav.back();
        await nav.back();
        expect(restored.map((l) => l.key)).toEqual(["/verify", "/paper"]);
        expect(nav.canBack).toBe(false);
        await nav.forward();
        expect(nav.index).toBe(1);
        expect(keys(nav.entries)).toEqual(["/paper", "/verify", "main:40"]);
    });

    it("records a jump as the place left and the place reached, ignoring what happens in between", async () => {
        const nav = useNavHistory();
        here = at("main", 5);
        nav.record();
        await nav.jump(async () => {
            here = at("intro", 1); // the tab opens …
            nav.record();
            here = at("intro", 120); // … then the reveal moves the cursor
            nav.record();
        });
        expect(keys(nav.entries)).toEqual(["main:5", "intro:120"]);
    });

    it("keeps one history per project", () => {
        const nav = useNavHistory();
        here = page("/a");
        nav.record();
        nav.attach("p2", { here: () => page("/b"), restore: async () => undefined });
        expect(nav.entries).toHaveLength(0);
        nav.attach("p1", { here: () => here, restore: async () => undefined });
        expect(keys(nav.entries)).toEqual(["/a"]);
    });
});
