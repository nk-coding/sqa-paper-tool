import { describe, expect, it } from "vitest";
import { CARD_HIDE_MS, CARD_SHOW_MS, createHoverCard } from "@/components/pdf/hoverCard";
import { citeCardOf } from "../latex/citeCard";
import { citeMarkdown } from "../latex/hover";
import type { BibEntry, LatexProject } from "../latex/project";
import type { KeySite } from "../latex/structure";
import { citeKeysOnLine } from "./citeHover";
import { citeLabelIn } from "./textAtPoint";

const KNUTH: BibEntry = {
    key: "knuth84", paper_id: "p1", paper_ref: "doi:10.1/texbook", title: "The TeXbook",
    authors: ["Donald E. Knuth"], year: 1984, venue: "Addison-Wesley", source: "sqa",
};

/** Fake timers: `run(ms)` lets that much time pass. */
function clock() {
    let now = 0;
    const jobs: { at: number; fn: () => void; dead: boolean }[] = [];
    return {
        later(fn: () => void, ms: number) {
            const job = { at: now + ms, fn, dead: false };
            jobs.push(job);
            return () => void (job.dead = true);
        },
        run(ms: number) {
            now += ms;
            for (const j of jobs.filter((j) => !j.dead && j.at <= now)) (j.dead = true), j.fn();
        },
    };
}

describe("a citation in the PDF shows its paper like the editor's hover", () => {
    it("says what the editor's \\cite hover says about the entry", () => {
        const card = citeCardOf("knuth84", KNUTH);
        expect(card).toEqual({ key: "knuth84", known: true, title: "The TeXbook", meta: "Donald E. Knuth · 1984 · Addison-Wesley", paperRef: "doi:10.1/texbook" });
        const md = citeMarkdown({ ctx: { projectId: "p" } } as unknown as LatexProject, "knuth84", KNUTH);
        expect(md).toContain("The TeXbook");
        expect(md).toContain("1984");
        expect(citeCardOf("nobody", undefined)).toMatchObject({ key: "nobody", known: false });
    });

    it("shows once the pointer rests on a citation, moves on at once, and waits for the pointer to reach it", () => {
        const c = clock();
        const shown: (string | null)[] = [];
        const card = createHoverCard<{ id: string }>({ later: c.later, show: (t) => shown.push(t?.id ?? null) });
        card.enter({ id: "a" });
        c.run(CARD_SHOW_MS - 50);
        card.enter({ id: "a" }); // moving within the citation does not restart the wait
        c.run(60);
        expect(shown).toEqual(["a"]);
        card.enter({ id: "b" }); // along to the next citation: no second wait
        expect(shown).toEqual(["a", "b"]);
        card.leave();
        c.run(CARD_HIDE_MS / 2);
        card.cardEnter(); // reached the card in time: it stays
        c.run(CARD_HIDE_MS * 2);
        expect(shown).toEqual(["a", "b"]);
        card.cardLeave();
        c.run(CARD_HIDE_MS);
        expect(shown).toEqual(["a", "b", null]);
    });

    it("never shows for a pointer that only passed over a citation, and goes at once on scroll", () => {
        const c = clock();
        const shown: (string | null)[] = [];
        const card = createHoverCard<{ id: string }>({ later: c.later, show: (t) => shown.push(t?.id ?? null) });
        card.enter({ id: "a" });
        c.run(100);
        card.leave();
        c.run(CARD_SHOW_MS * 2);
        expect(shown).toEqual([]);
        card.enter({ id: "a" });
        c.run(CARD_SHOW_MS);
        card.dismiss();
        expect(shown).toEqual(["a", null]);
    });

    it("finds bracketed citation labels without hyperref links, and nothing else in brackets", () => {
        const text = "we apply chaos engineering [10]: it injects faults [3, 4] and [Knu84].";
        const at = (s: string) => text.indexOf(s) + 1;
        expect(text.slice(citeLabelIn(text, at("10]"))!.from, citeLabelIn(text, at("10]"))!.to)).toBe("[10]");
        expect(citeLabelIn(text, at("3, 4"))).toEqual({ from: text.indexOf("[3"), to: text.indexOf("4]") + 2 });
        expect(citeLabelIn(text, at("Knu84"))).not.toBeNull();
        expect(citeLabelIn(text, at("chaos"))).toBeNull();
        expect(citeLabelIn("a [very long phrase in brackets that is no label at all] b", 5)).toBeNull();
    });

    it("takes the one \\cite on the source line SyncTeX names, and no guess between several", () => {
        const site = (line: number, keys: string[]) => ({ cmd: "cite", keys, line, from: 0, to: 0, argFrom: 0, argTo: 0 }) as KeySite;
        const cites = [site(4, ["knuth84"]), site(7, ["a"]), site(7, ["b"]), site(9, ["c", "d"])];
        expect(citeKeysOnLine(cites, 4)).toEqual(["knuth84"]);
        expect(citeKeysOnLine(cites, 9)).toEqual(["c", "d"]);
        expect(citeKeysOnLine(cites, 7)).toBeNull();
        expect(citeKeysOnLine(cites, 5)).toBeNull();
    });
});
