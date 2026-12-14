/**
 * Rendering a HyLiMo diagram's PDF with no diagram open (the shell's sweep,
 * `components/editor/diagrams/export.ts`): a lease on the shared language servers, the render in
 * the layout worker (`render.ts`), the lease back.
 */
import type { RenderedPdf } from "../diagrams/export";
import { acquireLanguageServer } from "./languageServer";

export async function renderWithoutEditor(source: string): Promise<RenderedPdf> {
    const lease = acquireLanguageServer();
    try {
        return await lease.server.renderPdf(source);
    } finally {
        lease.release();
    }
}
