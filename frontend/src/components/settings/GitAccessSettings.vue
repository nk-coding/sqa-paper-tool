<script setup lang="ts">
/**
 * Global settings, Git access (ADR 13): the setup commands for browser sign-in, and the person's own git
 * tokens, whether made by a browser sign-in or here for a computer without a browser. A new token's secret is
 * shown exactly once.
 */
import { nextTick, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Plus, X } from "@lucide/vue";
import CopyField from "@/components/editor/share/CopyField.vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NumberInput } from "@/components/ui/number-input";
import { errorText } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { GIT_TOKEN_DAYS, GIT_TOKEN_MAX_DAYS, gitLoginApi, type GitToken } from "@/lib/gitLogin";
import { useAuthStore } from "@/stores/auth";
import GitSetupCommands from "./GitSetupCommands.vue";

const { t, locale } = useI18n();
const auth = useAuthStore();
const tokens = ref<GitToken[]>([]);
const loaded = ref(false);
const error = ref<string | null>(null);
const formOpen = ref(false);
const name = ref("");
const days = ref<number | undefined>(GIT_TOKEN_DAYS);
const secret = ref<string | null>(null);

const expired = (tok: GitToken) => new Date(tok.expires_at).getTime() <= Date.now();

async function run(action: () => Promise<void>) {
    error.value = null;
    try {
        await action();
        tokens.value = await gitLoginApi.tokens();
    } catch (err) {
        error.value = errorText(err);
    } finally {
        loaded.value = true;
    }
}
async function openForm() {
    formOpen.value = true;
    secret.value = null;
    await nextTick();
    document.getElementById("git-tok-name")?.focus();
}
const create = () => run(async () => {
    secret.value = (await gitLoginApi.create(name.value.trim(), days.value ?? GIT_TOKEN_DAYS)).secret;
    name.value = "";
    days.value = GIT_TOKEN_DAYS;
    formOpen.value = false;
});
const revoke = (id: string) => run(() => gitLoginApi.revoke(id));

onMounted(() => run(async () => {}));
</script>

<template>
    <section class="space-y-5" data-testid="git-access">
        <div class="space-y-1.5">
            <h2 class="text-sm font-semibold">{{ t("settings.git.setupTitle") }}</h2>
            <GitSetupCommands />
        </div>

        <div class="space-y-3">
            <div class="flex items-start gap-3">
                <div class="min-w-0 flex-1">
                    <h2 class="text-sm font-semibold">{{ t("settings.git.tokensTitle") }}</h2>
                    <p class="text-xs text-muted-foreground">{{ t("settings.git.tokensHint") }}</p>
                </div>
                <Button v-if="!formOpen" size="sm" data-testid="new-git-token" @click="openForm"><Plus />{{ t("settings.tokens.create") }}</Button>
            </div>

            <form v-if="formOpen" class="flex flex-wrap items-end gap-3 rounded-lg border p-3" @submit.prevent="create">
                <div class="space-y-1">
                    <Label for="git-tok-name" class="text-xs">{{ t("settings.tokens.name") }}</Label>
                    <Input id="git-tok-name" v-model="name" maxlength="100" class="h-8 w-48 text-xs" :placeholder="t('settings.git.namePlaceholder')" />
                </div>
                <div class="space-y-1">
                    <Label for="git-tok-exp" class="text-xs">{{ t("settings.tokens.expires") }}</Label>
                    <NumberInput id="git-tok-exp" v-model="days" :min="1" :max="GIT_TOKEN_MAX_DAYS" size="sm" class="w-28" />
                </div>
                <div class="ml-auto flex gap-2">
                    <Button type="button" variant="ghost" size="sm" @click="formOpen = false">{{ t("shell.common.cancel") }}</Button>
                    <Button type="submit" size="sm" :disabled="!name.trim()"><Plus />{{ t("settings.tokens.createSubmit") }}</Button>
                </div>
            </form>

            <div v-if="secret" class="space-y-1.5 rounded-lg border border-accent-blue/40 bg-accent-blue/5 p-3" data-testid="git-token-secret">
                <div class="flex items-start gap-3">
                    <div class="min-w-0 flex-1">
                        <p class="text-xs font-medium">{{ t("settings.tokens.secretTitle") }}</p>
                        <p class="text-xs text-muted-foreground">{{ t("settings.git.secretHint", { user: auth.me?.username ?? "" }) }}</p>
                    </div>
                    <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('shell.common.close')" @click="secret = null"><X class="size-3.5" /></TooltipButton>
                </div>
                <CopyField :value="secret" :label="t('settings.tokens.secretTitle')" />
            </div>
            <p v-if="error" class="text-xs text-destructive">{{ error }}</p>

            <p v-if="loaded && !tokens.length" class="text-xs text-muted-foreground">{{ t("settings.tokens.none") }}</p>
            <ul v-if="tokens.length" class="divide-y rounded-lg border">
                <li v-for="tok in tokens" :key="tok.id" class="flex items-center gap-3 px-3 py-2">
                    <div class="min-w-0 flex-1">
                        <p class="truncate text-sm font-medium" :class="expired(tok) && 'text-muted-foreground'">{{ tok.name }}</p>
                        <p class="text-xs text-muted-foreground">
                            <span class="font-mono">sqa_git_{{ tok.prefix }}_…</span> ·
                            {{ tok.last_used_at ? t("settings.tokens.lastUsed", { when: formatDateTime(tok.last_used_at, locale) }) : t("settings.tokens.never") }} ·
                            {{ t(expired(tok) ? "settings.git.expired" : "settings.git.expiresAt", { when: formatDateTime(tok.expires_at, locale) }) }}
                        </p>
                    </div>
                    <Button variant="ghost" size="sm" @click="revoke(tok.id)">{{ t("settings.tokens.revoke") }}</Button>
                </li>
            </ul>
        </div>
    </section>
</template>
