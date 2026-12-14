import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createPinia } from "pinia";
import { createI18n } from "vue-i18n";
import { createMemoryHistory, createRouter } from "vue-router";
import { messages } from "@/i18n";
import type { AuthConfig } from "@/lib/api";
import { clearSignedOut, markSignedOut, noteAutoSignIn, RETRY_MS, shouldAutoSignIn, storedMarks } from "@/lib/autoSignIn";

/**
 * When "Sign in with SQA" is the only way in (no password form, no emergency access), /login sends
 * the browser to the provider at once, with the return path, instead of showing a lone button. It
 * shows the button when that would bounce: after a failed callback (`?error=`), after an explicit
 * sign-out, and when this tab was sent there moments ago (docs/develop/auth.md).
 */
const config = vi.hoisted(() => ({ value: null as AuthConfig | null }));
const goToProvider = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api", async (importOriginal) => {
    const real = await importOriginal<typeof import("@/lib/api")>();
    return { ...real, api: { ...real.api, auth: { ...real.api.auth, config: async () => config.value } } };
});
vi.mock("@/lib/autoSignIn", async (importOriginal) => ({
    ...(await importOriginal<typeof import("@/lib/autoSignIn")>()),
    goToProvider,
}));

const ONLY_OIDC: AuthConfig = { oidc: true, local: false, emergency: false };
let wrapper: VueWrapper | null = null;

beforeEach(() => sessionStorage.clear());
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    goToProvider.mockReset();
});

async function openLogin(methods: AuthConfig, query: Record<string, string> = {}) {
    config.value = methods;
    const router = createRouter({ history: createMemoryHistory(), routes: [
        { path: "/login", name: "login", component: () => import("./LoginView.vue") },
        { path: "/:rest(.*)", component: { template: "<div />" } },
    ] });
    await router.push({ name: "login", query });
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const LoginView = (await import("./LoginView.vue")).default;
    wrapper?.unmount();
    wrapper = mount(LoginView, { global: { plugins: [router, i18n, createPinia()] }, attachTo: document.body });
    await flushPromises();
    return wrapper;
}

describe("the login page with OIDC as the only way in", () => {
    it("goes straight to the provider and keeps the return path", async () => {
        const page = await openLogin(ONLY_OIDC, { next: "/p/42/files" });
        expect(goToProvider).toHaveBeenCalledOnce();
        expect(goToProvider.mock.calls[0][0]).toContain(`next=${encodeURIComponent("/p/42/files")}`);
        expect(page.find("[data-testid=sso-sign-in]").exists()).toBe(false);
        expect(page.find("[data-testid=sso-redirecting]").exists()).toBe(true);
    });

    it("shows the button after a failed callback", async () => {
        const page = await openLogin(ONLY_OIDC, { error: "oidc_denied" });
        expect(goToProvider).not.toHaveBeenCalled();
        expect(page.find("[data-testid=sso-sign-in]").exists()).toBe(true);
    });

    it("shows the button after an explicit sign-out until a sign-in starts", async () => {
        markSignedOut();
        const page = await openLogin(ONLY_OIDC);
        expect(goToProvider).not.toHaveBeenCalled();
        document.addEventListener("click", (e) => e.preventDefault(), { once: true }); // jsdom cannot navigate
        await page.get("[data-testid=sso-sign-in]").trigger("click");
        expect(storedMarks().signedOut).toBe(false);
    });

    it("keeps the page when the password form or emergency access is offered", async () => {
        await openLogin({ oidc: true, local: true, emergency: false });
        await openLogin({ oidc: true, local: true, emergency: true });
        await openLogin({ oidc: false, local: true, emergency: false });
        expect(goToProvider).not.toHaveBeenCalled();
    });
});

describe("the loop guard", () => {
    it("does not send a tab to the provider again within the retry window", () => {
        const now = 1_000_000_000;
        noteAutoSignIn(now);
        const state = { config: ONLY_OIDC, error: undefined, now, ...storedMarks() };
        expect(shouldAutoSignIn({ ...state, now: now + 1000 })).toBe(false);
        expect(shouldAutoSignIn({ ...state, now: now + RETRY_MS + 1 })).toBe(true);
    });

    it("forgets a sign-out once the user signs in again", () => {
        markSignedOut();
        expect(storedMarks().signedOut).toBe(true);
        clearSignedOut();
        expect(storedMarks()).toEqual({ signedOut: false, lastAutoAt: null });
    });
});
