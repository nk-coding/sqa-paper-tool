// Guard: hovering a citation in the Claims area's PDF shows the cited paper's card, as in the editor's
// PDF. Both panes take the card from the one project-wired hover (projectCiteHover.ts): citation links
// (hyperref) through the viewer's `link-hover`, plain "[10]" labels through the pointer and SyncTeX.
import { describe, expect, it } from "vitest";
import editorPane from "@/components/editor/pdf/PdfPane.vue?raw";
import claimsPane from "./SentencePane.vue?raw";

describe("a citation in the Claims area's PDF", () => {
    for (const [name, src] of [["the editor's PDF", editorPane], ["the Claims PDF", claimsPane]] as const) {
        it(`shows its paper's card in ${name}`, () => {
            expect(src).toMatch(/const cite = useProjectCiteHover\(/);
            expect(src).toMatch(/@link-hover="cite\.onLinkHover"/);
            expect(src).toMatch(/@pointermove="cite\.onPointerMove"/);
            expect(src).toMatch(/@pointerleave="cite\.onPointerLeave"/);
            expect(src).toMatch(/<PdfCiteCard :card="cite\.card\.value"[^>]*@open="cite\.open"/);
        });
    }
});
