/**
 * Renders a HyLiMo diagram to its PDF outside the browser, with the app's own renderer
 * (`src/components/editor/hylimo/render.ts`, paper colours): for scripts such as
 * `scripts/seed-demo.py`, which need a figure before any browser has the project open.
 *
 *     node scripts/hylimo-pdf.ts < diagram.hyl > diagram.pdf
 *
 * Exit code 1 and the errors on stderr when the source does not render.
 */
import { DiagramEngine } from "@hylimo/diagram";
import { renderPdf } from "../src/components/editor/hylimo/render.ts";

const chunks: Buffer[] = [];
for await (const chunk of process.stdin) chunks.push(chunk as Buffer);
const { pdf, errors } = await renderPdf(new DiagramEngine([], 1_000_000), Buffer.concat(chunks).toString("utf8"));
if (!pdf) {
    process.stderr.write(`${errors.join("\n") || "the diagram draws nothing"}\n`);
    process.exit(1);
}
process.stdout.write(pdf);
