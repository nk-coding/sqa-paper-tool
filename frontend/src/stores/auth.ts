/**
 * The signed-in user (session cookie). `load()` probes `/api/auth/me` once;
 * a 401 means "not signed in" and the router guard sends the user to /login.
 */
import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { api, ApiError } from "@/lib/api";
import { markSignedOut } from "@/lib/autoSignIn";
import type { User } from "@/types";

export const useAuthStore = defineStore("auth", () => {
    const me = ref<User | null>(null);
    const loaded = ref(false);

    const isAdmin = computed(() => me.value?.role === "admin");

    async function load(force = false): Promise<User | null> {
        if (loaded.value && !force) return me.value;
        try {
            me.value = await api.auth.me();
        } catch (err) {
            if (!(err instanceof ApiError) || err.status !== 401) throw err;
            me.value = null;
        } finally {
            loaded.value = true;
        }
        return me.value;
    }

    async function login(username: string, password: string): Promise<User> {
        me.value = await api.auth.login(username, password);
        loaded.value = true;
        return me.value;
    }

    /** Ends the session; with OIDC_LOGOUT the browser then leaves for the provider's logout page.
     *  The sign-out mark keeps /login from signing straight back in (lib/autoSignIn.ts). */
    async function logout(): Promise<void> {
        markSignedOut();
        try {
            const out = await api.auth.logout();
            if (out?.logout_url) window.location.assign(out.logout_url);
        } finally {
            me.value = null;
        }
    }

    /** A 401 elsewhere: the session is gone. */
    function forget(): void {
        me.value = null;
    }

    return { me, loaded, isAdmin, load, login, logout, forget };
});
