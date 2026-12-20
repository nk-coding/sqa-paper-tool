/**
 * Annotation layer of one open file (contract: docs/CONTRACTS-WRITING.md): comment and
 * claim highlights (fuzzy positions dashed), suggestions as tracked changes, a selection menu,
 * gutter markers, click-to-focus into the review margin and — while an annotation is being
 * re-attached — the selection reported as its new passage. Owner: M3.
 *
 * For the Monaco host (M1): `annotationContributions` for every editor
 * (`@/components/editor/monaco/types`), `<ReviewMargin :file-id>` beside the editor,
 * `<ReviewToggle />` in the editor top bar, `reviewMargin` (open state, per project) and
 * `countsFor` for badges.
 */
import type * as Monaco from "monaco-editor";
import type { ContributionArgs, EditorContribution } from "@/components/editor/monaco/types";
import { selectionContext } from "@/components/chat/context";
import { useChatDock } from "@/components/chat/useChatDock";
import { i18n } from "@/i18n";
import { entryPos, orderedEntries, stepEntry } from "@/lib/annotations/marginNav";
import { hoverMarkdown, REVIEW_COMMANDS } from "@/lib/annotations/review";
import { guestRights, rightsOf } from "@/lib/annotations/roles";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { toMonacoRange } from "./editor/decorations";
import { itemHovers, registerHoverCommands } from "./editor/hover";
import { annotationLayer } from "./editor/layer";
import { selectionMenu } from "./editor/menu";
import { relRange } from "./editor/rel";
import { ensureAnnotationStyles } from "./editor/theme";

export { countsFor, reviewMargin, type MarginCounts, type MarginFilter } from "@/lib/annotations/margin";
export { default as ReviewMargin } from "./ReviewMargin.vue";
export { default as ReviewToggle } from "./ReviewToggle.vue";
export { default as ClaimsOverview } from "./ClaimsOverview.vue";
export { default as ReferencesTab } from "./ReferencesTab.vue";

type Store = ReturnType<typeof useAnnotationsStore>;

/** The selected text as a draft/pick range of the file. */
function selectionRange({ model, file, ytext }: ContributionArgs, from: number, to: number) {
    return { range: relRange(ytext, file.id, from, to), quote: model.getValueInRange(toMonacoRange({ from, to }, (o) => model.getPositionAt(o))), path: file.path };
}

/** While re-attaching, every non-empty selection becomes the picked passage. */
function reattachPicker(args: ContributionArgs, store: Store): Monaco.IDisposable {
    return args.editor.onDidChangeCursorSelection((e) => {
        if (!store.reattaching || e.selection.isEmpty()) return;
        const from = args.model.getOffsetAt(e.selection.getStartPosition());
        const to = args.model.getOffsetAt(e.selection.getEndPosition());
        store.pick(selectionRange(args, from, to));
    });
}

let reviewCommands = false;

/** The hover links of claims (verify, reject, show the card) as Monaco commands, once per page. */
function registerReviewCommands(monaco: ContributionArgs["monaco"], store: Store): void {
    if (reviewCommands) return;
    reviewCommands = true;
    const review = (id: unknown, state: "verified" | "rejected") => {
        const seen = store.claims.find((c) => c.id === String(id))?.fingerprint;
        // 409 `moved`: the claim changed since the hover was drawn; the reload shows it as it is now.
        void store.api().claims.review(String(id), state, seen).catch(() => undefined).finally(() => store.reload("claims"));
    };
    monaco.editor.registerCommand(REVIEW_COMMANDS.verify, (_a, id) => review(id, "verified"));
    monaco.editor.registerCommand(REVIEW_COMMANDS.reject, (_a, id) => {
        review(id, "rejected");
        store.focusItem("claim", String(id), true);
    });
    monaco.editor.registerCommand(REVIEW_COMMANDS.open, (_a, id) => store.focusItem("claim", String(id), true));
}

/** Previous / next review item of the file (Alt+F9 / Shift+Alt+F9 as VS Code's comment threads; context menu). */
function marginNavActions({ monaco, editor, model, file }: ContributionArgs, store: Store): Monaco.IDisposable[] {
    const { KeyMod, KeyCode } = monaco;
    const t = i18n.global.t;
    const step = (d: 1 | -1) => {
        const e = stepEntry(orderedEntries(store, file.id), store.focus?.id ?? null, d);
        if (!e) return;
        store.focusItem(e.kind, e.key, true);
        editor.revealPositionInCenterIfOutsideViewport(model.getPositionAt(entryPos(store, e)));
    };
    return [
        editor.addAction({
            id: "sqa.review.next", label: t("annotations.margin.next"), keybindings: [KeyMod.Alt | KeyCode.F9],
            contextMenuGroupId: "navigation", contextMenuOrder: 1, run: () => step(1),
        }),
        editor.addAction({
            id: "sqa.review.prev", label: t("annotations.margin.prev"), keybindings: [KeyMod.Shift | KeyMod.Alt | KeyCode.F9],
            contextMenuGroupId: "navigation", contextMenuOrder: 2, run: () => step(-1),
        }),
    ];
}

/** Comment/claim highlights, tracked changes, selection menu and focus clicks for one editor. */
export const annotationContribution: EditorContribution = (args) => {
    ensureAnnotationStyles();
    const { ctx, editor, file, readOnly } = args;
    const store = useAnnotationsStore();
    const detach = store.attach(ctx);
    const t = i18n.global.t;
    const rights = () => {
        const r = guestRights(rightsOf(ctx.role.value), !!ctx.shareToken);
        // A generated file (read-only for everybody) takes comments and claims, not edits.
        const own = readOnly && file.generated ? { ...r, suggest: false, decide: false } : r;
        // The project chat is for members; share-link guests have none.
        return { ...own, ask: !ctx.shareToken };
    };
    registerReviewCommands(args.monaco, store);
    registerHoverCommands(args.monaco, store);
    // Only people verify: signed-in members from commenter up, never share-link guests.
    const canReview = () => rights().comment && !ctx.shareToken;
    const layer = annotationLayer(args, store, {
        canDecide: () => rights().decide,
        decide: (id, verdict) => void store.decide(id, verdict),
        hover: (ids) => {
            const claims = ids.map((id) => store.claims.find((c) => c.id === id)).filter((c) => !!c);
            if (!claims.length) return undefined;
            return { value: claims.map((c) => hoverMarkdown(c, t, canReview())).join("\n\n---\n\n"), isTrusted: true };
        },
        itemHover: itemHovers(store, rights),
    });
    const menu = selectionMenu(args.monaco, args.editor, {
        rights,
        label: (kind) => t(`annotations.menu.${kind}`),
        pick: (kind, from, to) => store.startDraft({ kind, ...selectionRange(args, from, to) }),
        ask: () => useChatDock().ask("", selectionContext(editor, file.path)),
        suspended: () => !!store.reattaching,
    });
    return [...layer, ...menu, ...marginNavActions(args, store), reattachPicker(args, store), { dispose: detach }];
};

/** Everything the annotations layer adds to an editor (M1 applies each per editor). */
export const annotationContributions: EditorContribution[] = [annotationContribution];
