<script setup lang="ts">
/**
 * Agent tokens of one project (project settings). The existing tokens come first; "New token" in the
 * header opens the form (name, permissions as presets or one by one, expiry) at the top, and the new
 * secret is shown there exactly once, above the list. Per token: revoke and the call log (audit
 * rows). A token sees only this project (docs/REORG.md §1). Right after creation and on every active
 * token: "Copy setup for agent" (CopyAgentSetupButton: addresses, project, permissions, config
 * snippets, git clone; never the secret, so the text can be kept in a file). Ends with "Connect an
 * agent" (AgentConnect: one snippet per client).
 */
import { nextTick, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Copy, Plus, X } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NumberInput } from "@/components/ui/number-input";
import { TooltipHint } from "@/components/ui/tooltip";
import { errorText } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { copyText } from "@/lib/paper";
import { projectApi } from "@/lib/writing/api";
import type { ProjectToken } from "@/lib/writing/types";
import type { AuditRow, TokenScope } from "@/types";
import { TOKEN_ENV } from "@/lib/agentClients";
import { DEFAULT_SCOPE_PRESET, SCOPE_PRESETS } from "@/lib/tokenScopes";
import { useAuthStore } from "@/stores/auth";
import AgentConnect from "./AgentConnect.vue";
import AgentGuideLink from "./AgentGuideLink.vue";
import CopyAgentSetupButton from "./CopyAgentSetupButton.vue";
import TokenScopePicker from "./TokenScopePicker.vue";

const props = defineProps<{ project: { id: string; title: string; slug: string }; canCreate: boolean }>();
const { t, locale } = useI18n();
const auth = useAuthStore();
const api = projectApi(props.project.id);
const tokens = ref<ProjectToken[]>([]);
const error = ref<string | null>(null);
const name = ref("");
const scopes = ref<TokenScope[]>([...SCOPE_PRESETS[DEFAULT_SCOPE_PRESET]]);
const expires = ref<number | undefined>();
const created = ref<{ token: ProjectToken; secret: string } | null>(null);
const formOpen = ref(false);
const cloneUrl = ref<string | null>(null);
const callsFor = ref<string | null>(null);
const calls = ref<AuditRow[]>([]);

async function load() {
    try {
        tokens.value = await api.tokens();
    } catch (err) {
        error.value = errorText(err);
    }
}
/** The server's clone URL (PUBLIC_BASE_URL) for the copied setup; without it the app's address is used. */
async function loadCloneUrl() {
    try {
        cloneUrl.value = (await api.git()).clone_url;
    } catch {
        cloneUrl.value = null;
    }
}
async function openForm() {
    formOpen.value = true;
    created.value = null;
    await nextTick();
    document.getElementById("tok-name")?.focus();
}
async function create() {
    error.value = null;
    try {
        const made = await api.createToken({ name: name.value.trim(), scopes: scopes.value, expires_days: expires.value ?? null });
        created.value = { token: made.token, secret: made.secret };
        name.value = "";
        formOpen.value = false;
        await load();
    } catch (err) {
        error.value = errorText(err);
    }
}
async function revoke(id: string) {
    error.value = null;
    try {
        await api.revokeToken(id);
        await load();
    } catch (err) {
        error.value = errorText(err);
    }
}
async function showCalls(id: string) {
    callsFor.value = callsFor.value === id ? null : id;
    if (!callsFor.value) return;
    try {
        calls.value = await api.tokenCalls(id);
    } catch (err) {
        error.value = errorText(err);
    }
}

onMounted(() => Promise.all([load(), loadCloneUrl(), auth.load()]));
</script>

<template>
    <section class="space-y-3">
        <div class="flex items-start gap-3">
            <div class="min-w-0 flex-1">
                <h2 class="text-sm font-semibold">{{ t("settings.tokens.title") }}</h2>
                <p class="text-xs text-muted-foreground">{{ t("settings.tokens.hint") }}</p>
            </div>
            <Button v-if="canCreate && !formOpen" size="sm" data-testid="new-token" @click="openForm"><Plus />{{ t("settings.tokens.create") }}</Button>
        </div>

        <form v-if="canCreate && formOpen" class="space-y-3 rounded-lg border p-3" data-testid="new-token-form" @submit.prevent="create">
            <div class="flex flex-wrap items-end gap-3">
                <div class="space-y-1">
                    <Label for="tok-name" class="text-xs">{{ t("settings.tokens.name") }}</Label>
                    <Input id="tok-name" v-model="name" class="h-8 w-48 text-xs" />
                </div>
                <div class="space-y-1">
                    <Label for="tok-exp" class="text-xs">{{ t("settings.tokens.expires") }}</Label>
                    <NumberInput id="tok-exp" v-model="expires" :min="1" :max="3650" size="sm" class="w-28" :placeholder="t('settings.tokens.expiresNever')" />
                </div>
                <div class="ml-auto flex gap-2">
                    <Button type="button" variant="ghost" size="sm" @click="formOpen = false">{{ t("shell.common.cancel") }}</Button>
                    <Button type="submit" size="sm" :disabled="!name.trim() || !scopes.length"><Plus />{{ t("settings.tokens.createSubmit") }}</Button>
                </div>
            </div>
            <TokenScopePicker v-model="scopes" />
        </form>

        <div v-if="created" class="space-y-1 rounded-lg border border-accent-blue/40 bg-accent-blue/5 p-3" data-testid="token-secret">
            <div class="flex items-start gap-3">
                <div class="min-w-0 flex-1">
                    <p class="text-xs font-medium">{{ t("settings.tokens.secretTitle") }}</p>
                    <p class="text-xs text-muted-foreground">{{ t("settings.tokens.secretHint") }}</p>
                </div>
                <CopyAgentSetupButton :token="created.token" :project="project" :username="auth.me?.username ?? ''" :clone-url="cloneUrl" />
                <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('shell.common.close')" @click="created = null"><X class="size-3.5" /></TooltipButton>
            </div>
            <div class="flex items-center gap-2">
                <code class="min-w-0 flex-1 truncate rounded bg-muted px-2 py-1 font-mono text-xs">{{ created.secret }}</code>
                <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('shell.common.copy')" @click="copyText(created.secret)"><Copy class="size-3.5" /></TooltipButton>
            </div>
            <p class="pt-1 text-xs text-muted-foreground">{{ t("settings.tokens.exportHint") }}</p>
            <div class="flex items-center gap-2">
                <code class="min-w-0 flex-1 truncate rounded bg-muted px-2 py-1 font-mono text-xs">export {{ TOKEN_ENV }}={{ created.secret }}</code>
                <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('shell.common.copy')" @click="copyText(`export ${TOKEN_ENV}=${created.secret}`)"><Copy class="size-3.5" /></TooltipButton>
            </div>
            <AgentGuideLink class="pt-1" />
        </div>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>

        <p v-if="!tokens.length" class="text-xs text-muted-foreground">{{ t("settings.tokens.none") }}</p>
        <ul v-else class="divide-y rounded-lg border">
            <li v-for="tok in tokens" :key="tok.id" class="px-3 py-2">
                <div class="flex items-center gap-3">
                    <div class="min-w-0 flex-1 space-y-1">
                        <p class="text-sm font-medium" :class="tok.revoked_at && 'line-through text-muted-foreground'">{{ tok.name }}</p>
                        <p class="text-xs text-muted-foreground">
                            <span class="font-mono">sqa_pat_{{ tok.prefix }}_…</span> ·
                            {{ tok.last_used_at ? t("settings.tokens.lastUsed", { when: formatDateTime(tok.last_used_at, locale) }) : t("settings.tokens.never") }}
                        </p>
                        <div class="flex flex-wrap gap-1">
                            <TooltipHint v-for="s in tok.scopes" :key="s" :text="t(`settings.tokens.scopeHint.${s}`)">
                                <span tabindex="0" class="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{{ t(`settings.tokens.scope.${s}`) }}</span>
                            </TooltipHint>
                        </div>
                    </div>
                    <CopyAgentSetupButton v-if="!tok.revoked_at" compact :token="tok" :project="project" :username="auth.me?.username ?? ''" :clone-url="cloneUrl" />
                    <Button variant="ghost" size="sm" @click="showCalls(tok.id)">{{ t("settings.tokens.calls") }}</Button>
                    <span v-if="tok.revoked_at" class="text-xs text-muted-foreground">{{ t("settings.tokens.revoked") }}</span>
                    <Button v-else variant="outline" size="sm" @click="revoke(tok.id)">{{ t("settings.tokens.revoke") }}</Button>
                </div>
                <div v-if="callsFor === tok.id" class="mt-2 max-h-64 overflow-auto">
                    <p v-if="!calls.length" class="text-xs text-muted-foreground">{{ t("settings.tokens.noCalls") }}</p>
                    <table v-else class="w-full text-xs">
                        <thead class="text-left text-muted-foreground">
                            <tr>
                                <th v-for="c in ['at', 'tool', 'paper', 'item', 'chars', 'status']" :key="c" class="px-1 py-0.5 font-normal">{{ t(`settings.tokens.columns.${c}`) }}</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y">
                            <tr v-for="c in calls" :key="c.id">
                                <td class="px-1 py-0.5 whitespace-nowrap">{{ formatDateTime(c.at, locale) }}</td>
                                <td class="px-1 py-0.5 font-mono">{{ c.tool }}</td>
                                <td class="px-1 py-0.5 font-mono">{{ c.paper_ref ?? c.detail?.paper_ref ?? c.paper_id ?? "" }}</td>
                                <td class="px-1 py-0.5 font-mono">{{ c.item_key ?? "" }}</td>
                                <td class="px-1 py-0.5 tabular-nums">{{ c.chars_returned }}</td>
                                <td class="px-1 py-0.5">{{ c.status }}</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </li>
        </ul>

        <AgentConnect />
    </section>
</template>
