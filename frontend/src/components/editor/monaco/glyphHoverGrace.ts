/**
 * Glyph-margin hovers (a claim's review mark, the "Show in PDF" button) that can be reached with the
 * mouse. Monaco hides a glyph hover on the first mouse move that is neither on its glyph nor more than
 * 3 px inside the card, so the way from the mark to the card (its 3 px rim, or the line numbers, which
 * Monaco treats as a new hover target) closed it before the mouse arrived. Text hovers have a grace
 * period (`hover.hidingDelay`, 300 ms); this gives the glyph hover the same: a hide waits that long and
 * is dropped when the mouse is on the card by then or back on a glyph that shows it; scrolling still
 * hides it at once. Line numbers are
 * not a hover target of their own (the editor puts no hover on them).
 *
 * It wraps two methods of Monaco's glyph hover controller (`editor.contrib.marginHover`), internals of
 * monaco-editor 0.58: when they are not there, nothing is wrapped and Monaco's behaviour stays.
 */
import type * as Monaco from "monaco-editor";

export const GLYPH_HOVER_CONTROLLER = "editor.contrib.marginHover";
export const GLYPH_HOVER_GRACE_MS = 300;
const LINE_NUMBERS = 3; // MouseTargetType.GUTTER_LINE_NUMBERS

interface GlyphHoverController {
    hideGlyphHover: () => void;
    _tryShowHoverWidget: (e: Monaco.editor.IEditorMouseEvent) => boolean;
    _glyphWidget?: { getDomNode(): HTMLElement };
}

function isController(c: unknown): c is GlyphHoverController {
    const o = c as Partial<GlyphHoverController> | null;
    return !!o && typeof o.hideGlyphHover === "function" && typeof o._tryShowHoverWidget === "function";
}

export function glyphHoverGrace(
    editor: Pick<Monaco.editor.ICodeEditor, "getContribution" | "onDidScrollChange">, delay = GLYPH_HOVER_GRACE_MS,
): Monaco.IDisposable {
    const ctl = editor.getContribution(GLYPH_HOVER_CONTROLLER) as unknown;
    if (!isController(ctl)) return { dispose: () => undefined };
    const hide = ctl.hideGlyphHover;
    const tryShow = ctl._tryShowHoverWidget;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const cancel = () => (clearTimeout(timer), (timer = undefined));
    const onCard = () => !!ctl._glyphWidget?.getDomNode().matches(":hover");

    ctl.hideGlyphHover = function () {
        cancel();
        timer = setTimeout(() => {
            timer = undefined;
            if (!onCard()) hide.call(ctl);
        }, delay);
    };
    ctl._tryShowHoverWidget = function (e) {
        if (e.target.type === LINE_NUMBERS) return false;
        const shows = tryShow.call(ctl, e);
        if (shows) cancel();
        return shows;
    };
    // Scrolling moves the text away from the card: that still hides it at once.
    const scrolled = editor.onDidScrollChange(() => (cancel(), hide.call(ctl)));
    return {
        dispose: () => {
            cancel();
            scrolled.dispose();
            ctl.hideGlyphHover = hide;
            ctl._tryShowHoverWidget = tryShow;
        },
    };
}
