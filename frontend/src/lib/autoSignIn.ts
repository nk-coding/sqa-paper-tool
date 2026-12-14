/**
 * /login skips its page when "Sign in with SQA" (OIDC) is the only way in: no password form, no
 * emergency access. It then sends the browser to the provider at once (docs/develop/auth.md,
 * "Straight to the provider"). It shows the page with its button instead when that would bounce:
 *
 * - the URL carries `?error=…` (a failed callback comes back as `/login?error=oidc_<code>`);
 * - the user signed out explicitly in this tab (`markSignedOut`; survives the provider's logout
 *   page, which returns to `/login`), until they start a sign-in again;
 * - this tab was sent to the provider on its own less than `RETRY_MS` ago and landed here again
 *   (e.g. the session cookie was not kept), so a broken setup cannot loop.
 */
import type { AuthConfig } from "@/lib/api";
import { STORAGE_KEYS } from "@/lib/storageKeys";

export const RETRY_MS = 2 * 60 * 1000;

export interface AutoSignInState {
    config: AuthConfig | null;
    /** `route.query.error` */
    error: unknown;
    signedOut: boolean;
    /** Epoch ms of the last automatic redirect in this tab, or null. */
    lastAutoAt: number | null;
    now: number;
}

export function onlyOidc(config: AuthConfig | null): boolean {
    return !!config && config.oidc && !config.local && !config.emergency;
}

export function shouldAutoSignIn(s: AutoSignInState): boolean {
    if (!onlyOidc(s.config) || s.signedOut) return false;
    if (s.error !== undefined && s.error !== null && s.error !== "") return false;
    return s.lastAutoAt === null || s.now - s.lastAutoAt > RETRY_MS || s.lastAutoAt > s.now;
}

function session(): Storage | null {
    try {
        return globalThis.sessionStorage ?? null;
    } catch {
        return null; // storage blocked: no marks, the time guard alone cannot hold either
    }
}

/** The stored marks of this tab, for `shouldAutoSignIn`. Without storage nothing redirects. */
export function storedMarks(): { signedOut: boolean; lastAutoAt: number | null } {
    const store = session();
    if (!store) return { signedOut: true, lastAutoAt: null };
    const at = Number(store.getItem(STORAGE_KEYS.autoSignInAt));
    return { signedOut: store.getItem(STORAGE_KEYS.signedOut) === "1", lastAutoAt: at > 0 ? at : null };
}

export function markSignedOut(): void {
    session()?.setItem(STORAGE_KEYS.signedOut, "1");
}

/** The user starts a sign-in themselves: later visits to /login may redirect again. */
export function clearSignedOut(): void {
    session()?.removeItem(STORAGE_KEYS.signedOut);
}

export function noteAutoSignIn(now: number): void {
    session()?.setItem(STORAGE_KEYS.autoSignInAt, String(now));
}

/** Leave for the provider, noted for the loop guard; `replace`, so Back skips the bouncing /login. */
export function goToProvider(href: string, now: number): void {
    noteAutoSignIn(now);
    window.location.replace(href);
}
