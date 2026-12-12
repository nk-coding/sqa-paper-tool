/** Grouping and filtering of build diagnostics for the Problems panel (pure, unit-tested). */
import type { Build, Diagnostic } from "./types";

export type DiagnosticFilter = Diagnostic["severity"] | "all";

export interface DiagnosticGroup {
    file: string | null;
    items: Diagnostic[];
    errors: number;
    warnings: number;
}

const RANK: Record<Diagnostic["severity"], number> = { error: 0, warning: 1, badbox: 2, info: 3 };

function byLineThenSeverity(a: Diagnostic, b: Diagnostic): number {
    return (a.line ?? 0) - (b.line ?? 0) || RANK[a.severity] - RANK[b.severity];
}

/** Whether a diagnostic passes the filter; "warning" also lets info messages through. */
export function matchesFilter(d: Diagnostic, filter: DiagnosticFilter): boolean {
    if (filter === "all") return true;
    if (filter === "warning") return d.severity === "warning" || d.severity === "info";
    return d.severity === filter;
}

/**
 * Diagnostics per file: groups with errors first, then by path; diagnostics without a
 * file go last. Inside a group by line, then by severity.
 */
export function groupDiagnostics(list: Diagnostic[], filter: DiagnosticFilter = "all"): DiagnosticGroup[] {
    const groups = new Map<string | null, DiagnosticGroup>();
    for (const d of list) {
        if (!matchesFilter(d, filter)) continue;
        let g = groups.get(d.file);
        if (!g) groups.set(d.file, (g = { file: d.file, items: [], errors: 0, warnings: 0 }));
        g.items.push(d);
        if (d.severity === "error") g.errors++;
        if (d.severity === "warning") g.warnings++;
    }
    const out = [...groups.values()];
    for (const g of out) g.items.sort(byLineThenSeverity);
    return out.sort((a, b) => {
        if (a.file === null || b.file === null) return a.file === null ? 1 : -1;
        return Number(b.errors > 0) - Number(a.errors > 0) || a.file.localeCompare(b.file);
    });
}

/** Counts per severity, from the build's counts or (fallback) its diagnostics. */
export function countsOf(build: Build | null): { errors: number; warnings: number; badboxes: number } {
    if (!build) return { errors: 0, warnings: 0, badboxes: 0 };
    const d = build.diagnostics ?? [];
    const n = (s: Diagnostic["severity"]) => d.filter((x) => x.severity === s).length;
    return {
        errors: build.counts?.errors ?? n("error"),
        warnings: build.counts?.warnings ?? n("warning"),
        badboxes: build.counts?.badboxes ?? n("badbox"),
    };
}

/** The first error with a location (else the first error at all). */
export function firstError(list: Diagnostic[]): Diagnostic | null {
    const errors = list.filter((d) => d.severity === "error");
    return errors.find((d) => d.file && d.line) ?? errors[0] ?? null;
}

/** Diagnostics that belong to one file (for the editor's lint gutter). */
export function diagnosticsFor(list: Diagnostic[], path: string): Diagnostic[] {
    return list.filter((d) => d.file === path && d.line);
}
