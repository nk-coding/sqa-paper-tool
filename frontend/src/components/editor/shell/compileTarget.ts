/**
 * Which root document *Compile* builds and this browser shows (docs/guide/writing-compile.md).
 *
 * By default a click on *Compile* takes the **open document**: the root document the open file is or
 * belongs to (`compileRoot` in latex/outline.ts); when there is none (an orphan file, no .tex open)
 * it stays with the document shown. Opening another file alone changes nothing on screen, so reading
 * around in the sources never swaps the PDF. A document picked in the Compile menu is **pinned**:
 * it is compiled whatever file is open, until *Open document* is picked again or the file is gone.
 */
import { computed, type Ref } from "vue";
import { compileTarget } from "@/lib/writing/prefs";

export interface CompileTargetOptions {
    /** The document shown (null: the project's main file); remembered per project. */
    chosen: Ref<string | null>;
    /** The document pinned in the Compile menu (null: follow the open file); remembered per project. */
    pinned: Ref<string | null>;
    mainPath: Ref<string>;
    /** Paths of the project's files (null: not loaded yet). */
    paths: Ref<readonly string[] | null>;
    /** The root document of the open file, null when it has none. */
    openDocument: () => Promise<string | null>;
}

export function useCompileTarget(o: CompileTargetOptions) {
    /** The pin in effect: none once its file was deleted or renamed. */
    const pinnedTarget = computed(() => {
        const path = o.pinned.value;
        return path && (!o.paths.value || o.paths.value.includes(path)) ? path : null;
    });
    /** The root document compiled last and shown: the PDF, SyncTeX, problems and word count follow it. */
    const target = computed(() => pinnedTarget.value ?? compileTarget(o.chosen.value, o.mainPath.value, o.paths.value));

    /** What a click on *Compile* builds now. */
    async function next(): Promise<string> {
        return pinnedTarget.value ?? (await o.openDocument()) ?? target.value;
    }

    /** Show `path` from now on (the main file is kept as null, so a changed main file is followed). */
    function show(path: string): void {
        o.chosen.value = path === o.mainPath.value ? null : path;
    }

    /** Pin a document, or (null) follow the open file again; the document shown stays until the next compile. */
    function pin(path: string | null): void {
        show(path ?? target.value);
        o.pinned.value = path;
    }

    return { target, pinnedTarget, next, show, pin };
}
