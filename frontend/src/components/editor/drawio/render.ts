/**
 * A draw.io diagram's PDF (docs/develop/drawio.md, "PDF export"): the frame exports the diagram as
 * SVG (cropped to the drawing, light, labels as SVG text where draw.io can, see
 * infra/drawio/PostConfig.js), the browser turns it into PDF (`lib/diagrams/svgToPdf.ts`).
 *
 * `renderWithoutEditor` is the shell's sweep renderer (`diagrams/export.ts`, `HEADLESS`): a hidden
 * frame of its own loads the source, exports, and goes away. One at a time per page.
 */
import { appRoot } from "@/lib/basePath";
import { errorText } from "@/lib/api";
import type { RenderedPdf } from "../diagrams/export";
import { DrawioFrame } from "./frame";
import { drawioUrl } from "./protocol";

/** The PDF of what `frame` shows. */
export async function renderFramePdf(frame: Pick<DrawioFrame, "exportSvg">): Promise<RenderedPdf> {
    try {
        const svg = await frame.exportSvg();
        const { svgToPdf } = await import("@/lib/diagrams/svgToPdf");
        return { pdf: await svgToPdf(svg), errors: [] };
    } catch (err) {
        return { pdf: null, errors: [errorText(err)] };
    }
}

/** A hidden frame in the page, sized like an editor (draw.io lays out against its window). */
function hiddenFrame(): HTMLIFrameElement {
    const iframe = document.createElement("iframe");
    iframe.setAttribute("aria-hidden", "true");
    iframe.tabIndex = -1;
    iframe.style.cssText = "position:fixed;left:-10000px;top:0;width:1200px;height:800px;border:0;visibility:hidden";
    iframe.src = drawioUrl(`${appRoot()}/`, { lang: "en", dark: false });
    return iframe;
}

const LOAD_TIMEOUT_MS = 60_000;

async function renderOnce(source: string): Promise<RenderedPdf> {
    const iframe = hiddenFrame();
    let frame: DrawioFrame | null = null;
    try {
        const loaded = new Promise<void>((resolve, reject) => {
            const timer = setTimeout(() => reject(new Error("draw.io did not start")), LOAD_TIMEOUT_MS);
            frame = new DrawioFrame(() => iframe.contentWindow, {
                ready: () => frame!.load(source, { readOnly: true, dark: false }),
                loaded: () => {
                    clearTimeout(timer);
                    resolve();
                },
                changed: () => undefined,
            });
        });
        document.body.appendChild(iframe);
        await loaded;
        return await renderFramePdf(frame!);
    } catch (err) {
        return { pdf: null, errors: [errorText(err)] };
    } finally {
        (frame as DrawioFrame | null)?.dispose();
        iframe.remove();
    }
}

let queue: Promise<unknown> = Promise.resolve();

export function renderWithoutEditor(source: string): Promise<RenderedPdf> {
    const next = queue.then(() => renderOnce(source));
    queue = next.catch(() => undefined);
    return next;
}
