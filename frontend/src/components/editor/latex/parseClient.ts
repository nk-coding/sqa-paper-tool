/**
 * Runs `extractStructure` (extract.ts) in a Web Worker (Vite `?worker`), queued one request at a
 * time. Without workers (tests, old browsers) it falls back to an idle callback on the
 * main thread. Both paths load unified-latex lazily so it stays out of the main bundle.
 */
import type { LatexStructure } from "./structure";

interface Pending { text: string; resolve: (s: LatexStructure) => void }

let worker: Worker | null | undefined;
let workerLoading: Promise<Worker | null> | null = null;
let seq = 0;
const pending = new Map<number, Pending>();

async function loadWorker(): Promise<Worker | null> {
    if (worker !== undefined) return worker;
    workerLoading ??= (async () => {
        try {
            if (typeof Worker === "undefined") throw new Error("no workers");
            const { default: ParserWorker } = await import("./parser.worker?worker");
            const w = new ParserWorker();
            w.onmessage = (e: MessageEvent<{ id: number; result: LatexStructure }>) => {
                pending.get(e.data.id)?.resolve(e.data.result);
                pending.delete(e.data.id);
            };
            w.onerror = () => failOver();
            worker = w;
        } catch {
            worker = null;
        }
        return worker ?? null;
    })();
    return workerLoading;
}

/** The worker died (e.g. CSP): finish everything it still owed on the main thread. */
function failOver(): void {
    worker?.terminate();
    worker = null;
    for (const [id, p] of pending) {
        pending.delete(id);
        void parseOnIdle(p.text).then(p.resolve);
    }
}

function idle(): Promise<void> {
    return new Promise((resolve) => {
        if (typeof requestIdleCallback === "function") requestIdleCallback(() => resolve(), { timeout: 500 });
        else setTimeout(resolve, 0);
    });
}

async function parseOnIdle(text: string): Promise<LatexStructure> {
    await idle();
    const { extractStructure } = await import("./extract");
    return extractStructure(text);
}

/** Parse LaTeX source into its structure, off the main thread where possible. */
export async function parseLatex(text: string): Promise<LatexStructure> {
    const w = await loadWorker();
    if (!w) return parseOnIdle(text);
    const id = ++seq;
    return new Promise((resolve) => {
        pending.set(id, { text, resolve });
        w.postMessage({ id, text });
    });
}
