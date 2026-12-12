import { describe, expect, it } from "vitest";
import type { Build, Diagnostic } from "./types";
import { countsOf, diagnosticsFor, firstError, groupDiagnostics } from "./diagnostics";

const d = (severity: Diagnostic["severity"], file: string | null, line: number | null, message = "m"): Diagnostic => ({
    severity, file, line, message, source: "latex",
});

const LIST = [
    d("warning", "main.tex", 30),
    d("badbox", "intro.tex", 3),
    d("error", "intro.tex", 12),
    d("warning", "intro.tex", 12),
    d("info", null, null),
    d("error", "main.tex", 5),
];

describe("build diagnostics group by file", () => {
    it("lists files with errors first, then by path, file-less last", () => {
        const groups = groupDiagnostics(LIST);
        expect(groups.map((g) => g.file)).toEqual(["intro.tex", "main.tex", null]);
        expect(groups[0].items.map((x) => `${x.line}:${x.severity}`)).toEqual(["3:badbox", "12:error", "12:warning"]);
        expect(groups[0]).toMatchObject({ errors: 1, warnings: 1 });
    });

    it("filters by severity", () => {
        expect(groupDiagnostics(LIST, "error").flatMap((g) => g.items)).toHaveLength(2);
        expect(groupDiagnostics(LIST, "badbox").map((g) => g.file)).toEqual(["intro.tex"]);
        expect(groupDiagnostics(LIST, "warning").flatMap((g) => g.items)).toHaveLength(3);
    });

    it("finds the first located error and the diagnostics of one file", () => {
        expect(firstError(LIST)).toMatchObject({ file: "intro.tex", line: 12 });
        expect(firstError([d("warning", "a", 1)])).toBeNull();
        expect(diagnosticsFor(LIST, "main.tex")).toHaveLength(2);
    });

    it("takes counts from the build, else from its diagnostics", () => {
        const build = { counts: {}, diagnostics: LIST } as unknown as Build;
        expect(countsOf(build)).toEqual({ errors: 2, warnings: 2, badboxes: 1 });
        expect(countsOf({ ...build, counts: { errors: 7 } })).toMatchObject({ errors: 7 });
        expect(countsOf(null)).toEqual({ errors: 0, warnings: 0, badboxes: 0 });
    });
});
