/**
 * Writing a diagram's PDF into the project: render in the layout worker (`render.ts`), upload to
 * the export target through the ordinary upload route, so the PDF is a project file like any
 * figure (git snapshots, zips and compiles see it; the server's automatic build picks it up).
 * Rendering stays in the browser: HyLiMo is JavaScript and the backend image has no JavaScript
 * runtime (docs/develop/hylimo.md).
 */
import { errorText } from "@/lib/api";
import { exportTargetOf } from "@/lib/hylimo/diagrams";
import { baseName } from "@/lib/writing/tree";
import { acquireLanguageServer, type HylimoLanguageServer } from "./languageServer";

export interface Uploader {
    upload(file: File, path: string): Promise<unknown>;
}

export type ExportOutcome =
    | { status: "exported"; target: string; at: Date }
    | { status: "off" }
    | { status: "unchanged" }
    | { status: "failed"; target: string | null; reason: "invalidTarget" | "hasErrors" | "upload"; detail?: string };

/** Renders `source` and writes the PDF to the target its header names (unless `shouldWrite` says no). */
export async function exportDiagram(
    server: HylimoLanguageServer, uploader: Uploader, hylPath: string, source: string, shouldWrite?: () => Promise<boolean>,
): Promise<ExportOutcome> {
    const target = exportTargetOf(source, hylPath);
    if (target.kind === "none") return { status: "off" };
    if (target.kind === "invalid") return { status: "failed", target: null, reason: "invalidTarget", detail: target.value };
    const { pdf, errors } = await server.renderPdf(source);
    if (!pdf) return { status: "failed", target: target.path, reason: "hasErrors", detail: errors[0] };
    if (shouldWrite && !(await shouldWrite())) return { status: "unchanged" };
    try {
        await uploader.upload(new File([pdf as Uint8Array<ArrayBuffer>], baseName(target.path), { type: "application/pdf" }), target.path);
    } catch (err) {
        return { status: "failed", target: target.path, reason: "upload", detail: errorText(err) };
    }
    return { status: "exported", target: target.path, at: new Date() };
}

/** The same with a lease of its own (the stale-PDF sweep, with no diagram open). */
export async function exportWithoutEditor(
    uploader: Uploader, hylPath: string, source: string, shouldWrite?: () => Promise<boolean>,
): Promise<ExportOutcome> {
    const lease = acquireLanguageServer();
    try {
        return await exportDiagram(lease.server, uploader, hylPath, source, shouldWrite);
    } finally {
        lease.release();
    }
}
