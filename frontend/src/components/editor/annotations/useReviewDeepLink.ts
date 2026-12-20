/**
 * `?thread=`, `?suggestion=`, `?claim=` on the manuscript (ADR 6 §4, the links of notifications): the
 * item's file opens at its passage, the rail's Review panel opens and the item's row opens. A decided
 * suggestion (no row any more) still opens its file at the passage.
 */
import { reviewMargin } from "@/lib/annotations/margin";
import type { AnnotKind } from "@/lib/annotations/ranges";
import type { Anchor } from "@/lib/annotations/types";
import { useDeepLink } from "@/lib/notifications/deepLink";
import { useAnnotations } from "./useAnnotations";

const KIND = { thread: "thread", suggestion: "suggestion", claim: "claim" } as const;

/** `open` shows the found item (default: its file at the passage with its row open in the Review panel; the
 *  mobile shell opens its sheet instead, ADR 7). */
export function useReviewDeepLink(open?: (kind: AnnotKind, id: string, anchor: Anchor) => void): void {
    const a = useAnnotations();
    const { store } = a;
    let decided: Promise<{ id: string; anchor: Anchor }[]> | null = null;

    async function find(kind: AnnotKind, id: string): Promise<{ anchor: Anchor } | undefined> {
        const list: { id: string; anchor: Anchor }[] = kind === "thread" ? store.threads : kind === "claim" ? store.claims : store.suggestions;
        const hit = list.find((x) => x.id === id);
        if (hit || kind !== "suggestion") return hit;
        decided ??= store.api().suggestions.list("").catch(() => []);
        return (await decided).find((x) => x.id === id);
    }

    useDeepLink(["thread", "suggestion", "claim"], [() => store.threads, () => store.claims, () => store.suggestions], async (key, id) => {
        const kind = KIND[key as keyof typeof KIND];
        const item = await find(kind, id);
        if (!item) return false;
        if (open) open(kind, id, item.anchor);
        else {
            a.reveal(kind, id, item.anchor);
            // The Review panel's route first: removing the parameter meanwhile would cancel it.
            await reviewMargin.setOpen(true);
        }
        return true;
    });
}
