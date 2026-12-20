/**
 * Keeps one Monaco editor's annotation decorations in step with the shared store: places the
 * file's annotations from their Yjs sticky positions whenever the data changes and shortly
 * after edits (local or remote — both reach the model; Monaco moves the decorations
 * meanwhile), mirrors the focused item, reports live ranges back so panels reveal moved
 * text, and turns clicks on gutter dots, review marks and accept/reject buttons, and Ctrl/Cmd+clicks
 * on highlights, into store actions. A plain click in the text only places the caret: it never opens
 * the margin, and while the margin is open the card of the item under the caret is marked
 * (`caretItem`). Threads and suggestions get hover cards while the review margin is closed and mark
 * their card while it is open (hover.ts). Owner: M3.
 *
 * Nothing is placed before the file's text has synced (`args.synced`): the model starts empty,
 * every anchor would clamp to offset 0, and the arriving text — one insert — would stretch those
 * decorations over the whole file (a dot on every line, the card at the last line) until the next
 * re-read. Once synced, the sticky positions decode against the real text.
 */
import type * as Monaco from "monaco-editor";
import { effectScope, watch } from "vue";
import type { ContributionArgs } from "@/components/editor/monaco/types";
import { decodeRel } from "@/lib/collab/relpos";
import { reviewMargin } from "@/lib/annotations/margin";
import { pickAt, placementsFor, type Placed } from "@/lib/annotations/ranges";
import type { useAnnotationsStore } from "@/lib/annotations/store";
import { layerDecorations, refOf, type ClaimHover, type Decision } from "./decorations";
import { caretTracker, hoverTracker, withItemHovers, type ItemHover } from "./hover";

type Store = ReturnType<typeof useAnnotationsStore>;

export interface LayerHooks {
    canDecide(): boolean;
    decide(id: string, decision: Decision): void;
    /** Hover of claims (review state, evidence, verify/reject links). */
    hover?: ClaimHover;
    /** Hover cards of threads and suggestions (hover.ts). */
    itemHover?: ItemHover;
}

/** Quiet time after an edit before positions are re-read from the CRDT. */
const RESOLVE_DELAY_MS = 400;

/** Clicks on the layer (exported for its guard). */
export function clickHandler(args: ContributionArgs, store: Store, hooks: LayerHooks, placed: () => Placed[]) {
    const { monaco, editor, model } = args;
    const T = monaco.editor.MouseTargetType;
    return editor.onMouseDown((e) => {
        const t = e.target;
        if (!t.position || !e.event.leftButton) return;
        const ref = refOf(t.element);
        if (ref?.decision) return hooks.decide(ref.id, ref.decision);
        const list = placed();
        if (t.type === T.GUTTER_LINE_DECORATIONS || t.type === T.GUTTER_GLYPH_MARGIN) {
            const marked = ref ? list.find((p) => p.id === ref.id) : undefined;
            const hit = marked ?? list.find((p) => model.getPositionAt(p.from).lineNumber === t.position!.lineNumber);
            if (hit) store.focusItem(hit.kind, hit.id);
            return;
        }
        // A plain click in the text only places the caret (editing inside a highlight must not open
        // the margin); Ctrl/Cmd+click opens the item, as the gutter dot and the hover card's link do.
        if (t.type !== T.CONTENT_TEXT || !(e.event.ctrlKey || e.event.metaKey)) return;
        const injected = ref ? list.find((p) => p.id === ref.id && p.kind === "suggestion") : undefined;
        const hit = injected ?? pickAt(list, model.getOffsetAt(t.position))[0];
        if (hit) store.focusItem(hit.kind, hit.id);
    });
}

/** Re-place when the data changes, redraw when focus, role or the margin's state do; returns stop. */
function watchStore(args: ContributionArgs, store: Store, place: () => void, draw: () => void): () => void {
    const scope = effectScope(true);
    scope.run(() => {
        watch(() => [store.threads, store.claims, store.suggestions], () => queueMicrotask(place));
        watch(() => [store.focus, args.ctx.role.value, reviewMargin.open], () => queueMicrotask(draw));
    });
    return () => scope.stop();
}

export function annotationLayer(args: ContributionArgs, store: Store, hooks: LayerHooks): Monaco.IDisposable[] {
    const { monaco, editor, model, file, ytext } = args;
    const deco = editor.createDecorationsCollection();
    const k = { stickiness: monaco.editor.TrackedRangeStickiness.NeverGrowsWhenTypingAtEdges, noCursorStop: monaco.editor.InjectedTextCursorStops.None };
    let placed: Placed[] = [];
    let main: number[] = [];
    let timer: ReturnType<typeof setTimeout> | undefined;
    let alive = true;
    let synced = false;

    /** Positions and the text under them for the store (the Y.Text and the model share offsets). */
    const report = () => {
        const text = ytext.toString();
        store.setLive(file.id, placed, (from, to) => text.slice(from, to));
    };
    const draw = () => {
        const active = store.focus?.id ?? null;
        const built = withItemHovers(layerDecorations(placed, active, hooks.canDecide(), (o) => model.getPositionAt(o), k, hooks.hover), placed, hooks.itemHover);
        main = built.main;
        deco.set(built.decorations);
    };
    const place = () => {
        if (!alive || !synced || model.isDisposed()) return;
        const decode = (b64: string) => (ytext.doc ? decodeRel(ytext.doc, b64) : null);
        placed = placementsFor(file.id, store, decode, model.getValueLength());
        draw();
        report();
    };
    /** Read the ranges Monaco moved through an edit back into `placed`. */
    const follow = () => {
        if (!synced) return; // the initial text arriving: nothing placed yet
        const ranges = deco.getRanges();
        main.forEach((i, d) => {
            if (i < 0 || !ranges[d] || !placed[i]) return;
            placed[i] = { ...placed[i], from: model.getOffsetAt(ranges[d].getStartPosition()), to: model.getOffsetAt(ranges[d].getEndPosition()) };
        });
        report();
        clearTimeout(timer);
        timer = setTimeout(place, RESOLVE_DELAY_MS);
    };

    const unwatch = watchStore(args, store, place, () => alive && draw());
    args.synced.then(() => {
        synced = true;
        place();
    }, () => undefined);
    return [
        model.onDidChangeContent(follow),
        clickHandler(args, store, hooks, () => placed),
        ...hoverTracker(args, () => placed),
        ...caretTracker(args, () => placed),
        {
            dispose() {
                alive = false;
                clearTimeout(timer);
                unwatch();
                deco.clear();
                store.dropLive(file.id);
            },
        },
    ];
}
