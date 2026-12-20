/**
 * Opening files at positions, forward and inverse search (docs/develop/navigation-history.md, "Revealing
 * a place"). Every reveal is a jump in the navigation history (stores/navHistory.ts): the place left
 * and the place reached become entries.
 *
 * A reveal asked for before its editor can show it waits instead of getting lost (a cold start from
 * Verify, Related work or the chat): for the file list, for the editor area (a section with a view of
 * its own gives way to Files, `showEditorArea`), for the file's editor to be created and its text
 * synced, and for the editor to be laid out on screen (a hidden editor computes "centre" in a box of
 * height 0 and focuses nothing). With `pdf`, the PDF then follows the passage (forward search).
 */
import { shallowRef, watch, type Ref } from "vue";
import type { OpenOptions, Reveal } from "@/components/editor/context";
import type { EditorLayout } from "@/lib/writing/prefs";
import { findByPath } from "@/lib/writing/tree";
import type { EditorFile } from "@/lib/writing/types";
import { useNavHistory } from "@/stores/navHistory";
import type { PdfWindowEditor } from "../pdf/pdfWindowEditor";
import type { EditorRegistry } from "./registry";
import { applyReveal, revealFromPdfText, revealRange, whenLaidOut } from "./reveal";
import type { SourceHandle, PdfRequest } from "./session";
import type { Tabs } from "./tabs";

/** How long a reveal waits for the project's file list before it gives up (ms). */
export const FILES_WAIT_MS = 15_000;

/** The file list once it has arrived (non-empty), or as it is after `FILES_WAIT_MS`. */
function filesKnown(files: Ref<EditorFile[]>): Promise<EditorFile[]> {
    if (files.value.length) return Promise.resolve(files.value);
    return new Promise((resolve) => {
        const done = () => (stop(), window.clearTimeout(timer), resolve(files.value));
        const timer = window.setTimeout(done, FILES_WAIT_MS);
        const stop = watch(files, (list) => list.length && done());
    });
}

export interface NavigationDeps {
    files: Ref<EditorFile[]>;
    tabs: Pick<Tabs, "open">;
    registry: Pick<EditorRegistry, "waitFor">;
    layout: Ref<EditorLayout>;
    pdfWindow: Pick<PdfWindowEditor, "detached" | "focusWindow">;
    /** Bring the editor into the main area (a section with a view of its own covers it). */
    showEditorArea(): Promise<void>;
}

export function useNavigation(deps: NavigationDeps) {
    const { files, tabs, registry, layout, pdfWindow } = deps;
    const pdfRequest = shallowRef<PdfRequest | null>(null);
    let nonce = 0;

    /** Open a file's tab (the *PDF* layout turns into *Both*, unless `keepLayout`) and reveal a place in it. */
    async function showFile(fileId: string, reveal?: Reveal, keepLayout = false, opts: OpenOptions = {}): Promise<void> {
        const file = (await filesKnown(files)).find((f) => f.id === fileId);
        if (!file || file.kind === "folder") return;
        await deps.showEditorArea();
        tabs.open(fileId);
        if (layout.value === "pdf" && !keepLayout) layout.value = "both";
        if (!reveal || file.kind !== "text") return;
        const ed = await registry.waitFor(fileId);
        await ed.synced;
        await whenLaidOut(ed.editor);
        applyReveal(ed.editor, reveal, !opts.keepFocus);
        const model = ed.editor.getModel();
        if (opts.pdf && model) followInPdf(file.path, model.getPositionAt(revealRange(model, reveal).from).lineNumber);
    }

    function openFile(fileId: string, reveal?: Reveal, opts?: OpenOptions): void {
        if (reveal) void useNavHistory().jump(() => showFile(fileId, reveal, false, opts));
        else void showFile(fileId);
    }

    function openPath(path: string, reveal?: Reveal, opts?: OpenOptions): void {
        void filesKnown(files).then((list) => {
            const file = findByPath(list, path);
            if (file) openFile(file.id, reveal, opts);
        });
    }

    /** Inverse search: open the file at the line, the column refined by the clicked text. */
    async function revealFromPdf(path: string, line: number, before: string, after: string): Promise<void> {
        const file = findByPath(files.value, path);
        if (!file) return;
        await useNavHistory().jump(async () => {
            await showFile(file.id);
            const ed = await registry.waitFor(file.id);
            await ed.synced;
            await whenLaidOut(ed.editor);
            const model = ed.editor.getModel();
            if (model) applyReveal(ed.editor, revealFromPdfText(model, line, before, after));
        });
    }

    /**
     * Open a text file's editor and hand out its synced text. `background`: the layout stays (in *PDF*
     * the editor opens in the collapsed source pane, for a draft the rail beside the PDF completes).
     * `show` puts the cursor at `from` and scrolls `from`..`to` into view without selecting it.
     */
    async function openSource(path: string, opts: { background?: boolean } = {}): Promise<SourceHandle | null> {
        const file = findByPath(files.value, path);
        if (!file || file.kind !== "text") return null;
        const load = async (): Promise<SourceHandle | null> => {
            await showFile(file.id, undefined, opts.background);
            const ed = await registry.waitFor(file.id);
            await ed.synced;
            const model = ed.editor.getModel();
            if (!model) return null;
            const show = (from: number, to: number) => {
                const a = model.getPositionAt(from);
                const b = model.getPositionAt(to);
                ed.editor.setPosition(a);
                ed.editor.revealRangeInCenterIfOutsideViewport({
                    startLineNumber: a.lineNumber, startColumn: a.column, endLineNumber: b.lineNumber, endColumn: b.column,
                });
            };
            return { file, text: model.getValue(), ytext: ed.ytext, show };
        };
        // The history stops waiting for a slow jump; the caller still gets the file once it is there.
        let work: Promise<SourceHandle | null> = Promise.resolve(null);
        await useNavHistory().jump(() => (work = load()));
        return work;
    }

    /** The PDF follows a revealed passage: quietly (the layout and the history stay as they are). */
    function followInPdf(path: string, line: number): void {
        pdfRequest.value = { path, line, nonce: ++nonce };
    }

    /** Forward search; with the PDF in its own window that window shows it (the layout stays). */
    function revealInPdf(path: string, line: number, column?: number): void {
        if (pdfWindow.detached.value) pdfWindow.focusWindow();
        else if (layout.value === "source") layout.value = "both";
        useNavHistory().recordJump(); // the PDF page the search lands on is the new entry
        pdfRequest.value = { path, line, column, nonce: ++nonce };
    }

    return { pdfRequest, showFile, openFile, openPath, revealFromPdf, revealInPdf, openSource };
}
