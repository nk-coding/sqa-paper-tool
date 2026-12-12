/**
 * How a claim status looks: one app colour token per status (mpa tokens, tinted, not loud).
 * The pill classes are for panels; `cssVar` colours the editor underline. Owner: G.
 */
import type { Claim, ClaimStatus } from "./types";

interface Tone {
    pill: string;
    cssVar: string;
}

const TONES: Record<ClaimStatus, Tone> = {
    unchecked: { pill: "bg-muted text-muted-foreground", cssVar: "var(--muted-foreground)" },
    supported: { pill: "bg-house-in/15 text-house-in", cssVar: "var(--house-in)" },
    partial: { pill: "bg-accent-amber/15 text-accent-amber", cssVar: "var(--accent-amber)" },
    unsupported: { pill: "bg-destructive/10 text-destructive", cssVar: "var(--destructive)" },
    contradicted: { pill: "bg-destructive/20 text-destructive", cssVar: "var(--destructive)" },
    error: { pill: "bg-muted text-muted-foreground", cssVar: "var(--muted-foreground)" },
};

export function claimTone(status: ClaimStatus | string | null | undefined): Tone {
    return TONES[status as ClaimStatus] ?? TONES.unchecked;
}

/** Number of claims per status (all statuses present, zero when none). */
export function statusCounts(claims: readonly Pick<Claim, "status">[]): Record<ClaimStatus, number> {
    const out = Object.fromEntries(Object.keys(TONES).map((k) => [k, 0])) as Record<ClaimStatus, number>;
    for (const c of claims) if (c.status in out) out[c.status]++;
    return out;
}

/** The judge's explanation from a verdict payload, whatever key the backend used. */
export function verdictText(verdict: Record<string, unknown> | null | undefined): string {
    if (!verdict) return "";
    for (const k of ["reason", "explanation", "summary", "rationale", "message"]) {
        const v = verdict[k];
        if (typeof v === "string" && v.trim()) return v.trim();
    }
    return "";
}
