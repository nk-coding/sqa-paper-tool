/**
 * Verifying claims (docs/guide/verifying-claims.md): how a claim's review state and the checker's
 * verdict look, and the pure logic of the Verify mode (marker state, progress, keyboard). Colour is
 * never the only signal: every state has its own icon (shape) and label.
 */
import type { CheckVerdict, Claim, ReviewStatus, QueueFilter, VerifyItem, VerifyQueue } from "./types";
import { evidenceSpan, evidenceTitle } from "@/lib/sources/evidence";

/** What a claim's marker shows: the people's state, or — while unverified — that the checker disagrees. */
export type MarkerState = ReviewStatus | "disagrees";
export const MARKER_STATES: MarkerState[] = ["unverified", "verified", "rejected", "changed", "orphaned", "disagrees"];

/** Lucide outline icon paths (24 × 24), shared by the Vue pills and the Monaco gutter marks. */
export const ICON_PATHS: Record<MarkerState, string> = {
    unverified: '<circle cx="12" cy="12" r="9"/>',
    verified: '<circle cx="12" cy="12" r="9"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
    rejected: '<circle cx="12" cy="12" r="9"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>',
    changed: '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
    orphaned: '<path d="m11 6 1.5-1.5a5 5 0 0 1 8.415 3.51A5 5 0 0 1 19.5 11.5L18 13"/><path d="m13 18-1.5 1.5a5 5 0 0 1-8.415-3.51A5 5 0 0 1 4.5 12.5L6 11"/><path d="M17 20v2"/><path d="M2 7h2"/><path d="M20 17h2"/><path d="M7 2v2"/>',
    disagrees: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
};

interface Look {
    pill: string;
    text: string;
    cssVar: string;
}

const MARKER_LOOK: Record<MarkerState, Look> = {
    unverified: { pill: "bg-muted text-muted-foreground", text: "text-muted-foreground", cssVar: "var(--muted-foreground)" },
    verified: { pill: "bg-house-in/15 text-house-in", text: "text-house-in", cssVar: "var(--house-in)" },
    rejected: { pill: "bg-destructive/10 text-destructive", text: "text-destructive", cssVar: "var(--destructive)" },
    changed: { pill: "bg-accent-blue/15 text-accent-blue", text: "text-accent-blue", cssVar: "var(--accent-blue)" },
    orphaned: { pill: "bg-muted text-foreground", text: "text-foreground", cssVar: "var(--foreground)" },
    disagrees: { pill: "bg-accent-amber/15 text-accent-amber", text: "text-accent-amber", cssVar: "var(--accent-amber)" },
};

/** The checker's state as shown: its verdict, `pending` (never checked) or `rechecking` (the claim changed since). */
export type CheckShown = CheckVerdict | "pending" | "rechecking";

const CHECK_LOOK: Record<CheckShown, Look> = {
    supports: MARKER_LOOK.verified,
    partly: MARKER_LOOK.disagrees,
    does_not_support: MARKER_LOOK.rejected,
    cannot_judge: MARKER_LOOK.unverified,
    pending: MARKER_LOOK.unverified,
    rechecking: MARKER_LOOK.unverified,
};

export const markerLook = (s: MarkerState): Look => MARKER_LOOK[s] ?? MARKER_LOOK.unverified;
export const checkLook = (v: CheckShown | null | undefined): Look => CHECK_LOOK[v ?? "pending"] ?? CHECK_LOOK.pending;

/** The checker's verdict when it is current; `pending` while none ran; `rechecking` when its passage,
 *  context or evidence changed since: the debounced sweep checks it again (docs/develop/claim-verification.md). */
export function checkState(c: Pick<Claim, "check">): CheckShown {
    if (!c.check) return "pending";
    return c.check.stale ? "rechecking" : c.check.verdict;
}

export function checkerDisagrees(c: Pick<Claim, "check">): boolean {
    const v = checkState(c);
    return v === "partly" || v === "does_not_support";
}

/** A person's decision wins; an unverified claim the checker doubts is marked `disagrees`. */
export function markerState(c: Pick<Claim, "review" | "check">): MarkerState {
    const status = c.review?.status ?? "unverified";
    if (status !== "unverified") return status;
    return checkerDisagrees(c) ? "disagrees" : "unverified";
}

/** The state that needs attention first, for a line with several claims. */
const URGENCY: MarkerState[] = ["rejected", "orphaned", "changed", "disagrees", "unverified", "verified"];
/** Claims ordered by the urgency of their marker state (stable within one state). */
export function byUrgency<T extends Pick<Claim, "review" | "check">>(claims: readonly T[]): T[] {
    return [...claims].sort((a, b) => URGENCY.indexOf(markerState(a)) - URGENCY.indexOf(markerState(b)));
}
export function mostUrgent(states: readonly MarkerState[]): MarkerState {
    return URGENCY.find((s) => states.includes(s)) ?? "unverified";
}

export function progress(q: Pick<VerifyQueue, "counts"> | null): { done: number; total: number; pct: number } {
    const done = q?.counts.done ?? 0;
    const total = q?.counts.claims ?? 0;
    return { done, total, pct: total ? Math.round((done / total) * 100) : 0 };
}

/** Same rule as the backend's ``verify_queue.matches`` (the view filters its loaded queue); "citations"
 *  lists cite sites, no queue item. */
export function matchesFilter(item: VerifyItem, f: QueueFilter): boolean {
    if (f === "all") return true;
    if (f === "citations") return false;
    if (item.type === "statement") return f === "open" || f === "unsupported";
    const status = item.review?.status ?? "unverified";
    if (status === "orphaned") return f === "open" || f === "orphaned"; // only re-attaching helps
    if (f === "open") return status === "unverified" || status === "changed";
    if (f === "disagrees") return checkerDisagrees(item);
    if (f === "unsupported") return !item.evidence.length;
    return status === f;
}

type Translate = (key: string, named?: Record<string, unknown>) => string;

/** Verify or reject make sense only while the sentence exists (an orphan is re-attached first). */
export const canDecide = (c: Pick<Claim, "review">): boolean => c.review?.status !== "orphaned";

/** Where a queue item stands: `file:line`, or that its text was deleted. */
export function queuePlace(item: Pick<VerifyItem, "anchor" | "context">, t: Translate): string {
    if (item.anchor.state === "orphaned") return t("annotations.verify.textDeleted");
    return `${item.anchor.path ?? "?"}:${item.context?.line ?? "–"}`;
}

export type VerifyAction = "verify" | "reject" | "skip" | "prev" | "next" | "editor" | "add" | "removeMark" | "group";

/** Keyboard of the Verify mode (no modifiers; ignored while typing in a field). */
export function keyAction(e: Pick<KeyboardEvent, "key" | "ctrlKey" | "metaKey" | "altKey">): VerifyAction | null {
    if (e.ctrlKey || e.metaKey || e.altKey) return null;
    switch (e.key.length === 1 ? e.key.toLowerCase() : e.key) {
        case "v": return "verify";
        case "r": return "reject";
        case "s": return "skip";
        case "ArrowRight": case "j": return "next";
        case "ArrowLeft": case "k": return "prev";
        case "e": return "editor";
        case "a": return "add";
        case "d": return "removeMark";
        case "g": return "group";
        default: return null;
    }
}

/** After a decision: the next item of the list that still matches, else stay in range. */
export function nextAfter(items: readonly VerifyItem[], index: number, stillListed: (i: VerifyItem) => boolean): number {
    for (let i = index + 1; i < items.length; i++) if (stillListed(items[i])) return i;
    for (let i = 0; i < index; i++) if (stillListed(items[i])) return i;
    return Math.min(index, Math.max(0, items.length - 1));
}

/** Monaco command ids behind the hover links of a claim (registered once per page). */
export const REVIEW_COMMANDS = { verify: "sqa.claim.verify", reject: "sqa.claim.reject", open: "sqa.claim.open" } as const;

const commandLink = (label: string, id: string, claimId: string) =>
    `[${label}](command:${id}?${encodeURIComponent(JSON.stringify([claimId]))})`;

/** Escape text for Monaco markdown (sentence and paper titles are user/agent text). */
export function mdEscape(text: string): string {
    return text.replace(/[\\`*_{}[\]()#+\-.!|<>]/g, (c) => `\\${c}`);
}

/** Hover markdown of one claim: review state, checker verdict, evidence summary, quick actions. */
export function hoverMarkdown(c: Claim, t: Translate, canReview: boolean): string {
    const state = markerState(c);
    const check = checkState(c);
    const lines = [`**${t(`annotations.verification.marker.${state}`)}** · ${t("annotations.verification.checker")}: ${t(`annotations.verification.check.${check}`)}`];
    if (c.review?.note) lines.push(`> ${mdEscape(c.review.note.slice(0, 300))}`);
    const ev = c.evidence.slice(0, 3).map((e) => `- ${mdEscape(evidenceTitle(e))} · \`${evidenceSpan(e, t("sources.evidence.whole"))}\``);
    lines.push(ev.length ? ev.join("\n") : t("annotations.claims.noEvidence"));
    if (c.evidence.length > 3) lines.push(t("annotations.verification.moreEvidence", { n: c.evidence.length - 3 }));
    const actions = [commandLink(t("annotations.verification.open"), REVIEW_COMMANDS.open, c.id)];
    if (canReview && canDecide(c)) {
        actions.unshift(commandLink(t("annotations.verification.verify"), REVIEW_COMMANDS.verify, c.id),
            commandLink(t("annotations.verification.reject"), REVIEW_COMMANDS.reject, c.id));
    }
    lines.push(actions.join(" · "));
    return lines.join("\n\n");
}

export interface LinePart {
    text: string;
    hit: boolean;
}

/** The context lines with the sentence marked (its first occurrence from the sentence's first line on). */
export function highlightLines(ctx: { line: number; lines: { no: number; text: string }[] }, sentence: string): { no: number; parts: LinePart[] }[] {
    const joined = ctx.lines.map((l) => l.text).join("\n");
    const firstLine = Math.max(0, ctx.lines.findIndex((l) => l.no === ctx.line));
    const offset = ctx.lines.slice(0, firstLine).reduce((n, l) => n + l.text.length + 1, 0);
    const at = sentence ? joined.indexOf(sentence, offset) : -1;
    let pos = 0;
    return ctx.lines.map((l) => {
        const start = pos;
        const end = start + l.text.length;
        pos = end + 1;
        if (at < 0 || end <= at || start >= at + sentence.length) return { no: l.no, parts: [{ text: l.text, hit: false }] };
        const a = Math.max(at, start) - start;
        const b = Math.min(at + sentence.length, end) - start;
        const parts = [{ text: l.text.slice(0, a), hit: false }, { text: l.text.slice(a, b), hit: true }, { text: l.text.slice(b), hit: false }];
        return { no: l.no, parts: parts.filter((p) => p.text) };
    });
}
