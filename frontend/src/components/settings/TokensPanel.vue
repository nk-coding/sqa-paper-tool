<script setup lang="ts">
/**
 * Agent tokens of one project (project settings): create (name, scopes, expiry), the secret
 * shown exactly once, revoke, and the call log (audit rows) per token. A token sees only this
 * project (docs/REORG.md §1). Next to the fresh secret: the in-app guide for agents (AgentGuideLink).
 * Ends with "Connect an agent" (AgentConnect: one snippet per client).
 */
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Copy, Plus } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorText } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { copyText } from "@/lib/paper";
import { projectApi } from "@/lib/writing/api";
import type { ProjectToken } from "@/lib/writing/types";
import type { AuditRow, TokenScope } from "@/types";
import { TOKEN_ENV } from "@/lib/agentClients";
import AgentConnect from "./AgentConnect.vue";
import AgentGuideLink from "./AgentGuideLink.vue";

const props = defineProps<{ projectId: string; canCreate: boolean }>();
const { t, locale } = useI18n();
const api = projectApi(props.projectId);
const tokens = ref<ProjectToken[]>([]);
const error = ref<string | null>(null);
const name = ref("");
const scopes = ref<TokenScope[]>(["read"]);
const expires = ref<string>("");
const secret = ref<string | null>(null);
const callsFor = ref<string | null>(null);
const calls = ref<AuditRow[]>([]);
const ALL: TokenScope[] = ["read", "register", "verify", "projects:read", "projects:write", "git"];

async function load() {
    try {
        tokens.value = await api.tokens();
    } catch (err) {
        error.value = errorText(err);
    }
}
function toggleScope(s: TokenScope, on: boolean | "indeterminate") {
    scopes.value = on === true ? [...new Set([...scopes.value, s])] : scopes.value.filter((x) => x !== s);
}
async function create() {
    error.value = null;
    try {
        const days = Number.parseInt(expires.value, 10);
        const created = await api.createToken({ name: name.value.trim(), scopes: scopes.value, expires_days: Number.isFinite(days) ? days : null });
        secret.value = created.secret;
        name.value = "";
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

onMounted(load);
</script>

<template>
    <section class="space-y-3">
        <div>
            <h2 class="text-sm font-semibold">{{ t("settings.tokens.title") }}</h2>
            <p class="text-xs text-muted-foreground">{{ t("settings.tokens.hint") }}</p>
        </div>

        <form v-if="canCreate" class="space-y-3 rounded-lg border p-3" @submit.prevent="create">
            <div class="flex flex-wrap items-end gap-3">
                <div class="space-y-1">
                    <Label for="tok-name" class="text-xs">{{ t("settings.tokens.name") }}</Label>
                    <Input id="tok-name" v-model="name" class="h-8 w-48 text-xs" />
                </div>
                <div class="space-y-1">
                    <Label for="tok-exp" class="text-xs">{{ t("settings.tokens.expires") }}</Label>
                    <Input id="tok-exp" v-model="expires" type="number" min="1" class="h-8 w-28 text-xs" />
                </div>
                <Button type="submit" size="sm" class="ml-auto" :disabled="!name.trim() || !scopes.length"><Plus />{{ t("settings.tokens.create") }}</Button>
            </div>
            <fieldset class="space-y-1">
                <legend class="text-xs font-medium">{{ t("settings.tokens.scopes") }}</legend>
                <div class="flex flex-wrap gap-x-3 gap-y-1">
                    <label v-for="s in ALL" :key="s" class="flex items-center gap-1.5 text-xs">
                        <Checkbox :model-value="scopes.includes(s)" @update:model-value="(v) => toggleScope(s, v)" />
                        {{ t(`settings.tokens.scope.${s}`) }}
                    </label>
                </div>
            </fieldset>
        </form>

        <div v-if="secret" class="space-y-1 rounded-lg border border-accent-blue/40 bg-accent-blue/5 p-3">
            <p class="text-xs font-medium">{{ t("settings.tokens.secretTitle") }}</p>
            <p class="text-xs text-muted-foreground">{{ t("settings.tokens.secretHint") }}</p>
            <div class="flex items-center gap-2">
                <code class="min-w-0 flex-1 truncate rounded bg-muted px-2 py-1 font-mono text-xs">{{ secret }}</code>
                <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('shell.common.copy')" @click="copyText(secret)"><Copy class="size-3.5" /></TooltipButton>
            </div>
            <p class="pt-1 text-xs text-muted-foreground">{{ t("settings.tokens.exportHint") }}</p>
            <div class="flex items-center gap-2">
                <code class="min-w-0 flex-1 truncate rounded bg-muted px-2 py-1 font-mono text-xs">export {{ TOKEN_ENV }}={{ secret }}</code>
                <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('shell.common.copy')" @click="copyText(`export ${TOKEN_ENV}=${secret}`)"><Copy class="size-3.5" /></TooltipButton>
            </div>
            <AgentGuideLink class="pt-1" />
        </div>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>

        <p v-if="!tokens.length" class="text-xs text-muted-foreground">{{ t("settings.tokens.none") }}</p>
        <ul v-else class="divide-y rounded-lg border">
            <li v-for="tok in tokens" :key="tok.id" class="px-3 py-2">
                <div class="flex items-center gap-3">
                    <div class="min-w-0 flex-1">
                        <p class="text-sm font-medium" :class="tok.revoked_at && 'line-through text-muted-foreground'">{{ tok.name }}</p>
                        <p class="text-xs text-muted-foreground">
                            <span class="font-mono">sqa_pat_{{ tok.prefix }}_…</span> · {{ tok.scopes.map((s) => t(`settings.tokens.scope.${s}`)).join(", ") }} ·
                            {{ tok.last_used_at ? t("settings.tokens.lastUsed", { when: formatDateTime(tok.last_used_at, locale) }) : t("settings.tokens.never") }}
                        </p>
                    </div>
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
