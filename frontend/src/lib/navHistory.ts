/**
 * VS Code-style navigation history of a project (docs/develop/navigation-history.md): a list of
 * locations with a cursor into it. Pure state; the pinia store (stores/navHistory.ts) feeds it the
 * user's location, the shell (components/layout/useNavHistoryBinding.ts) restores entries.
 *
 * - `auto`: the location changed (route, tab, cursor, PDF page). Within the same page and file and
 *   at most {@link NAV_LINES} lines away it updates the current entry; otherwise it becomes a new one.
 * - `jump`: a deliberate jump (go to a cite/label, forward/inverse search, a search hit, a problem,
 *   a margin item, Verify's "open in editor"): a new entry unless it lands on the same line and page.
 * - `track`: typing, remote edits, PDF scrolling: updates the current entry when it is the same
 *   page and file, never adds one.
 * - `replace`: `router.replace` — the current entry becomes the new location.
 *
 * A new entry after going back drops the forward tail; the list keeps the last {@link NAV_CAP}.
 */

/** The editor's place: the active file and its cursor (1-based line and column). */
export interface NavFile {
    id: string;
    path: string;
    line: number;
    column: number;
}

export interface NavLocation {
    /** The page: {@link EDITOR_KEY} for the manuscript area, else the route path + query. */
    key: string;
    /** Route path + query inside the project (dialog keys left out). */
    path: string;
    query: Record<string, string>;
    /** In the manuscript area: the active file and its cursor. */
    file?: NavFile;
    /** In the manuscript area with the PDF shown: its page. */
    page?: number;
    /** The main view's own state, beyond its route (Verify: the queue's scroll), see `provideView`. */
    view?: Record<string, number>;
}

export type RecordMode = "auto" | "jump" | "track" | "replace";

export interface NavState {
    entries: NavLocation[];
    /** The entry the user is at (-1 while empty). */
    index: number;
    /** Until then (ms), the next `auto` record counts as a jump (set by `recordJump`). */
    jumpUntil: number;
}

/** The manuscript area (files, search, history, share panels around the editor) is one page. */
export const EDITOR_KEY = "editor";
/** Entries kept per project. */
export const NAV_CAP = 50;
/** A cursor move of more than this many lines is a new entry (VS Code's threshold). */
export const NAV_LINES = 10;
/** How long a `recordJump` waits for the jump to arrive. */
export const NAV_JUMP_MS = 1500;

export function emptyNav(): NavState {
    return { entries: [], index: -1, jumpUntil: 0 };
}

/** Same page and file (the cursor may differ); an entry of the page without a file yet takes the file. */
export function sameFamily(cur: NavLocation, loc: NavLocation): boolean {
    return cur.key === loc.key && (cur.file?.id === loc.file?.id || !cur.file);
}

/** The same place: same page, file, line and PDF page. */
export function samePlace(cur: NavLocation, loc: NavLocation): boolean {
    return sameFamily(cur, loc) && (!cur.file || cur.file.line === loc.file?.line) && (cur.page ?? 0) === (loc.page ?? 0);
}

/** Close enough to be one entry: same page and file, at most {@link NAV_LINES} lines apart. */
export function nearPlace(cur: NavLocation, loc: NavLocation): boolean {
    return sameFamily(cur, loc) && (!cur.file || Math.abs(cur.file.line - (loc.file?.line ?? 0)) <= NAV_LINES);
}

function push(s: NavState, loc: NavLocation): void {
    s.entries.splice(s.index + 1);
    s.entries.push(loc);
    if (s.entries.length > NAV_CAP) s.entries.splice(0, s.entries.length - NAV_CAP);
    s.index = s.entries.length - 1;
}

/** Whether `loc` updates the current entry `cur` instead of becoming a new one. */
function mergesInto(cur: NavLocation, loc: NavLocation, mode: RecordMode): boolean {
    if (mode === "replace") return true;
    return mode === "jump" ? samePlace(cur, loc) : nearPlace(cur, loc);
}

/** The user is at `loc` now (see the modes above). */
export function recordAt(s: NavState, loc: NavLocation, mode: RecordMode, now: number): void {
    const cur = s.entries[s.index];
    if (mode === "auto" && now < s.jumpUntil) mode = "jump";
    if (!cur) return push(s, loc);
    if (mode === "track") {
        if (sameFamily(cur, loc)) s.entries[s.index] = loc;
        return;
    }
    if (mergesInto(cur, loc, mode)) {
        s.entries[s.index] = loc;
        return;
    }
    s.jumpUntil = 0;
    push(s, loc);
}

/**
 * The browser's own back/forward arrived at `loc`: move to the nearest entry of that page in that
 * direction (the editor's in-page entries have no browser entries of their own); without one it is
 * a new location.
 */
export function followBrowser(s: NavState, loc: NavLocation, direction: "back" | "forward", now: number): void {
    const step = direction === "back" ? -1 : 1;
    for (let i = s.index + step; i >= 0 && i < s.entries.length; i += step) {
        if (s.entries[i].key !== loc.key) continue;
        s.index = i;
        s.entries[i] = loc;
        return;
    }
    recordAt(s, loc, "auto", now);
}

/** The index `delta` steps away, or null at either end. */
export function stepTarget(s: NavState, delta: number): number | null {
    const i = s.index + delta;
    return i >= 0 && i < s.entries.length ? i : null;
}
