<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { LogIn } from "@lucide/vue";
import AppLogo from "@/components/layout/AppLogo.vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError, errorText, oidcLoginUrl, type AuthConfig } from "@/lib/api";
import { clearSignedOut, goToProvider, shouldAutoSignIn, storedMarks } from "@/lib/autoSignIn";
import { useAuthStore } from "@/stores/auth";

const { t, te } = useI18n();
const auth = useAuthStore();
const route = useRoute();
const router = useRouter();
const username = ref("");
const password = ref("");
const error = ref<string | null>(null);
const busy = ref(false);
/** null while loading; if the probe fails the password form shows (the server still decides). */
const methods = ref<AuthConfig | null>(null);
/** OIDC is the only way in: the browser is on its way to the provider (lib/autoSignIn.ts). */
const redirecting = ref(false);

const next = computed(() => {
    const raw = route.query.next;
    return typeof raw === "string" && raw.startsWith("/") && !raw.startsWith("//") ? raw : "/";
});
const ssoHref = computed(() => oidcLoginUrl(next.value));

/** `?error=oidc_<code>` from the sign-in callback. */
const ssoError = computed(() => {
    const raw = route.query.error;
    if (typeof raw !== "string" || !raw.startsWith("oidc_")) return null;
    const key = `auth.sso.errors.${raw.slice(5)}`;
    return te(key) ? t(key) : t("auth.sso.errors.failed");
});

onMounted(async () => {
    try {
        methods.value = await api.auth.config();
    } catch {
        methods.value = { oidc: false, local: true, emergency: false };
    }
    const now = Date.now();
    if (shouldAutoSignIn({ config: methods.value, error: route.query.error, now, ...storedMarks() })) {
        redirecting.value = true;
        goToProvider(ssoHref.value, now);
    }
});

async function submit() {
    busy.value = true;
    error.value = null;
    try {
        await auth.login(username.value.trim(), password.value);
        await router.replace(next.value);
    } catch (err) {
        if (err instanceof ApiError && err.code === "local_login_disabled") error.value = t("auth.localDisabled");
        else error.value = err instanceof ApiError && (err.status === 401 || err.status === 400) ? t("auth.failed") : errorText(err);
    } finally {
        busy.value = false;
    }
}
</script>

<template>
    <div class="flex flex-1 items-center justify-center">
        <div class="sheet w-full max-w-sm space-y-4 p-6">
            <div class="flex items-center gap-2">
                <AppLogo :size="28" />
                <div>
                    <h1 class="text-base font-semibold">{{ t("auth.title") }}</h1>
                    <p class="text-xs text-muted-foreground">{{ t("auth.subtitle") }}</p>
                </div>
            </div>
            <p v-if="redirecting" class="text-xs text-muted-foreground" data-testid="sso-redirecting">{{ t("auth.sso.redirecting") }}</p>
            <template v-else-if="methods?.oidc">
                <Button as="a" :href="ssoHref" class="w-full" data-testid="sso-sign-in" @click="clearSignedOut">
                    <LogIn class="size-4" />
                    {{ t("auth.sso.button") }}
                </Button>
                <p v-if="ssoError" class="text-xs text-destructive">{{ ssoError }}</p>
            </template>
            <form v-if="methods?.local" class="space-y-4" @submit.prevent="submit">
                <div v-if="methods.oidc" class="flex items-center gap-3 text-xs text-muted-foreground">
                    <span class="h-px flex-1 bg-border" />
                    {{ methods.emergency ? t("auth.emergency") : t("auth.or") }}
                    <span class="h-px flex-1 bg-border" />
                </div>
                <div class="space-y-1.5">
                    <Label for="login-user">{{ t("auth.username") }}</Label>
                    <Input id="login-user" v-model="username" autocomplete="username" :autofocus="!methods.oidc" />
                </div>
                <div class="space-y-1.5">
                    <Label for="login-pass">{{ t("auth.password") }}</Label>
                    <Input id="login-pass" v-model="password" type="password" autocomplete="current-password" />
                </div>
                <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
                <Button type="submit" class="w-full" :variant="methods.oidc ? 'outline' : 'default'" :disabled="busy || !username || !password">
                    {{ t("auth.submit") }}
                </Button>
            </form>
        </div>
    </div>
</template>
