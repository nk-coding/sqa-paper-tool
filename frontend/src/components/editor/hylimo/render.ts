/**
 * A diagram's source to the PDF that LaTeX includes: HyLiMo's own engine lays it out and its PDF
 * renderer (pdfkit) draws it, the same two steps as HyLiMo's CLI. Runs in the layout worker
 * (`server.worker.ts`) and in the tests.
 *
 * Always in the paper's colours, black on white, whatever the app theme is: the picture on screen
 * follows the theme, the figure in the paper does not.
 */
import type { DiagramEngine, RenderErrors } from "@hylimo/diagram";
import type { DiagramConfig } from "@hylimo/diagram-common";

export const PAPER_CONFIG: DiagramConfig = {
    theme: "light",
    primaryColor: "#000000",
    backgroundColor: "#ffffff",
    enableFontSubsetting: true,
    // A diagram may name a font by URL; nothing leaves the house, so only HyLiMo's bundled fonts.
    enableExternalFonts: false,
};

export interface PdfResult {
    /** The PDF, or null when the source has errors or draws nothing. */
    pdf: Uint8Array | null;
    errors: string[];
}

function messages(errors: RenderErrors): string[] {
    return [
        ...errors.lexingErrors.map((e) => `${e.line}:${e.column} ${e.message}`),
        ...errors.parserErrors.map((e) => `${e.token.startLine}:${e.token.startColumn} ${e.message}`),
        ...errors.interpreterErrors.map((e) => e.message),
        ...errors.layoutErrors.map((e) => e.message),
    ];
}

function concat(parts: Uint8Array[]): Uint8Array {
    const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
    let at = 0;
    for (const p of parts) {
        out.set(p, at);
        at += p.length;
    }
    return out;
}

/** Renders `source` to one PDF page sized to the diagram (HyLiMo's 10 pt margin). */
export async function renderPdf(engine: DiagramEngine, source: string): Promise<PdfResult> {
    const result = await engine.render(source, PAPER_CONFIG);
    const errors = messages(result.errors);
    const root = result.layoutedDiagram?.rootElement;
    if (errors.length || !root) return { pdf: null, errors: errors.length ? errors : ["empty diagram"] };
    // Loaded on the first export only: pdfkit is the larger half of this worker's code.
    const { PDFRenderer } = await import("@hylimo/diagram-render-pdf");
    const parts = await new PDFRenderer().render(root, PAPER_CONFIG.backgroundColor);
    return { pdf: concat(parts), errors: [] };
}
