/**
 * Hover cards on comment and suggestion highlights (claims have their own review hover, see
 * decorations.ts). While the review margin is closed, hovering a highlighted thread or pending
 * suggestion shows it as a Monaco markdown hover (lib/annotations/hoverCard.ts) — read it without
 * opening the margin; its links show it there, resolve, accept or reject. While the margin is
 * open the hover stays away (the card is right beside the text) and the card of the item under
 * the mouse is marked instead (`hoveredItem`; the PDF's item marks set it too, PdfPane.vue).
 */
import type * as Monaco from "monaco-editor";
import { ref } from "vue";
import type { ContributionArgs, MonacoApi } from "@/components/editor/monaco/types";
import { i18n } from "@/i18n";
import { formatShortDate } from "@/lib/format";
import { useAuthStore } from "@/stores/auth";
import { HOVER_COMMANDS, HOVER_TRUST, suggestionHoverMd, threadHoverMd, type HoverContext } from "@/lib/annotations/hoverCard";
import { reviewMargin } from "@/lib/annotations/margin";
import { pickAt, type Placed } from "@/lib/annotations/ranges";
import type { useAnnotationsStore } from "@/lib/annotations/store";
import { refOf, type LayerDecorations } from "./decorations";

type Store = ReturnType<typeof useAnnotationsStore>;

/** Hover of one placed thread or suggestion, if it has one now. */
export type ItemHover = (p: Placed) => Monaco.IMarkdownString | undefined;

/** The annotation under the mouse in an editor, or its mark in the PDF, while the review margin is open (its card is marked). */
export const hoveredItem = ref<string | null>(null);

/** The annotation under the caret of the focused editor while the review margin is open: its card is
 *  marked like a hovered one, without taking focus or moving anything (a plain click opens nothing). */
export const caretItem = ref<string | null>(null);

/** Give the range decorations of threads and suggestions their hover card (in place). */
export function withItemHovers(built: LayerDecorations, placed: readonly Placed[], hover?: ItemHover): LayerDecorations {
    if (!hover) return built;
    built.main.forEach((i, d) => {
        const p = i < 0 ? undefined : placed[i];
        if (!p || p.kind === "claim") return;
        const message = hover(p);
        if (message) built.decorations[d] = { ...built.decorations[d], options: { ...built.decorations[d].options, hoverMessage: message } };
    });
    return built;
}

export interface ItemHoverRights {
    comment: boolean;
    decide: boolean;
}

/** Texts, dates and the signed-in user of the cards, as they are now. */
export function hoverContext(): HoverContext {
    const g = i18n.global;
    const me = useAuthStore().me;
    return {
        t: (key, named, plural) => (plural === undefined ? g.t(key, named ?? {}) : g.t(key, named ?? {}, plural)),
        date: (iso) => formatShortDate(iso, g.locale.value),
        me: me ? { id: me.id, name: me.display_name || me.username } : null,
    };
}

/** The cards of the store's threads and suggestions; none while the review margin is open. */
export function itemHovers(store: Store, rights: () => ItemHoverRights, ctx: () => HoverContext = hoverContext): ItemHover {
    return (p) => {
        if (reviewMargin.open) return undefined;
        let value: string | undefined;
        if (p.kind === "thread") {
            const th = store.threads.find((x) => x.id === p.id);
            value = th && threadHoverMd(th, ctx(), rights().comment);
        } else if (p.kind === "suggestion") {
            const s = store.suggestions.find((x) => x.id === p.id);
            value = s && suggestionHoverMd(s, ctx(), rights().decide);
        }
        return value ? { value, isTrusted: HOVER_TRUST } : undefined;
    };
}

/** Track the item under the mouse for the margin (only while it is open). */
export function hoverTracker({ monaco, editor, model }: ContributionArgs, placed: () => readonly Placed[]): Monaco.IDisposable[] {
    const T = monaco.editor.MouseTargetType;
    const set = (id: string | null) => {
        if (hoveredItem.value !== id) hoveredItem.value = id;
    };
    return [
        editor.onMouseMove((e) => {
            const t = e.target;
            if (!reviewMargin.open || !t.position) return set(null);
            if (t.type !== T.CONTENT_TEXT) return set(refOf(t.element)?.id ?? null);
            set(pickAt(placed(), model.getOffsetAt(t.position))[0]?.id ?? refOf(t.element)?.id ?? null);
        }),
        editor.onMouseLeave(() => set(null)),
        { dispose: () => set(null) },
    ];
}

/** Track the item under the caret of this editor for the margin (only while it is open and the editor has focus). */
export function caretTracker({ editor, model }: ContributionArgs, placed: () => readonly Placed[]): Monaco.IDisposable[] {
    const set = (id: string | null) => {
        if (caretItem.value !== id) caretItem.value = id;
    };
    const update = () => {
        const at = editor.getPosition();
        if (!editor.hasTextFocus() || !reviewMargin.open || !at) return;
        set(pickAt(placed(), model.getOffsetAt(at))[0]?.id ?? null);
    };
    return [
        editor.onDidChangeCursorPosition(update),
        editor.onDidFocusEditorText(update),
        editor.onDidBlurEditorText(() => set(null)),
        { dispose: () => set(null) },
    ];
}

let registered = false;

/** The commands behind the cards' links, once per page. */
export function registerHoverCommands(monaco: MonacoApi, store: Store): void {
    if (registered) return;
    registered = true;
    const id = (v: unknown) => String(v);
    const resolve = (v: unknown) =>
        void store.api().threads.resolve(id(v)).then(() => store.reload("threads")).catch(() => undefined);
    monaco.editor.registerCommand(HOVER_COMMANDS.openThread, (_a, v) => store.focusItem("thread", id(v), true));
    monaco.editor.registerCommand(HOVER_COMMANDS.resolveThread, (_a, v) => resolve(v));
    monaco.editor.registerCommand(HOVER_COMMANDS.openSuggestion, (_a, v) => store.focusItem("suggestion", id(v), true));
    monaco.editor.registerCommand(HOVER_COMMANDS.accept, (_a, v) => void store.decide(id(v), "accept"));
    monaco.editor.registerCommand(HOVER_COMMANDS.reject, (_a, v) => void store.decide(id(v), "reject"));
}
