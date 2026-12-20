/**
 * Bringing a place of the PDF into view reliably (docs/develop/architecture.md, "Long PDFs and margins"): the
 * source mark of the selected margin item or Verify sentence, and the evidence a citation points at.
 *
 * A goal is revealed in two steps that may repeat: it is located as well as the column knows it now
 * (a page not mounted yet has a box of a guessed size; a page's own size and its painted highlight
 * arrive later), scrolled to, and checked again after short delays and whenever the layout changes
 * (`layoutChanged`), until it settles. Only the reader's own wheel, drag, touch or scroll key stops
 * it, never the viewer's own scrolling; a goal asked for within `READER_GRACE_MS` of such input is
 * left alone (the reader is busy). Pure: the viewer supplies the geometry and the scrolling.
 */
import { markPlace, markScrollTarget, READER_GRACE_MS } from "./mark";

/** A place to bring into view: `key` changes when the reader asks for another place. */
export interface RevealGoal {
    key: string;
    /** The place in the scroller's content (px), or null while it cannot be located; `exact` once it
     *  is where it is drawn (not an estimate that may still move). */
    locate(): { top: number; bottom: number; exact?: boolean } | null;
}

export interface RevealHost {
    scrollTop(): number;
    viewHeight(): number;
    scrollTo(top: number, smooth: boolean): void;
    now(): number;
    later(fn: () => void, ms: number): void;
}

/** When a revealed goal is checked again (ms after it was asked for); after the last one it has settled. */
export const SETTLE_CHECKS_MS = [450, 900, 1600];

/** How far (px) a revealed goal may drift from where it was put before it is put there again. */
export const DRIFT_PX = 48;

/** When a page jump is aligned once more (ms), after the sizes of the pages above it arrived. */
export const JUMP_REALIGN_MS = 200;

/** A goal this close (px) to the viewport's edge counts as not shown yet. */
const EDGE_PX = 40;

/** Keys with which the reader scrolls the PDF (others, e.g. Verify's queue keys, do not count). */
const SCROLL_KEYS = new Set(["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End", " "]);
export const isScrollKey = (e: Pick<KeyboardEvent, "key">) => SCROLL_KEYS.has(e.key);

export function createReveal(host: RevealHost) {
    let shown: string | null = null;
    let active: RevealGoal | null = null;
    let readerAt = -Infinity;
    let revealedAt = 0;
    /** Where the active goal was put: its top's offset in the viewport (null: not placed yet). */
    let placed: number | null = null;

    /**
     * Scroll to the goal if it is not fully in view, or put it back where it was put if the layout moved
     * it; `place` puts it in its place (centred) even when it is in view already.
     */
    function apply(goal: RevealGoal, smooth: boolean, place = false) {
        const span = goal.locate();
        if (!span) return;
        const [at, h] = [host.scrollTop(), host.viewHeight()];
        const drifted = placed !== null && Math.abs(span.top - at - placed) > DRIFT_PX;
        // In view, but at an edge (a jump to its page put it at the bottom): shown properly instead.
        const edge = Math.min(EDGE_PX, h / 8);
        const seen = markScrollTarget({ top: span.top - edge, bottom: span.bottom + edge }, at, h) === null;
        const top = place || drifted || !seen ? markPlace(span, h) : null;
        if (top !== null && top !== at) host.scrollTo(top, smooth);
        placed = span.top - (top ?? at);
    }

    function check(goal: RevealGoal, last: boolean) {
        if (active !== goal) return;
        apply(goal, false);
        if (last) active = null;
    }

    return {
        /**
         * Reveal `goal` once per key, if `ready` (shown and loaded); a goal not ready is tried on the next
         * call. `smooth` false puts it there at once and centred, even if the page jump showed it at an
         * edge already (the first place a just-opened document shows: one position, not two).
         */
        request(goal: RevealGoal | null, ready: boolean, smooth = true) {
            if (!goal || goal.key === shown || !ready) return;
            shown = goal.key;
            if (host.now() - readerAt < READER_GRACE_MS) return;
            active = goal;
            revealedAt = host.now();
            placed = null;
            apply(goal, smooth, !smooth);
            SETTLE_CHECKS_MS.forEach((ms, i) => host.later(() => check(goal, i === SETTLE_CHECKS_MS.length - 1), ms));
        },
        /** Whether `goal` is located where it is drawn (an opening viewer waits for that, `place`). */
        exact: (goal: RevealGoal) => !!goal.locate()?.exact,
        /** Put `goal` in its place at once, centred (an opening viewer, once the goal is drawn). */
        place(goal: RevealGoal) {
            if (active !== goal) return;
            placed = null;
            apply(goal, false, true);
        },
        /** Page sizes or the zoom changed: an unsettled goal is located and scrolled to again. */
        layoutChanged() {
            if (active) apply(active, false);
        },
        /** The reader scrolled, dragged, touched or pressed a scroll key: their place from now on. */
        reader() {
            readerAt = host.now();
            active = null;
        },
        /** A new document (a rebuild): the revealed goal is checked again unless the reader moved since. */
        documentChanged() {
            if (revealedAt && readerAt < revealedAt) shown = null;
        },
        /** A goal is being settled (a page jump's own re-alignment must not undo it). */
        settling: () => active !== null,
        /**
         * A page jump was just scrolled to: `realign` puts it there again after JUMP_REALIGN_MS (pages
         * above it may have changed size meanwhile), unless a goal is being settled (it knows better)
         * or the reader scrolled since (their place wins: a reader scrolling right after a document
         * opened was thrown back to page 1).
         */
        jumped(realign: () => void) {
            const at = host.now();
            host.later(() => {
                if (active === null && readerAt < at) realign();
            }, JUMP_REALIGN_MS);
        },
    };
}
