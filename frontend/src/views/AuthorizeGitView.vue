<script setup lang="ts">
/**
 * `/authorize-git` (ADR 13): git on this computer asks for access; the signed-in person allows or refuses.
 * A credential helper opened the page with an OAuth request in the query; the answer goes back to it at a
 * loopback address the server checked. Signed out, the router sends the person through /login and back.
 */
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink, useRoute } from "vue-router";
import AppLogo from "@/components/layout/AppLogo.vue";
import { SETTINGS_QUERY, withDialog } from "@/components/settings/dialogQuery";
import { Button } from "@/components/ui/button";
import { ApiError, errorText } from "@/lib/api";
import { gitLoginApi, signInRequest } from "@/lib/gitLogin";
import { useAuthStore } from "@/stores/auth";

const { t } = useI18n();
const auth = useAuthStore();
const route = useRoute();
const body = computed(() => signInRequest(route.query));
const state = ref<"checking" | "ask" | "sending" | "sent" | "invalid">("checking");
const allowed = ref(false);
const days = ref(0);
const error = ref<string | null>(null);
const full = ref(false);

onMounted(async () => {
    document.title = t("auth.git.title");
    try {
        days.value = (await gitLoginApi.check(body.value)).days;
        state.value = "ask";
    } catch (err) {
        error.value = err instanceof ApiError && err.code === "bad_signin_request" ? t("auth.git.invalid") : errorText(err);
        state.value = "invalid";
    }
});

async function decide(approve: boolean) {
    state.value = "sending";
    error.value = null;
    full.value = false;
    try {
        const { redirect } = await gitLoginApi.decide(body.value, approve);
        allowed.value = approve;
        state.value = "sent";
        window.location.assign(redirect);
    } catch (err) {
        full.value = err instanceof ApiError && err.code === "token_limit";
        error.value = full.value ? t("auth.git.full") : errorText(err);
        state.value = "ask";
    }
}
</script>

<template>
    <div class="flex flex-1 items-center justify-center p-1.5">
        <div class="sheet w-full max-w-sm space-y-4 p-6" data-testid="authorize-git">
            <div class="flex items-center gap-2">
                <AppLogo :size="28" />
                <h1 class="text-base font-semibold">{{ t("auth.git.title") }}</h1>
            </div>
            <template v-if="state === 'ask' || state === 'sending'">
                <p class="text-sm">{{ t("auth.git.ask", { name: auth.me?.display_name ?? "", user: auth.me?.username ?? "" }) }}</p>
                <p class="text-xs text-muted-foreground">{{ t("auth.git.scope", { days }) }}</p>
                <p class="text-xs text-muted-foreground">{{ t("auth.git.onlyIfYou") }}</p>
            </template>
            <p v-if="state === 'sent'" class="text-sm">{{ t(allowed ? "auth.git.allowed" : "auth.git.refused") }}</p>
            <p v-if="error" class="text-xs text-destructive">
                {{ error }}
                <RouterLink v-if="full" :to="{ query: withDialog(route.query, SETTINGS_QUERY, 'git') }" class="underline">{{ t("settings.sections.git") }}</RouterLink>
            </p>
            <div v-if="state === 'ask' || state === 'sending'" class="flex gap-2">
                <Button variant="outline" class="flex-1" :disabled="state === 'sending'" @click="decide(false)">{{ t("auth.git.refuse") }}</Button>
                <Button class="flex-1" :disabled="state === 'sending'" data-testid="allow-git" @click="decide(true)">{{ t("auth.git.allow") }}</Button>
            </div>
        </div>
    </div>
</template>
