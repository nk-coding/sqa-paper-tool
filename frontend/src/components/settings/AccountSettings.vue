<script setup lang="ts">
/** Global settings, Account: who is signed in (user and display name) and the password change. */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, errorText } from "@/lib/api";
import { useAuthStore } from "@/stores/auth";

const { t } = useI18n();
const auth = useAuthStore();
const current = ref("");
const next = ref("");
const message = ref<string | null>(null);

async function changePassword() {
    message.value = null;
    try {
        await api.auth.changePassword(current.value, next.value);
        current.value = next.value = "";
        message.value = t("settings.password.done");
    } catch (err) {
        message.value = errorText(err);
    }
}
</script>

<template>
    <section class="space-y-2" data-testid="account-settings">
        <h2 class="text-sm font-semibold">{{ t("settings.profile.title") }}</h2>
        <dl class="grid grid-cols-[10rem_1fr] gap-y-1 text-xs">
            <dt class="text-muted-foreground">{{ t("settings.profile.username") }}</dt>
            <dd class="font-mono">{{ auth.me?.username }}</dd>
            <dt class="text-muted-foreground">{{ t("settings.profile.displayName") }}</dt>
            <dd>{{ auth.me?.display_name }}</dd>
        </dl>
    </section>
    <!-- Keycloak (OIDC) accounts have no local password: the identity provider manages it. -->
    <section v-if="auth.me?.auth_source !== 'oidc'" class="space-y-2">
        <h2 class="text-sm font-semibold">{{ t("settings.password.title") }}</h2>
        <form class="flex flex-wrap items-end gap-3" @submit.prevent="changePassword">
            <div class="space-y-1">
                <Label for="pw-cur" class="text-xs">{{ t("settings.password.current") }}</Label>
                <Input id="pw-cur" v-model="current" type="password" autocomplete="current-password" class="h-8 w-56 text-xs" />
            </div>
            <div class="space-y-1">
                <Label for="pw-new" class="text-xs">{{ t("settings.password.next") }}</Label>
                <Input id="pw-new" v-model="next" type="password" autocomplete="new-password" class="h-8 w-56 text-xs" />
            </div>
            <Button type="submit" size="sm" :disabled="!current || next.length < 8">{{ t("settings.password.submit") }}</Button>
        </form>
        <p v-if="message" class="text-xs text-muted-foreground">{{ message }}</p>
    </section>
</template>
