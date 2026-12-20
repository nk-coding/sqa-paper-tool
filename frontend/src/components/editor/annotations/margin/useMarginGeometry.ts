/**
 * Ties the review margin to the Monaco editor of its file: finds the editor (files open late,
 * tabs are re-created), reads line tops in document pixels (`getTopForPosition`), follows the
 * editor's scroll (`offset` = where the document top is, relative to the margin body) and
 * re-measures after geometry changes (`tick`: content, layout, decorations, options).
 * Everything is coalesced into one frame. Owner: M3.
 */
import { onBeforeUnmount, onMounted, ref, shallowRef, watch, type Ref } from "vue";
import type * as Monaco from "monaco-editor";
import type { EditorContext } from "@/components/editor/context";

const FIND_EDITOR_MS = 300;
type Editor = Monaco.editor.IStandaloneCodeEditor;

const usable = (e: Editor | null): e is Editor => !!e && !!e.getModel() && !!e.getDomNode()?.isConnected;

export function useMarginGeometry(ctx: EditorContext, fileId: Ref<string | null>, body: Ref<HTMLElement | null>) {
    const editor = shallowRef<Editor | null>(null);
    const tick = ref(0);
    const offset = ref(0);
    /** The editor is scrolled to its end: wheel deltas then move the margin itself. */
    const atEnd = ref(false);
    /** Visible height of the margin body. */
    const height = ref(0);
    let unbind: (() => void) | null = null;
    let frame = 0;
    let relayout = false;

    function measure() {
        const e = editor.value;
        const b = body.value;
        if (!usable(e) || !b) return;
        const top = e.getDomNode()!.getBoundingClientRect().top;
        offset.value = top - e.getScrollTop() - b.getBoundingClientRect().top;
        height.value = b.clientHeight;
        atEnd.value = e.getScrollTop() >= e.getScrollHeight() - e.getLayoutInfo().height - 1;
    }

    function schedule(geometry = false) {
        relayout ||= geometry;
        if (frame) return;
        frame = requestAnimationFrame(() => {
            frame = 0;
            if (relayout) tick.value++;
            relayout = false;
            measure();
        });
    }

    function bindEditor() {
        const id = fileId.value;
        const e = id ? ctx.getEditor(id) : null;
        if (e === editor.value && (!e || usable(e))) return;
        unbind?.();
        unbind = null;
        editor.value = usable(e) ? e : null;
        if (!editor.value) return;
        const relayoutSoon = () => schedule(true);
        const subs = [
            editor.value.onDidScrollChange(() => schedule()),
            editor.value.onDidLayoutChange(relayoutSoon),
            editor.value.onDidChangeModelContent(relayoutSoon),
            editor.value.onDidChangeModelDecorations(relayoutSoon),
            editor.value.onDidChangeConfiguration(relayoutSoon),
            editor.value.onDidChangeModel(relayoutSoon),
        ];
        unbind = () => subs.forEach((s) => s.dispose());
        schedule(true);
    }

    /** Top of the (wrapped) line holding `pos`, in document pixels (null without an editor). */
    function lineTop(pos: number): number | null {
        const e = editor.value;
        const model = e?.getModel();
        if (!e || !model) return null;
        const p = model.getPositionAt(Math.max(0, Math.min(pos, model.getValueLength())));
        return e.getTopForPosition(p.lineNumber, p.column);
    }

    function scrollTo(pos: number) {
        const e = editor.value;
        const model = e?.getModel();
        if (!e || !model) return;
        e.revealPositionInCenterIfOutsideViewport(model.getPositionAt(Math.max(0, Math.min(pos, model.getValueLength()))));
    }

    /** Scroll the editor by `dy` pixels (wheel over the margin). */
    function scrollBy(dy: number) {
        const e = editor.value;
        if (e) e.setScrollTop(e.getScrollTop() + dy);
    }

    /** Height of the editor's viewport (page-wise wheel deltas). */
    const pageHeight = () => editor.value?.getLayoutInfo().height ?? 0;

    let poll: ReturnType<typeof setInterval> | undefined;
    let resize: ResizeObserver | null = null;
    onMounted(() => {
        bindEditor();
        poll = setInterval(bindEditor, FIND_EDITOR_MS);
        resize = new ResizeObserver(() => schedule(true));
        watch(body, (b, old) => {
            if (old) resize?.unobserve(old);
            if (b) resize?.observe(b);
            schedule(true);
        }, { immediate: true });
    });
    watch(fileId, bindEditor);
    onBeforeUnmount(() => {
        clearInterval(poll);
        resize?.disconnect();
        cancelAnimationFrame(frame);
        unbind?.();
    });

    return { editor, tick, offset, atEnd, height, lineTop, scrollTo, scrollBy, pageHeight, schedule };
}
