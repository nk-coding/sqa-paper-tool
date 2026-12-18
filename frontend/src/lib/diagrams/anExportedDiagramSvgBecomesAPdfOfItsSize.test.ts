import { describe, expect, it } from "vitest";
import { pdfFontFamily, plainStyle, prepareSvg, svgSize, svgToPdf } from "./svgToPdf";
import { layoutText } from "./svgText";

/** Shaped like draw.io's SVG export: adaptive colours, a label in a switch, the viewer notice. */
const SVG = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="390px" height="70px" viewBox="0 0 390 70">
<style type="text/css">@supports (color: light-dark(#000, #fff)) { svg { --ge-adaptive-fg: light-dark(#000000, #ffffff); } }</style>
<g><rect x="4" y="4" width="160" height="60" fill="#ffffff" stroke="#000000" style="fill: var(--ge-adaptive-bg, #ffffff); stroke: var(--ge-adaptive-fg, rgb(0, 0, 0));"/>
<switch><foreignObject requiredFeatures="http://www.w3.org/TR/SVG11/feature#Extensibility" width="100%" height="100%"><div xmlns="http://www.w3.org/1999/xhtml">Paper</div></foreignObject><text x="84" y="38" font-family="Helvetica" font-size="12px">Paper Über</text></switch>
<g><text x="200" y="38" font-family="Helvetica" font-size="12px"><tspan font-weight="bold">bold</tspan></text></g></g>
<switch><g requiredFeatures="http://www.w3.org/TR/SVG11/feature#Extensibility"/><a xlink:href="https://www.drawio.com/doc/faq/svg-export-text-problems"><text>Text is not SVG - cannot display</text></a></switch>
</svg>`;

/** draw.io exports SVG; the paper gets a PDF of exactly the drawing (docs/develop/drawio.md). */
describe("SVG to PDF", () => {
    it("keeps what a viewer without foreignObject shows, with plain colours and no notice", () => {
        const svg = prepareSvg(SVG);
        expect(svg.querySelector("switch")).toBeNull();
        expect(svg.querySelector("foreignObject")).toBeNull();
        expect(svg.querySelector("style")).toBeNull();
        expect(svg.textContent).toContain("Paper Über");
        expect(svg.textContent).not.toContain("cannot display");
        expect(svg.querySelector("rect")!.getAttribute("style")).toBe("fill: #ffffff; stroke: rgb(0, 0, 0);");
        expect(svgSize(svg)).toEqual({ width: 390, height: 70 });
        expect(() => prepareSvg("<html/>")).toThrow();
    });

    it("draws shapes whose colours draw.io writes as light-dark() in their light colour", () => {
        // As draw.io 29 exports a box and an arrow head: the style overrides the attributes.
        const svg = prepareSvg(`<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60" viewBox="0 0 200 60">
<rect x="4" y="4" width="180" height="44" fill="#f1f5f9" stroke="#334155" style="fill: light-dark(rgb(241, 245, 249), rgb(23, 27, 30)); stroke: light-dark(rgb(51, 65, 85), rgb(172, 184, 201));"/>
<path d="M 0 0 L 5 5 Z" fill="#64748b" style="fill: light-dark(#64748b, var(--ge-dark, #7e8c9f)); stroke-width: 2;"/></svg>`);
        expect(svg.querySelector("rect")!.getAttribute("style")).toBe("fill: rgb(241, 245, 249); stroke: rgb(51, 65, 85);");
        expect(svg.querySelector("path")!.getAttribute("style")).toBe("fill: #64748b; stroke-width: 2;");
        expect(plainStyle("stroke: light-dark(red,blue)")).toBe("stroke: red");
    });

    it("names every font by the PDF standard font that stands in for it, Helvetica by default", () => {
        expect(pdfFontFamily("Helvetica")).toBe("helvetica");
        expect(pdfFontFamily("'Times New Roman', serif")).toBe("times");
        expect(pdfFontFamily("Fira Code, Courier New")).toBe("courier");
        expect(pdfFontFamily("Comic Sans MS")).toBe("helvetica");
        expect(prepareSvg(SVG).querySelector("text")!.getAttribute("font-family")).toBe("helvetica");
    });

    it("places each run of text by the PDF fonts' widths, centred as the label was", () => {
        const svg = prepareSvg(`<svg xmlns="http://www.w3.org/2000/svg" width="200" height="40"><g font-family="Helvetica" font-size="10px" text-anchor="middle" fill="#000">
<g transform="translate(100,20)"><text x="0" y="12"><tspan>Paper  </tspan><tspan font-weight="bold"><tspan>bold</tspan></tspan><tspan> title</tspan></text></g></g></svg>`);
        const measured: string[] = [];
        layoutText(svg, (text, family, { bold }, size) => {
            measured.push(`${family}${bold ? "/b" : ""}@${size}:${text}`);
            return text.length * 5;
        });
        expect(measured).toEqual(["helvetica@10:Paper ", "helvetica/b@10:bold", "helvetica@10: title"]);
        const texts = [...svg.querySelectorAll("text")].map((t) => [t.getAttribute("x"), t.getAttribute("text-anchor"), t.getAttribute("font-weight"), t.textContent]);
        expect(texts).toEqual([["-40", "start", "normal", "Paper "], ["-10", "start", "bold", "bold"], ["10", "start", "normal", " title"]]);
    });

    it("draws a one-page PDF of the SVG's size with its text", async () => {
        // jsdom lays nothing out: svg2pdf measures text through getBBox, here 6 pt per character.
        const proto = SVGElement.prototype as unknown as { getBBox?: () => DOMRect };
        proto.getBBox ??= function (this: SVGElement) {
            return { x: 0, y: 0, width: 6 * (this.textContent?.length ?? 0), height: 12 } as DOMRect;
        };
        const pdf = new TextDecoder("latin1").decode(await svgToPdf(SVG));
        expect(pdf.startsWith("%PDF-")).toBe(true);
        expect(pdf).toMatch(/\/MediaBox \[0 0 390\.?0* 70\.?0*\]/);
        expect(pdf).toContain("/BaseFont /Helvetica-Bold");
    });
});
