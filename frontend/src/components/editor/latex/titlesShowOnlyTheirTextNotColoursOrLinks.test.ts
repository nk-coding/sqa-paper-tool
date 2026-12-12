// Guard: outline and caption titles read as text. Arguments that are not text (a colour, a URL, a
// footnote, spacing) never leak into the title, e.g. `\textcolor{black}{Overview}` is "Overview".
import { describe, expect, it } from "vitest";
import { plainText } from "./scan";

describe("plainText", () => {
    it("keeps the text of coloured and linked titles only", () => {
        expect(plainText("\\textcolor{black}{Overview of the research process}")).toBe("Overview of the research process");
        expect(plainText("\\colorbox{yellow}{Draft} results")).toBe("Draft results");
        expect(plainText("See \\href{https://example.org}{the site}")).toBe("See the site");
    });

    it("drops colour switches, footnotes and spacing", () => {
        expect(plainText("{\\color{red}Results}\\footnote{Preliminary.}\\hspace{2pt} now")).toBe("Results now");
    });

    it("still unwraps formatting and keeps math", () => {
        expect(plainText("\\textbf{Bold} and $x^2$")).toBe("Bold and $x^2$");
    });
});
