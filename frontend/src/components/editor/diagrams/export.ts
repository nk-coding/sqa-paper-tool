/**
 * Writing a diagram's PDF into the project, for every diagram language (docs/develop/diagrams.md):
 * render, then upload to the export target through the ordinary upload route, so the PDF is a
 * project file like any figure (git snapshots, zips and compiles see it; the server's automatic
 * build picks it up). Rendering stays in the browser: the diagram engines are JavaScript and the
 * backend image has no JavaScript runtime.
 *
 * Light on purpose (the shell's sweep imports it): each language's renderer loads only when a PDF
 * is actually written.
 */
import { errorText } from "@/lib/api";
import type { ExportTarget } from "@/lib/diagrams/exportTarget";
import { diagramFormatOf, exportTargetOf } from "@/lib/diagrams/formats";
import { baseName } from "@/lib/writing/tree";

export interface Uploader {
    upload(file: File, path: string): Promise<unknown>;
}

/** A rendered diagram: the PDF, or null and the errors that kept it from rendering. */
export interface RenderedPdf {
    pdf: Uint8Array | null;
    errors: string[];
}

export type RenderPdf = (source: string) => Promise<RenderedPdf>;

export type ExportOutcome =
    | { status: "exported"; target: string; at: Date }
    | { status: "off" }
    | { status: "unchanged" }
    | { status: "failed"; target: string | null; reason: "invalidTarget" | "hasErrors" | "upload"; detail?: string };

/**
 * Each format's renderer without an open editor (by `DiagramFormat.id`), loaded on first use.
 * A new diagram language adds its line here.
 */
const HEADLESS: Record<string, () => Promise<RenderPdf>> = {
    hylimo: () => import("../hylimo/exporter").then((m) => m.renderWithoutEditor),
    drawio: () => import("../drawio/render").then((m) => m.renderWithoutEditor),
};

/** Renders (unless the export is off or its target invalid) and writes the PDF, unless `shouldWrite` says no. */
export async function writeDiagramPdf(
    uploader: Uploader, target: ExportTarget, render: () => Promise<RenderedPdf>, shouldWrite?: () => Promise<boolean>,
): Promise<ExportOutcome> {
    if (target.kind === "none") return { status: "off" };
    if (target.kind === "invalid") return { status: "failed", target: null, reason: "invalidTarget", detail: target.value };
    const { pdf, errors } = await render();
    if (!pdf) return { status: "failed", target: target.path, reason: "hasErrors", detail: errors[0] };
    if (shouldWrite && !(await shouldWrite())) return { status: "unchanged" };
    try {
        await uploader.upload(new File([pdf as Uint8Array<ArrayBuffer>], baseName(target.path), { type: "application/pdf" }), target.path);
    } catch (err) {
        return { status: "failed", target: target.path, reason: "upload", detail: errorText(err) };
    }
    return { status: "exported", target: target.path, at: new Date() };
}

/** The same for a diagram that is not open here (the shell's sweep), with its format's own renderer. */
export async function exportWithoutEditor(
    uploader: Uploader, path: string, source: string, shouldWrite?: () => Promise<boolean>,
): Promise<ExportOutcome> {
    const load = HEADLESS[diagramFormatOf(path)?.id ?? ""];
    if (!load) return { status: "off" };
    return writeDiagramPdf(uploader, exportTargetOf(source, path), async () => (await load())(source), shouldWrite);
}
