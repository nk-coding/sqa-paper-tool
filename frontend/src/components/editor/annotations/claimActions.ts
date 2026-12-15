/**
 * What a claim can do, shared by the claim cards of the review margin and the rows of the
 * claims overview: verify, suggest evidence (candidates kept per claim), add/remove evidence,
 * delete, jump to the passage, open evidence in the reader (a source span in its viewer), re-attach. Owner: R5.
 */
import { reactive } from "vue";
import { isSourceEvidence, type Claim, type Evidence, type EvidenceCandidate, type ReviewState, type SourceEvidence } from "@/lib/annotations/types";
import type { useAnnotations } from "./useAnnotations";

type Annotations = ReturnType<typeof useAnnotations>;

export function useClaimActions(a: Annotations) {
    const candidates = reactive(new Map<string, EvidenceCandidate[]>());
    const claimsApi = () => a.store.api().claims;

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
        verify: () => act(c.id, () => claimsApi().verify(c.id)),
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

    return { candidates, claimsApi, suggest, created, handlers };
}
