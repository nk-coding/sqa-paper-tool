/**
 * A build's exact PDF positions (`GET …/builds/{n}/positions`, backend builds/positions.py): where every
 * anchored passage (by anchor id) and every source line's text starts and ends, recorded by the
 * server's position build. Fetched once per URL and kept until the `positions` project
 * event says a position build finished (`positionsChanged`): a pending answer is then final, and a final
 * one may know the comments made since (the server refreshes a reused build), so the next mark asks again. Errors give null (the marks fall back quietly).
 */
import { ref } from "vue";

/** A point in PDF points from the page's top-left: `y` is the baseline, `h` the line height there. */
export interface PdfPos {
    page: number;
    x: number;
    y: number;
    h: number;
}

export interface SentencePos {
    path: string;
    line: number;
    /** 0-based UTF-16 column of the source point (the editor's columns - 1). */
    col: number;
    side: "start" | "end";
    /** The start or end of the line's text (not a sentence boundary inside it). */
    edge: boolean;
    pos: PdfPos;
}

export interface BuildPositions {
    status: "ready" | "pending" | "unavailable";
    reason?: string;
    items: Record<string, { start: PdfPos; end: PdfPos }>;
    sentences: SentencePos[];
}

const cache = new Map<string, Promise<BuildPositions | null>>();
/** The URLs whose answer arrived (one still on its way is newer than the event). */
const arrived = new Set<string>();
const KEEP = 6;

/** Bumped whenever a position build finished: marks that follow it look again. */
export const positionsEpoch = ref(0);

async function fetchPositions(url: string): Promise<BuildPositions | null> {
    const res = await fetch(url, { credentials: "include", cache: "no-cache" });
    if (!res.ok) return null;
    const body = (await res.json()) as BuildPositions;
    return body && typeof body.status === "string" ? body : null;
}

function forget(url: string): void {
    cache.delete(url);
    arrived.delete(url);
}

export function loadPositions(url: string): Promise<BuildPositions | null> {
    let p = cache.get(url);
    if (!p) {
        const mine = fetchPositions(url).catch(() => null);
        p = mine;
        cache.set(url, mine);
        void mine.then((v) => {
            if (cache.get(url) !== mine) return;
            if (v === null) forget(url); // a failed fetch is tried again next time
            else arrived.add(url);
        });
        while (cache.size > KEEP) forget(cache.keys().next().value as string);
    }
    return p;
}

/** A position build finished (project event `positions`): forget the answers, recompute marks. */
export function positionsChanged(): void {
    for (const url of [...arrived]) forget(url);
    positionsEpoch.value++;
}

/** Lookup of a positions answer: by anchor id, by exact source point, by line edge. */
export interface PositionIndex {
    item(anchorId: string): { start: PdfPos; end: PdfPos } | null;
    at(path: string, line: number, col: number, side: "start" | "end"): PdfPos | null;
    lineEdge(path: string, line: number, side: "start" | "end"): PdfPos | null;
}

const indexes = new WeakMap<BuildPositions, PositionIndex>();

export function positionIndex(p: BuildPositions): PositionIndex {
    let idx = indexes.get(p);
    if (idx) return idx;
    const points = new Map<string, PdfPos>();
    const edges = new Map<string, PdfPos>();
    for (const s of p.sentences) {
        points.set(`${s.path}\n${s.line}\n${s.col}\n${s.side}`, s.pos);
        if (s.edge) edges.set(`${s.path}\n${s.line}\n${s.side}`, s.pos);
    }
    idx = {
        item: (id) => p.items[id] ?? null,
        at: (path, line, col, side) => points.get(`${path}\n${line}\n${col}\n${side}`) ?? null,
        lineEdge: (path, line, side) => edges.get(`${path}\n${line}\n${side}`) ?? null,
    };
    indexes.set(p, idx);
    return idx;
}
