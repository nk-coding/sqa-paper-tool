/**
 * What the chat dock can attach, live: the editor's file + selection while the manuscript is in
 * the main area, the open paper (+ the item it was opened at, `?item=`) in the related-work
 * reader. Owner: chat. Reads the Monaco editor through EDITOR_CTX (`getEditor()`), following its
 * selection; outside the shell both stay null.
 */
import { computed, inject, onBeforeUnmount, shallowRef, watch } from "vue";
import { useRoute } from "vue-router";
import type * as Monaco from "monaco-editor";
import { EDITOR_CTX } from "@/components/editor/context";
import { sectionById } from "@/components/layout/nav";
import { useProjectShell } from "@/components/layout/projectShell";
import type { ChatContext } from "@/lib/chatApi";
import { paperContext, selectionContext } from "./context";

/** A newly opened tab creates its editor a moment after `activeFileId` changes (and Monaco loads lazily). */
const LATE_EDITOR_MS = 250;
/** Until an editor is found, look again this often. */
const FIND_EDITOR_MS = 1000;

export function useDockContext() {
    const ctx = inject(EDITOR_CTX, null);
    const shell = useProjectShell();
    const route = useRoute();
    const snapshot = shallowRef<ChatContext | null>(null);
    let bound: Monaco.editor.IStandaloneCodeEditor | null = null;
    let subs: Monaco.IDisposable[] = [];
    let timer: ReturnType<typeof setTimeout> | undefined;

    function unbind(): void {
        subs.forEach((d) => d.dispose());
        subs = [];
        bound = null;
    }

    function bind(editor: Monaco.editor.IStandaloneCodeEditor | null): void {
        if (editor === bound) return;
        unbind();
        bound = editor;
        if (!editor) return;
        subs = [
            editor.onDidChangeCursorSelection(() => read()),
            editor.onDidChangeModel(() => read()),
            editor.onDidDispose(() => {
                unbind();
                snapshot.value = null;
            }),
        ];
    }

    function activePath(): string | null {
        const id = ctx?.activeFileId.value;
        return ctx?.files.value.find((f) => f.id === id)?.path ?? null;
    }

    function read(): void {
        snapshot.value = selectionContext(bound, activePath());
    }

    /** Pick up the active editor again (after a tab switch, or when the composer gets focus). */
    function refresh(): void {
        bind(ctx?.getEditor() ?? null);
        read();
    }

    watch(() => ctx?.activeFileId.value, () => {
        refresh();
        clearTimeout(timer);
        timer = setTimeout(refresh, LATE_EDITOR_MS);
    }, { immediate: true });
    const finder = setInterval(() => bound || refresh(), FIND_EDITOR_MS);
    onBeforeUnmount(() => {
        clearTimeout(timer);
        clearInterval(finder);
        unbind();
    });

    /** The manuscript is what the main area shows (no section with a view of its own). */
    const editorShown = computed(() => {
        const id = route.meta.section;
        return !!shell?.manuscript.value && (!id || !sectionById(id).view);
    });
    const editor = computed(() => (editorShown.value ? snapshot.value : null));
    const paper = computed(() => {
        if (!String(route.name ?? "").endsWith("-paper")) return null;
        const item = typeof route.query.item === "string" ? route.query.item : null;
        return paperContext(typeof route.params.paperId === "string" ? route.params.paperId : null, item);
    });

    return { editor, paper, refresh };
}
