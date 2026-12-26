/**
 * Evidence items of either kind for lists, hovers and keys: a paper item reads "title · item key",
 * a source span "name · selector" (ADR 2 §11: claim cards and hovers show a source by its name and
 * the span it cites; the whole source when there is no selector).
 */
import { isSourceEvidence, type Evidence } from "@/lib/annotations/types";

/** The stable address of an item (`ref#key`, or the source address at its current version). */
export function evidenceAddressOf(e: Evidence): string {
    if (isSourceEvidence(e)) return e.address;
    return e.address ?? `${e.paper_ref}#${e.item_key}`;
}

/** A source's name with where it is from in brackets, as plain text: `eval.py (repo/code)`. */
export function sourceFullName(s: { name: string; detail?: string }): string {
    return s.detail ? `${s.name} (${s.detail})` : s.name;
}

/** What the item is in: the paper's title (or ref), the source's name. */
export function evidenceTitle(e: Evidence): string {
    return isSourceEvidence(e) ? sourceFullName(e) : e.title || e.paper_ref;
}

/** Where in it: the item key, or the source selector (`whole` when it cites all of the source). */
export function evidenceSpan(e: Evidence, whole: string): string {
    return isSourceEvidence(e) ? e.selector || whole : e.item_key;
}

/** Source evidence a newer version changed (a diff from `prev_version` to now exists). */
export function sourceEvidenceChanged(e: Evidence): boolean {
    return isSourceEvidence(e) && e.state === "current" && !!e.prev_version && e.prev_version !== e.version;
}
