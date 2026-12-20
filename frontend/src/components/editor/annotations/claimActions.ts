/**
 * What a claim can do, shared by the claim cards of the review margin and the mobile Review sheet (the
 * Claims area has its twin, components/verify/useClaimEdits.ts): check again now, suggest evidence
 * (candidates kept per claim), add/remove evidence, delete, jump to the passage, open evidence in the
 * reader (a source span in its viewer), re-attach. Owner: R5.
 */
import { reactive } from "vue";
import { errorText } from "@/lib/api";
import { isSourceEvidence, type Claim, type Evidence, type EvidenceCandidate, type ReviewState, type SourceEvidence } from "@/lib/annotations/types";
import type { useAnnotations } from "./useAnnotations";

type Annotations = ReturnType<typeof useAnnotations>;

/** A check run by hand ("Check again now"): running, or the error it ended with. */
export interface ManualCheck {
    running: boolean;
    error: string | null;
}

export function useClaimActions(a: Annotations) {
    const candidates = reactive(new Map<string, EvidenceCandidate[]>());
    const checks = reactive(new Map<string, ManualCheck>());
    const claimsApi = () => a.store.api().claims;

    /** The checker judges the claim now (`POST …/check`); the card shows "Checking…", then the new
     *  verdict from the reloaded claim, or the error inline. The card stays usable meanwhile. */
    async function check(c: Claim) {
        if (checks.get(c.id)?.running) return;
        checks.set(c.id, { running: true, error: null });
        try {
            await claimsApi().check(c.id);
            checks.delete(c.id);
        } catch (err) {
            checks.set(c.id, { running: false, error: errorText(err) });
        }
        await a.store.reload("claims");
    }

    async function act(id: string, fn: () => Promise<unknown>) {
        await a.run(id, fn);
        await a.store.reload("claims");
    }

    async function suggest(c: Claim) {
        const list = await a.run(c.id, () => claimsApi().suggestEvidence(c.id));
        if (list) candidates.set(c.id, list);
    }

    /** A claim was just made: show it focused and look for evidence right away. */
    async function created(c: Claim | undefined) {
        if (!c) return;
        await a.store.reload("claims");
        a.store.focusItem("claim", c.id, false);
        void suggest(c);
    }

    const handlers = (c: Claim) => ({
        ...a.anchorFixes("claim", c.id, c.anchor),
        reveal: () => a.reveal("claim", c.id, c.anchor),
        check: () => check(c),
        suggest: () => suggest(c),
        remove: () => act(c.id, () => claimsApi().remove(c.id)),
        open: (paperId: string | null, ref: string, key: string) => a.openEvidence(paperId, ref, key),
        openSource: (ev: SourceEvidence) => a.openSource(ev),
        /** A paper item (`ref` + `key`) or a source span (`ref` = its address, no key). */
        addEvidence: (ref: string, key?: string) => act(c.id, () => claimsApi().addEvidence(c.id, ref, key)),
        removeEvidence: (ev: Evidence) => act(c.id, () => (isSourceEvidence(ev)
            ? claimsApi().removeEvidenceAt(c.id, ev.address) : claimsApi().removeEvidence(c.id, ev.paper_id, ev.item_key))),
        review: (state: ReviewState, note?: string) => act(c.id, () => claimsApi().review(c.id, state, c.fingerprint, note)),
    });

    return { candidates, checks, claimsApi, suggest, created, handlers };
}
