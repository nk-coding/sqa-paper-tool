// @vitest-environment node
// Guard (ADR 5 §6.1): while the rail is open beside the PDF, every card it lists is marked faintly over
// its passage: exact from the build's positions, else by its words in the SyncTeX boxes. Items whose
// file's text is not known yet get their mark once it arrives; nothing is marked while the rail is off.
import { describe, expect, it } from "vitest";
import { ref, shallowRef } from "vue";
import type { BuildPositions } from "@/lib/positions/load";
import { parseSyncTex } from "@/lib/synctex";
import type { Anchor } from "@/lib/annotations/types";
import type { AnnotKind } from "@/lib/annotations/ranges";
import { useItemMarks } from "./usePdfPlaces";

const PT = 65781.76;
const sp = (pt: number) => Math.round(pt * PT);
/** Page 1 of main.tex: source line 2 typeset at baseline 100, line 3 at 112. */
const SYNC = parseSyncTex([
    "SyncTeX Version:1", "Input:1:./main.tex", "Output:pdf", "Magnification:1000", "Unit:1", "X Offset:0", "Y Offset:0", "Content:",
    "{1", `[1,1:${sp(72)},${sp(700)}:${sp(400)},${sp(600)},0`,
    `(1,2:${sp(72)},${sp(100)}:${sp(400)},${sp(8)},${sp(2)}`, `x1,2:${sp(72)},${sp(100)}`, `x1,2:${sp(300)},${sp(100)}`, ")",
    `(1,3:${sp(72)},${sp(112)}:${sp(400)},${sp(8)},${sp(2)}`, `x1,3:${sp(72)},${sp(112)}`, `x1,3:${sp(300)},${sp(112)}`, ")",
    "]", "}1", "Postamble:",
].join("\n"));
const TEXT = "\\section{A}\nfirst line of text\nsecond line of text\n";

const anchor = (id: string, word: string, over: Partial<Anchor> = {}): Anchor => ({
    id, file_id: "f1", path: "main.tex", start: TEXT.indexOf(word), end: TEXT.indexOf(word) + word.length,
    quote: word, state: "ok", confidence: 1, rel_start: null, rel_end: null, ...over,
});
const entry = (key: string, kind: AnnotKind, a: Anchor) => ({ key, kind, item: { anchor: a } });

function setup(listed: ReturnType<typeof entry>[], positions: BuildPositions | null = null) {
    const known = new Set(["f1"]);
    const arrived = ref(0);
    const on = ref(true);
    const marks = useItemMarks({
        sources: { positions: shallowRef(positions), sync: shallowRef(SYNC) },
        textOf: (id) => (known.has(id) ? TEXT : null),
        textsArrived: arrived,
        enabled: () => on.value,
        listed: () => listed,
        liveRange: () => null,
    });
    return { marks, on, arrive: (id: string) => (known.add(id), arrived.value++) };
}

describe("the PDF rail's faint item marks", () => {
    it("mark every listed item by its words in the SyncTeX boxes, toned by its kind", () => {
        const { marks } = setup([entry("t1", "thread", anchor("a1", "second")), entry("c1", "claim", anchor("a2", "first"))]);
        expect(marks.value.map((m) => [m.key, m.tone, m.pages[0].page, m.exact ?? false])).toEqual([["t1", "thread", 1, false], ["c1", "claim", 1, false]]);
        expect(marks.value[0].segments.join(" ")).toContain("second");
    });

    it("are exact where the build's positions record the item", () => {
        const pos: BuildPositions = { status: "ready", sentences: [], items: { a1: { start: { page: 1, x: 72, y: 112, h: 8 }, end: { page: 1, x: 140, y: 112, h: 8 } } } };
        const { marks } = setup([entry("t1", "thread", anchor("a1", "second"))], pos);
        expect(marks.value[0]).toMatchObject({ key: "t1", exact: true });
    });

    it("leave out orphans, and wait for a file's text before marking its items", () => {
        const other = entry("s1", "suggestion", anchor("a3", "second", { file_id: "f2" }));
        const { marks, arrive } = setup([entry("t1", "thread", anchor("a1", "second", { state: "orphaned" })), other]);
        expect(marks.value).toEqual([]);
        arrive("f2");
        expect(marks.value.map((m) => m.key)).toEqual(["s1"]);
    });

    it("mark nothing while the rail is off", () => {
        const { marks, on } = setup([entry("t1", "thread", anchor("a1", "second"))]);
        expect(marks.value).toHaveLength(1);
        on.value = false;
        expect(marks.value).toEqual([]);
    });
});
