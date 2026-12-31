// @vitest-environment node
import { describe, expect, it } from "vitest";
import { passageSegments } from "@/components/pdf/passageMatch";
import { expandMacros, locateSelection, macroTexts, type SelectionContext } from "./selectionSource";

const DEFS = [
    { name: "\\tool", body: "\\textsc{MDEO-Cloud}\\xspace" },
    { name: "\\toolx", body: "\\tool{} 2" },
    { name: "\\loop", body: "\\loop" },
    { name: "\\pair", body: "#1 and more", nargs: 1 },
];
const macros = macroTexts(DEFS);
const SOURCE = [
    "We measured 12 runs and \\emph{all} of them ended.",
    "The search is NSGA-II~\\cite{Deb2002} in \\tool~\\cite{Krieger2026}, with mutation and crossover operators.",
    "We refer to \\pair{x} throughout this text, and $n = 7$ holds for it.",
].join("\n");
const HINT = SOURCE.indexOf("The search");
const find = (text: string, ctx: SelectionContext = {}, hint = HINT) => {
    const r = locateSelection(SOURCE, text, hint, { macros, ...ctx });
    return r && SOURCE.slice(r.start, r.end);
};

describe("a PDF selection of generated text is placed", () => {
    it("on the macro that prints it, whole, also when only part of it is selected", () => {
        expect(find("MDEO-Cloud")).toBe("\\tool");
        expect(find("Cloud [12]", { before: "The search is NSGA-II [5] in MDEO-", after: ", with mutation" })).toBe("\\tool~\\cite{Krieger2026}");
        expect(find("in MDEO-Cloud [12], with mutation")).toBe("in \\tool~\\cite{Krieger2026}, with mutation");
        expect(locateSelection(SOURCE, "MDEO-Cloud", HINT)).toBeNull();
    });

    it("by the words around it when no source text prints it, never on the same characters elsewhere", () => {
        const around = { before: "The search is NSGA-II [5] in MDEO-Cloud ", after: ", with mutation and crossover" };
        expect(find("[12]", around)).toBe("\\cite{Krieger2026}");
        expect(find("12", { before: `${around.before}[`, after: `]${around.after}` })).toBe("\\cite{Krieger2026}");
        expect(find("n = 7", { before: "throughout this text, and ", after: " holds for it." })).toBe("$n = 7$");
    });

    it("nowhere when neither is in the source", () => {
        expect(find("[12]", { before: "words of another ", after: " document entirely" })).toBeNull();
        expect(find("entirely different", { before: "", after: "" })).toBeNull();
    });
});

describe("the project's macros", () => {
    it("print their text through other macros; those with arguments and endless ones print none", () => {
        expect([...macros]).toEqual([["tool", "MDEO-Cloud"], ["toolx", "MDEO-Cloud 2"]]);
    });

    it("are spelled out to find a commented passage in the PDF", () => {
        expect(passageSegments(expandMacros("in \\tool~\\cite{K}", macros))).toEqual(["in MDEO-Cloud", ""]);
        expect(expandMacros("\\toolbox \\\\tool", macros)).toBe("\\toolbox \\\\tool");
    });
});
