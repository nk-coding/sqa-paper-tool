/**
 * Text of an SVG figure placed for the PDF's own fonts (`svgToPdf.ts`). svg2pdf centres text and
 * strings tspans together by measuring them with the *browser's* fonts, which differ from the PDF's
 * standard fonts wherever "Helvetica" is not installed (a centred label drifts, bold words get
 * gaps). So every `<text>` is laid out here with the PDF's metrics first: each run of text in one
 * style becomes a `<text>` of its own at an explicit x, anchored at its start, and svg2pdf measures
 * nothing.
 */

/** The width of `text` in the PDF font `family` (`helvetica`, `times`, `courier`) at `size` pt. */
export type MeasureText = (text: string, family: string, style: { bold: boolean; italic: boolean }, size: number) => number;

/** A presentation attribute as it applies to `el`: from the element or its nearest ancestor (attribute or style). */
function inherited(el: Element | null, name: string): string | null {
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
        const style = e.getAttribute("style");
        const m = style && new RegExp(`(?:^|;)\\s*${name}\\s*:\\s*([^;]+)`).exec(style);
        if (m) return m[1].trim();
        const attr = e.getAttribute(name);
        if (attr !== null && attr !== "inherit") return attr;
    }
    return null;
}

interface Run {
    text: string;
    from: Element;
}

/** The text nodes of `text` in order, whitespace collapsed as SVG does by default (one space, none at the ends). */
function runsOf(text: Element): Run[] {
    const runs: Run[] = [];
    const walker = text.ownerDocument.createTreeWalker(text, 4 /* NodeFilter.SHOW_TEXT */);
    let prevSpace = true;
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
        let s = (n.nodeValue ?? "").replace(/[\t\n\r ]+/g, " ");
        if (prevSpace) s = s.replace(/^ /, "");
        if (!s) continue;
        prevSpace = s.endsWith(" ");
        runs.push({ text: s, from: n.parentElement! });
    }
    const last = runs.at(-1);
    if (last) last.text = last.text.replace(/ $/, "");
    return runs.filter((r) => r.text);
}

const COPIED = ["fill", "stroke", "text-decoration", "opacity", "fill-opacity"];

function runStyle(run: Run) {
    const weight = inherited(run.from, "font-weight") ?? "normal";
    return {
        bold: weight === "bold" || weight === "bolder" || Number(weight) >= 600,
        italic: /italic|oblique/.test(inherited(run.from, "font-style") ?? ""),
        family: inherited(run.from, "font-family") ?? "helvetica",
        size: parseFloat(inherited(run.from, "font-size") ?? "") || 16,
    };
}

/** One `<text>` replaced by its runs, each at its own x (see the module comment). */
function layout(text: Element, measure: MeasureText): void {
    const runs = runsOf(text);
    const styles = runs.map(runStyle);
    const widths = runs.map((r, i) => measure(r.text, styles[i].family, styles[i], styles[i].size));
    const total = widths.reduce((a, b) => a + b, 0);
    const anchor = inherited(text, "text-anchor") ?? "start";
    let x = (parseFloat(text.getAttribute("x") ?? "") || 0) - (anchor === "middle" ? total / 2 : anchor === "end" ? total : 0);
    const doc = text.ownerDocument;
    const group = doc.createElementNS(text.namespaceURI, "g");
    runs.forEach((run, i) => {
        const t = doc.createElementNS(text.namespaceURI, "text");
        t.setAttribute("x", String(x));
        t.setAttribute("y", text.getAttribute("y") ?? "0");
        t.setAttribute("text-anchor", "start");
        t.setAttribute("xml:space", "preserve");
        t.setAttribute("font-weight", styles[i].bold ? "bold" : "normal");
        t.setAttribute("font-style", styles[i].italic ? "italic" : "normal");
        for (const name of COPIED) {
            const v = run.from === text ? null : inherited(run.from, name);
            if (v !== null) t.setAttribute(name, v);
        }
        t.textContent = run.text;
        group.appendChild(t);
        x += widths[i];
    });
    text.replaceWith(group);
}

/** Lays out every `<text>` of `svg` with `measure` (fonts must already be PDF font names). */
export function layoutText(svg: Element, measure: MeasureText): void {
    for (const text of [...svg.querySelectorAll("text")]) layout(text, measure);
}
