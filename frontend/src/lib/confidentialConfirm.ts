/**
 * Un-flagging confidential asks first (ADR 3 §3): `confirmUnflag` opens the one
 * `UnflagConfirmDialog` of the project shell (mounted by `ProjectRail`) and resolves with the person's
 * answer; the caller then sends `confirm: true` (the server refuses an un-flag without it, 409
 * `confirm_required`). Marking confidential needs no confirmation.
 */
import { shallowRef } from "vue";

export type UnflagKind = "paper" | "source";

export interface UnflagRequest {
    kind: UnflagKind;
    name: string;
    resolve: (ok: boolean) => void;
}

/** The open question, if any (one at a time: a new one answers the previous with "no"). */
export const unflagRequest = shallowRef<UnflagRequest | null>(null);

export function confirmUnflag(kind: UnflagKind, name: string): Promise<boolean> {
    unflagRequest.value?.resolve(false);
    return new Promise((resolve) => {
        unflagRequest.value = { kind, name, resolve };
    });
}

/** Answer the open question and close it (the first answer wins; later ones find nothing open). */
export function answerUnflag(ok: boolean): void {
    const request = unflagRequest.value;
    unflagRequest.value = null;
    request?.resolve(ok);
}

/** What becomes readable once something is open (the i18n keys under `library.unflag.exposed`): only
 *  the PDF/content is protected (ADR 10); everything else about it is visible already. Guests read no
 *  paper content at all, so for a paper only agent tokens gain anything. */
export const EXPOSED: Record<UnflagKind, readonly ("tokens" | "guests")[]> = {
    paper: ["tokens"],
    source: ["tokens", "guests"],
};
