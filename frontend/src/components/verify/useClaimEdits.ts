/**
 * What the Claims area does to its current claim beyond the review (docs/guide/verifying-claims.md):
 * check again now ("Checking…" per claim, then the verdict or why it failed), suggest evidence
 * (candidates kept per claim, one click links one), remove an evidence item, confirm an approximate
 * position, delete the claim. Each answer updates the queue item in place (or refreshes it); a deleted
 * claim's queue moves on to the next item. The margin cards' twin is editor/annotations/claimActions.ts.
 */
import { reactive } from "vue";
import { errorText } from "@/lib/api";
import { isSourceEvidence, type Claim, type Evidence, type EvidenceCandidate, type VerifyItem } from "@/lib/annotations/types";
import type { ManualCheck } from "@/components/editor/annotations/claimActions";
import type { useVerifyQueue } from "./useVerifyQueue";

type ClaimItem = Extract<VerifyItem, { type: "claim" }>;

export function useClaimEdits(q: ReturnType<typeof useVerifyQueue>) {
    const candidates = reactive(new Map<string, EvidenceCandidate[]>());
    const checks = reactive(new Map<string, ManualCheck>());
    const api = () => q.a.store.api().claims;
    const current = (): ClaimItem | null => (q.current.value?.type === "claim" ? q.current.value : null);
    const put = (c: ClaimItem, claim: Claim) => q.replace({ ...claim, type: "claim", context: c.context });

    /** The checker judges the claim now; the claim stays usable meanwhile. */
    async function check(): Promise<void> {
        const c = current();
        if (!c || checks.get(c.id)?.running) return;
        checks.set(c.id, { running: true, error: null });
        try {
            put(c, await api().check(c.id));
            checks.delete(c.id);
        } catch (err) {
            checks.set(c.id, { running: false, error: errorText(err) });
        }
        q.refresh(c.id);
    }

    async function suggest(): Promise<void> {
        const c = current();
        if (c) await q.guarded(async () => void candidates.set(c.id, await api().suggestEvidence(c.id)));
    }

    /** Link a suggested item; it leaves the candidates. */
    async function addCandidate(paperRef: string, itemKey: string): Promise<void> {
        const c = current();
        if (!c) return;
        await q.addEvidence(paperRef, itemKey);
        const left = candidates.get(c.id)?.filter((x) => x.paper_ref !== paperRef || x.item_key !== itemKey);
        if (left) candidates.set(c.id, left);
    }

    async function removeEvidence(ev: Evidence): Promise<void> {
        const c = current();
        if (!c) return;
        await q.guarded(() => (isSourceEvidence(ev) ? api().removeEvidenceAt(c.id, ev.address) : api().removeEvidence(c.id, ev.paper_id, ev.item_key)));
        q.refresh(c.id);
    }

    /** An approximate (fuzzy) position is where the claim belongs: it is placed there for good. */
    async function confirmPosition(): Promise<void> {
        const c = current();
        if (!c) return;
        await q.guarded(() => q.a.store.confirmPosition("claim", c.id, c.anchor));
        q.refresh(c.id);
    }

    async function remove(): Promise<void> {
        const c = current();
        if (!c || !(await q.guarded(() => api().remove(c.id)))) return;
        candidates.delete(c.id);
        q.advance();
        q.refresh(null);
    }

    return { candidates, checks, check, suggest, addCandidate, removeEvidence, confirmPosition, remove };
}
