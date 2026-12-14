/**
 * A claim card of the review margin as a drop target for paper items dragged from the literature
 * (`@/lib/evidenceDrag`): the item joins the claim's evidence. Only for people who may edit claims,
 * never for share-link guests, never for items of another project. A PDF selection is looked up by
 * its text first (as in the editor); a source span (`src:` address) is attached as it is.
 */
import { ref } from "vue";
import { resolveItem } from "@/components/editor/latex/evidenceCite";
import type { Claim } from "@/lib/annotations/types";
import { hasEvidenceDrag, isSourceDrag, readEvidenceDrag } from "@/lib/evidenceDrag";
import type { useClaimActions } from "../claimActions";
import type { useAnnotations } from "../useAnnotations";

export function useEvidenceCardDrop(a: ReturnType<typeof useAnnotations>, actions: ReturnType<typeof useClaimActions>) {
    /** The card an item is being dragged over (drawn as a drop target). */
    const over = ref<string | null>(null);
    const allowed = () => a.rights.value.claim && !a.ctx.shareToken;

    function dragover(claim: Claim, e: DragEvent) {
        if (!allowed() || !hasEvidenceDrag(e.dataTransfer)) return;
        e.preventDefault();
        e.dataTransfer!.dropEffect = "copy";
        over.value = claim.id;
    }
    function dragleave(claim: Claim, e: DragEvent) {
        if (over.value === claim.id && !(e.currentTarget as Element).contains(e.relatedTarget as Node | null)) over.value = null;
    }
    async function drop(claim: Claim, e: DragEvent) {
        over.value = null;
        const d = readEvidenceDrag(e.dataTransfer);
        if (!d || !allowed() || d.projectId !== a.ctx.projectId) return;
        e.preventDefault();
        if (isSourceDrag(d)) return actions.handlers(claim).addEvidence(d.address, "");
        const item = await resolveItem(a.store.api(), d);
        if (item) await actions.handlers(claim).addEvidence(d.paperId, item.key);
    }

    return { over, dragover, dragleave, drop };
}
