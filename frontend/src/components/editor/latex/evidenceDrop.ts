/**
 * Drop target for paper items dragged out of the literature (`@/lib/evidenceDrag`): while such a
 * drag is over a .tex editor a caret marks the drop place; the drop cites the paper there and links
 * the claim (`evidenceCite.ts`), Alt+drop inserts a quotation. A source span links the sentence at
 * the drop place as a claim, inserting nothing. Editors of the project only — viewers,
 * commenters, share-link guests, generated files and drags from another project are refused.
 * Capture-phase listeners keep Monaco from inserting the drag's plain text itself.
 */
import type * as Monaco from "monaco-editor";

import type { ContributionArgs } from "@/components/editor/monaco/types";
import { i18n } from "@/i18n";
import { errorText } from "@/lib/api";
import { hasEvidenceDrag, isSourceDrag, readEvidenceDrag, type EvidenceDrag } from "@/lib/evidenceDrag";
import { parseSourceAddress } from "@/lib/sources/address";

import { citeDropped, linkSourceDropped, type CiteHost, type CiteOutcome } from "./evidenceCite";
import { statusWidget } from "./figures";

const t = (key: string, named: Record<string, unknown> = {}) => i18n.global.t(`latex.evidence.${key}`, named);
const STICKS_BEFORE = 3; // Monaco TrackedRangeStickiness.GrowsOnlyWhenTypingAfter: text typed at the place goes after it

const canDrop = (args: ContributionArgs) =>
    args.ctx.canEdit.value && !args.ctx.shareToken && !args.readOnly && !args.file.generated && !args.editor.getRawOptions().readOnly;

function collapsed(p: Monaco.IPosition): Monaco.IRange {
    return { startLineNumber: p.lineNumber, startColumn: p.column, endLineNumber: p.lineNumber, endColumn: p.column };
}

function outcomeText(o: CiteOutcome): string {
    const what = o.quoted ? "quoted" : "cited";
    return t(`${what}.${o.claim}`, { cite: `\\cite{${o.key}}` });
}

/**
 * The drop place as a thin bar in Monaco's widget layer. Not a decoration: that re-renders the line
 * under the pointer, and the browser then delivers the drop to the replaced (detached) node.
 */
function dropCaret(editor: Monaco.editor.IStandaloneCodeEditor) {
    const dom = document.createElement("div");
    dom.className = "lx-drop-caret";
    let at: Monaco.IPosition | null = null;
    let shown = false;
    const widget: Monaco.editor.IContentWidget = {
        getId: () => "sqa.latex.evidenceDropCaret",
        getDomNode: () => dom,
        getPosition: () => (at ? { position: at, preference: [0 /* ContentWidgetPositionPreference.EXACT */] } : null),
    };
    return {
        show(next: Monaco.IPosition | null) {
            if (next?.lineNumber === at?.lineNumber && next?.column === at?.column) return;
            at = next;
            if (at && !shown) editor.addContentWidget(widget);
            else if (!at && shown) editor.removeContentWidget(widget);
            else if (at) editor.layoutContentWidget(widget);
            shown = !!at;
        },
    };
}

/** Drop caret, drop handling and the status line for one LaTeX editor. */
export function evidenceDropContribution(args: ContributionArgs): Monaco.IDisposable[] {
    const { editor, model, ctx, file, ytext } = args;
    const node = editor.getContainerDomNode();
    const caret = dropCaret(editor);
    const showCaret = caret.show;
    const status = statusWidget(editor, "sqa.latex.evidenceStatus");
    const host: CiteHost = { editor, model, ctx, file, ytext };
    const target = (e: DragEvent) => editor.getTargetAtClientPoint(e.clientX, e.clientY)?.position ?? null;

    const onOver = (e: DragEvent) => {
        if (!hasEvidenceDrag(e.dataTransfer)) return;
        e.stopPropagation(); // not Monaco's own text drop
        const at = canDrop(args) ? target(e) : null;
        if (!at) return; // not cancelled: the browser shows "no drop"
        e.preventDefault();
        e.dataTransfer!.dropEffect = "copy";
        showCaret(at);
    };
    const onLeave = (e: DragEvent) => {
        if (!node.contains(e.relatedTarget as Node | null)) showCaret(null);
    };
    const onDrop = (e: DragEvent) => {
        if (!hasEvidenceDrag(e.dataTransfer)) return;
        e.preventDefault();
        e.stopPropagation();
        showCaret(null);
        const d = readEvidenceDrag(e.dataTransfer);
        const at = target(e);
        if (!d || !at || !canDrop(args) || d.projectId !== ctx.projectId) {
            status.show(t("otherProject"), true, 4000);
            return;
        }
        if (isSourceDrag(d)) void linkSource(d.address, at);
        else void cite(d, at, e.altKey);
    };
    async function linkSource(address: string, at: Monaco.IPosition) {
        const name = parseSourceAddress(address)?.target ?? address;
        status.show(t("citing"));
        try {
            const outcome = await linkSourceDropped(host, address, model.getOffsetAt(at));
            status.show(t(`source.${outcome}`, { name }), outcome === "none", 4000);
        } catch (err) {
            status.show(t("failed", { detail: errorText(err) }), true, 6000);
        }
    }
    async function cite(d: EvidenceDrag, at: Monaco.IPosition, quote: boolean) {
        const marker = editor.createDecorationsCollection([{ range: collapsed(at), options: { stickiness: STICKS_BEFORE } }]);
        status.show(t("citing"));
        try {
            status.show(outcomeText(await citeDropped(host, d, marker, quote)), false, 4000);
        } catch (err) {
            status.show(t("failed", { detail: errorText(err) }), true, 6000);
        } finally {
            marker.clear();
        }
    }

    node.addEventListener("dragover", onOver, true);
    node.addEventListener("dragleave", onLeave, true);
    node.addEventListener("drop", onDrop, true);
    return [{
        dispose() {
            node.removeEventListener("dragover", onOver, true);
            node.removeEventListener("dragleave", onLeave, true);
            node.removeEventListener("drop", onDrop, true);
            showCaret(null);
            status.dispose();
        },
    }];
}
