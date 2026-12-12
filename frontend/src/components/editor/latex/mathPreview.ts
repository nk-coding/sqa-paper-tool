/**
 * KaTeX preview of the math under the mouse, with the project's own macros. Monaco's markdown
 * hover sanitises HTML (KaTeX's inline styles would be lost), so the preview is a content widget
 * of our own above the math span; it closes when the mouse leaves the span or the text changes.
 */
import type * as Monaco from "monaco-editor";

import type { ContributionArgs } from "@/components/editor/monaco/types";

import type { LatexDoc } from "./docs";
import { mathTex, renderMathInto } from "./katex";
import type { MathSpan } from "./structure";

const HOVER_MS = 350;

/** The innermost math span containing `offset` (display environments come before nested inline math). */
export function mathAt(math: MathSpan[], offset: number): MathSpan | null {
    return math.filter((m) => offset >= m.from && offset <= m.to).pop() ?? null;
}

export function mathPreviewContribution({ monaco, editor, model }: ContributionArgs, doc: LatexDoc): Monaco.IDisposable[] {
    const dom = document.createElement("div");
    dom.className = "lx-tip lx-tip-math";
    let shown: MathSpan | null = null;
    let pending: MathSpan | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let anchor: Monaco.IPosition = { lineNumber: 1, column: 1 };
    const widget: Monaco.editor.IContentWidget = {
        allowEditorOverflow: true,
        suppressMouseDown: true,
        getId: () => "sqa.latex.mathPreview",
        getDomNode: () => dom,
        getPosition: () => ({ position: anchor, preference: [monaco.editor.ContentWidgetPositionPreference.ABOVE, monaco.editor.ContentWidgetPositionPreference.BELOW] }),
    };
    const hide = () => {
        if (timer) clearTimeout(timer);
        timer = null;
        pending = null;
        if (shown) editor.removeContentWidget(widget);
        shown = null;
    };
    const show = (m: MathSpan) => {
        const slice = (from: number, to = model.getValueLength()) =>
            model.getValueInRange(monaco.Range.fromPositions(model.getPositionAt(from), model.getPositionAt(to)));
        const { tex, display } = mathTex({ sliceString: slice }, m);
        dom.replaceChildren();
        dom.classList.remove("lx-math-error");
        renderMathInto(dom, tex, display, doc.project.macros(), doc.project.macrosKey());
        anchor = model.getPositionAt(m.from);
        if (shown) editor.layoutContentWidget(widget);
        else editor.addContentWidget(widget);
        shown = m;
    };
    const same = (a: MathSpan | null, b: MathSpan | null) => !!a && !!b && a.from === b.from && a.to === b.to;
    const move = editor.onMouseMove((e) => {
        const pos = e.target.position;
        const over = e.target.type === monaco.editor.MouseTargetType.CONTENT_TEXT && pos ? mathAt(doc.structure.math, model.getOffsetAt(pos)) : null;
        if (same(over, shown) || same(over, pending)) return;
        hide();
        if (!over) return;
        pending = over;
        timer = setTimeout(() => show(over), HOVER_MS);
    });
    return [move, editor.onMouseLeave(hide), model.onDidChangeContent(hide), editor.onDidScrollChange(hide), { dispose: hide }];
}
