/**
 * An SVG figure to a one-page PDF of exactly its size, in the browser: svg2pdf.js draws it into
 * jsPDF (both MIT, yWorks / parallax), vector paths and real text in the PDF's standard fonts
 * (Helvetica, Times, Courier). Used for draw.io diagrams (docs/develop/drawio.md), whose editor
 * exports SVG but no PDF without a server; loaded only when a PDF is written.
 *
 * `prepareSvg` first makes the SVG plain enough for svg2pdf: CSS variables resolved to their
 * fallback and `light-dark(light, dark)` to its light colour (draw.io writes every shape's fill and
 * stroke that way; svg2pdf cannot read it and drew the shapes without either), `<switch>` resolved to the content a viewer without foreignObject shows (draw.io's text
 * fallback for labels it could not turn into SVG text), the "cannot display" notice dropped, and
 * every font named by the standard font that stands in for it (svg2pdf would take Times for any
 * name it does not know, "Helvetica" included). Then the text is laid out with the PDF fonts'
 * metrics (`svgText.ts`). Last, DOMPurify (SVG profile) takes out scripts, event handlers, foreign
 * HTML and `javascript:` links, and references leave only for `data:` or the document itself: the
 * SVG comes from a diagram any editor may have written, and `svgToPdf` attaches it to the app's live
 * document, where an `onload` would run and an `<image href>` would be fetched.
 */

import DOMPurify from "dompurify";
import type { jsPDF as JsPdf } from "jspdf";
import type {} from "svg2pdf.js"; // its augmentation of jsPDF (`pdf.svg`); the code loads lazily below
import { layoutText, type MeasureText } from "./svgText";

const SVG_NS = "http://www.w3.org/2000/svg";
/** `var(--name, fallback)` with a fallback that may hold one level of parentheses (`rgb(…)`). */
const CSS_VAR = /var\(--[\w-]+\s*,\s*((?:[^()]|\([^()]*\))*)\)/g;

/** `light-dark(light, dark)` with colours that may hold one level of parentheses (`rgb(…)`). */
const LIGHT_DARK = /light-dark\(\s*((?:[^(),]|\([^()]*\))+?)\s*,(?:[^()]|\([^()]*\))*\)/g;

/** A style with CSS variables at their fallback and adaptive colours at their light one (PDFs are light). */
export function plainStyle(style: string): string {
    return style.replace(CSS_VAR, (_, fallback: string) => fallback.trim()).replace(LIGHT_DARK, (_, light: string) => light.trim());
}

function resolveVariables(svg: Element): void {
    for (const el of [svg, ...svg.querySelectorAll("[style]")]) {
        const style = el.getAttribute("style");
        if (style && /var\(|light-dark\(/.test(style)) el.setAttribute("style", plainStyle(style));
    }
    for (const style of [...svg.querySelectorAll("style")]) {
        if (style.textContent?.includes("light-dark(")) style.remove();
    }
}

/** The PDF standard fonts by the names draw.io and browsers use for them (lower case). */
const STANDARD_FONTS: Record<string, string> = {
    helvetica: "helvetica", arial: "helvetica", verdana: "helvetica", tahoma: "helvetica", "sans-serif": "helvetica",
    times: "times", "times new roman": "times", georgia: "times", garamond: "times", serif: "times",
    courier: "courier", "courier new": "courier", monospace: "courier", consolas: "courier",
};

/** The standard font for a CSS font-family list: the first one known, else Helvetica (draw.io's default). */
export function pdfFontFamily(families: string): string {
    for (const name of families.split(",")) {
        const font = STANDARD_FONTS[name.trim().replace(/^["']|["']$/g, "").toLowerCase()];
        if (font) return font;
    }
    return "helvetica";
}

function resolveFonts(svg: Element): void {
    for (const el of [svg, ...svg.querySelectorAll("[font-family]")]) {
        const family = el.getAttribute("font-family");
        if (family) el.setAttribute("font-family", pdfFontFamily(family));
    }
    for (const el of svg.querySelectorAll("[style*='font-family']")) {
        const style = el.getAttribute("style")!;
        el.setAttribute("style", style.replace(/font-family\s*:\s*([^;]+)/g, (_, list: string) => `font-family: ${pdfFontFamily(list)}`));
    }
}

/** What a renderer without foreignObject support shows of a `<switch>`: its first plain child. */
function resolveSwitches(svg: Element): void {
    for (const sw of [...svg.querySelectorAll("switch")].reverse()) {
        const shown = [...sw.children].find((c) => c.localName !== "foreignObject" && !c.hasAttribute("requiredFeatures"));
        const notice = shown?.localName === "a" && (shown.getAttribute("xlink:href") ?? shown.getAttribute("href") ?? "").includes("drawio.com");
        if (shown && !notice) sw.replaceWith(shown);
        else sw.remove();
    }
}

const LOCAL_REFERENCE = /^\s*(?:#|data:)/i;

/** Sanitised in place (see the module comment); `<a>` keeps its (checked) link, it is never followed. */
export function sanitizeSvg(svg: Element): void {
    DOMPurify.sanitize(svg, { IN_PLACE: true, USE_PROFILES: { svg: true, svgFilters: true } });
    for (const el of [svg, ...svg.querySelectorAll("*")]) {
        if (el.localName === "a") continue;
        for (const name of ["href", "xlink:href"]) {
            const ref = el.getAttribute(name);
            if (ref !== null && !LOCAL_REFERENCE.test(ref)) el.removeAttribute(name);
        }
    }
}

/** The SVG element to draw, cleaned up (see the module comment). Throws on markup that is no SVG. */
export function prepareSvg(svgText: string): SVGSVGElement {
    const doc = new DOMParser().parseFromString(svgText, "image/svg+xml");
    const svg = doc.documentElement;
    if (svg.namespaceURI !== SVG_NS || svg.localName !== "svg" || doc.getElementsByTagName("parsererror").length) {
        throw new Error("not an SVG document");
    }
    resolveVariables(svg);
    resolveSwitches(svg);
    resolveFonts(svg);
    sanitizeSvg(svg);
    return svg as unknown as SVGSVGElement;
}

/** The figure's size in points (1 SVG px = 1 pt, as LaTeX scales the figure anyway). */
export function svgSize(svg: Element): { width: number; height: number } {
    const box = (svg.getAttribute("viewBox") ?? "").split(/[\s,]+/).map(Number);
    const width = parseFloat(svg.getAttribute("width") ?? "") || box[2] || 0;
    const height = parseFloat(svg.getAttribute("height") ?? "") || box[3] || 0;
    if (!(width > 0 && height > 0)) throw new Error("the SVG has no size");
    return { width, height };
}

/** Text widths by the PDF's own font metrics (the standard fonts' AFM widths in jsPDF). */
function pdfMetrics(pdf: JsPdf): MeasureText {
    return (text, family, { bold, italic }, size) => {
        pdf.setFont(family, bold && italic ? "bolditalic" : bold ? "bold" : italic ? "italic" : "normal");
        return pdf.getStringUnitWidth(text) * size;
    };
}

export async function svgToPdf(svgText: string): Promise<Uint8Array> {
    const svg = prepareSvg(svgText);
    const { width, height } = svgSize(svg);
    const [{ jsPDF }] = await Promise.all([import("jspdf"), import("svg2pdf.js")]);
    const pdf = new jsPDF({ unit: "pt", format: [width, height], orientation: width > height ? "landscape" : "portrait", compress: true });
    layoutText(svg, pdfMetrics(pdf));
    // svg2pdf measures and resolves styles on an element in a document: attach it out of sight.
    const host = document.createElement("div");
    host.style.cssText = "position:fixed;left:-100000px;top:0;visibility:hidden";
    host.appendChild(document.importNode(svg, true));
    document.body.appendChild(host);
    try {
        await pdf.svg(host.firstElementChild as Element, { x: 0, y: 0, width, height });
    } finally {
        host.remove();
    }
    return new Uint8Array(pdf.output("arraybuffer"));
}
