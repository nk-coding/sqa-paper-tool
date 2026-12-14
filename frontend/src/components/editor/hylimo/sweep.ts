/**
 * Keeps diagram PDFs in step with their sources when the diagram is not open in this browser:
 * an agent edited the `.hyl` with the file tools, a collaborator closed the tab before the PDF was
 * written, a push changed it. The shell runs a pass when the project opens, after build events
 * (the server builds a few seconds after any change) and before a compile started here; a pass
 * renders every `.hyl` whose PDF is missing or older than the source (`isExportStale`).
 *
 * Only members who may edit run it. Two open browsers could both render the same change: each
 * waits a random moment first and checks again right before the upload, and the later one finds
 * the PDF fresh. A source that does not render is not retried until it changes.
 *
 * Light on purpose (the shell imports it): HyLiMo itself loads only when a PDF is actually stale.
 */
import type { Ref } from "vue";
import { exportTargetOf, isExportStale, isHylimoPath } from "@/lib/hylimo/diagrams";
import type { EditorFile } from "@/lib/writing/types";

export interface SweepDeps {
    canEdit: Readonly<Ref<boolean>>;
    listFiles(): Promise<EditorFile[]>;
    readSource(file: EditorFile): Promise<string>;
    upload(file: File, path: string): Promise<unknown>;
}

export interface StaleDiagram {
    file: EditorFile;
    source: string;
}

const key = (f: EditorFile) => `${f.id}@${f.updated_at}`;

function isDiagram(f: EditorFile): boolean {
    return f.kind === "text" && !f.generated && isHylimoPath(f.path);
}

/** The diagrams of `files` whose PDF has to be rendered again, with their source (`skip`: by key). */
export async function staleDiagrams(files: EditorFile[], readSource: (f: EditorFile) => Promise<string>, skip: ReadonlySet<string> = new Set()): Promise<StaleDiagram[]> {
    const out: StaleDiagram[] = [];
    for (const file of files.filter(isDiagram)) {
        if (skip.has(key(file))) continue;
        const source = await readSource(file);
        const target = exportTargetOf(source, file.path);
        if (target.kind === "file" && isExportStale(file, files.find((f) => f.path === target.path))) out.push({ file, source });
    }
    return out;
}

const SETTLE_MS = 1000;
const JITTER_MS = 2500;

export function createDiagramSweep(deps: SweepDeps) {
    const failed = new Set<string>();
    const sources = new Map<string, string>(); // by key: a file is read once per version
    const read = async (f: EditorFile) => sources.get(key(f)) ?? sources.set(key(f), await deps.readSource(f)).get(key(f))!;
    let running: Promise<void> | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;

    /** Right before the upload: has another browser written this PDF meanwhile? */
    async function stillStale(d: StaleDiagram): Promise<boolean> {
        const target = exportTargetOf(d.source, d.file.path);
        if (target.kind !== "file") return false;
        return isExportStale(d.file, (await deps.listFiles()).find((f) => f.path === target.path));
    }

    async function pass(): Promise<void> {
        if (!deps.canEdit.value) return;
        const files = await deps.listFiles();
        if (!files.some(isDiagram)) return;
        const stale = await staleDiagrams(files, read, failed);
        if (!stale.length) return;
        const { exportWithoutEditor } = await import("./exporter");
        for (const d of stale) {
            const outcome = await exportWithoutEditor(deps, d.file.path, d.source, () => stillStale(d));
            if (outcome.status === "failed") failed.add(key(d.file));
        }
    }

    /** One pass now (or the one already running). */
    function now(): Promise<void> {
        running ??= pass().catch((err) => console.warn("diagram PDF sweep failed", err)).finally(() => (running = null));
        return running;
    }

    /** One pass a moment from now (several calls in a row: one pass). */
    function soon(): void {
        clearTimeout(timer);
        timer = setTimeout(() => void now(), SETTLE_MS + Math.random() * JITTER_MS);
    }

    return { now, soon, stop: () => clearTimeout(timer) };
}

export type DiagramSweep = ReturnType<typeof createDiagramSweep>;
