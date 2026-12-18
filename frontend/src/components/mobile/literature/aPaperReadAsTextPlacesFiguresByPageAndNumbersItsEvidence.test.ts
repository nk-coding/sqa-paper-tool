// @vitest-environment node
// Guard (ADR 7 §3): the phone reader's Text view puts figures and tables after the text of their page
// (the analysis may list them after the body) and numbers the sentences the project cites E1, E2 … in
// reading order, each knowing the claims that cite it; lost evidence and other papers are not marked.
import { describe, expect, it } from "vitest";
import type { Claim } from "@/lib/annotations/types";
import type { TextBlock } from "@/types";
import { evidenceMarks, placeFloats } from "./readerText";

const par = (key: string, page: number, ...sentences: string[]): TextBlock => ({ kind: "paragraph", key, page, sentences: sentences.map((s) => ({ key: s, text: s })) });
const fig = (key: string, page: number | null): TextBlock => ({ kind: "figure", key, label: key, caption: "", page });
const blocks: TextBlock[] = [
    { kind: "section", key: "sec:1", label: "1 Intro", text: "Intro", level: 1, page: 1 },
    par("p:1", 1, "s:1", "s:2"),
    par("p:2", 2, "s:3"),
    par("p:3", 3, "s:4"),
    fig("fig:1", 2),
    fig("fig:2", 1),
    fig("fig:3", null),
];
const ev = (paper_id: string, item_key: string, state?: "lost") => ({ paper_id, item_key, paper_ref: "x", title: null, kind: null, text: null, locator: null, file_id: null, state });
const claim = (id: string, ...evidence: ReturnType<typeof ev>[]) => ({ id, evidence }) as unknown as Claim;

describe("a paper read as text", () => {
    it("places each figure after the text of its page, in order, and keeps one without a page", () => {
        expect(placeFloats(blocks).map((b) => b.key)).toEqual(["sec:1", "p:1", "fig:2", "p:2", "fig:1", "p:3", "fig:3"]);
    });

    it("numbers the cited sentences in reading order with the claims citing them", () => {
        const claims = [claim("c1", ev("paper", "s:3"), ev("paper", "s:1")), claim("c2", ev("paper", "s:3"), ev("other", "s:2"), ev("paper", "s:4", "lost"))];
        const marks = evidenceMarks(blocks, claims, "paper");
        expect([...marks.entries()]).toEqual([["s:1", { no: 1, claimIds: ["c1"] }], ["s:3", { no: 2, claimIds: ["c1", "c2"] }]]);
    });
});
