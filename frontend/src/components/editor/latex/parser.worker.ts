// Parses LaTeX off the main thread (a 2,000-line file takes ~0.5 s in unified-latex).
import { extractStructure } from "./extract";

interface WorkerScope {
    onmessage: ((e: MessageEvent<{ id: number; text: string }>) => void) | null;
    postMessage(message: unknown): void;
}

const scope = self as unknown as WorkerScope;
scope.onmessage = (e) => {
    scope.postMessage({ id: e.data.id, result: extractStructure(e.data.text) });
};
