<script setup lang="ts">
/**
 * "Connect an agent (MCP)" in project settings → Agent tokens: one pill per client (Claude Code,
 * Codex, Cursor, OpenCode, Pi, Other), each with its config for this server's `/mcp`, the file it
 * goes into, the one-line CLI command where the client has one, the in-app guide for agents
 * (AgentGuideLink) and, when a docs site is configured (VITE_DOCS_URL), the client's setup page. The
 * snippets come from `lib/agentClients.ts` and read the token from `SQA_PAPERS_TOKEN`, never a secret.
 * The last chosen client is remembered in this browser.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useStorage } from "@vueuse/core";
import { Copy } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AGENT_CLIENTS, DEFAULT_AGENT_CLIENT, agentClient, agentClientDocsUrl, isAgentClientId, type AgentClientId } from "@/lib/agentClients";
import { copyText } from "@/lib/paper";
import { STORAGE_KEYS } from "@/lib/storageKeys";
import { appRoot } from "@/lib/basePath";
import AgentGuideLink from "./AgentGuideLink.vue";

const { t } = useI18n();
const stored = useStorage<string>(STORAGE_KEYS.agentClient, DEFAULT_AGENT_CLIENT);
const choice = computed<AgentClientId>({
    get: () => (isAgentClientId(stored.value) ? stored.value : DEFAULT_AGENT_CLIENT),
    set: (v) => (stored.value = v),
});
const client = computed(() => agentClient(choice.value));
const base = appRoot(); // origin + path prefix: the MCP and REST endpoints live under it
const config = computed(() => client.value.config(base));
const command = computed(() => client.value.command?.(base) ?? null);
const docsBase = (import.meta.env.VITE_DOCS_URL as string | undefined) ?? "";
const docsUrl = computed(() => (docsBase ? agentClientDocsUrl(docsBase, choice.value) : null));

const fileHint = computed(() => {
    const { project, user } = client.value.files;
    if (project && user) return t("settings.tokens.connect.fileBoth", { project, user });
    if (project) return t("settings.tokens.connect.fileProject", { project });
    return t("settings.tokens.connect.other");
});

/** Product names stay as they are; only "Other" is translated. */
function label(id: AgentClientId): string {
    return id === "other" ? t("settings.tokens.connect.otherLabel") : agentClient(id).label;
}
function onTab(v: string | number) {
    if (isAgentClientId(v)) choice.value = v;
}
</script>

<template>
    <div class="space-y-2">
        <div>
            <h3 class="text-xs font-semibold">{{ t("settings.tokens.connect.title") }}</h3>
            <p class="text-xs text-muted-foreground">{{ t("settings.tokens.connect.hint") }}</p>
        </div>
        <Tabs :model-value="choice" @update:model-value="onTab">
            <TabsList class="flex-wrap" :aria-label="t('settings.tokens.connect.client')">
                <TabsTrigger v-for="c in AGENT_CLIENTS" :key="c.id" :value="c.id">{{ label(c.id) }}</TabsTrigger>
            </TabsList>
        </Tabs>
        <p class="text-xs text-muted-foreground">
{{ fileHint }}
        </p>
        <div class="flex items-start gap-1">
            <pre data-testid="agent-config" class="min-w-0 flex-1 overflow-auto rounded-md bg-muted p-2 font-mono text-[11px]">{{ config }}</pre>
            <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('shell.common.copy')" @click="copyText(config)"><Copy class="size-3.5" /></TooltipButton>
        </div>
        <template v-if="command">
            <p class="text-xs text-muted-foreground">{{ t("settings.tokens.connect.command") }}</p>
            <div class="flex items-start gap-1">
                <pre class="min-w-0 flex-1 overflow-auto rounded-md bg-muted p-2 font-mono text-[11px]">{{ command }}</pre>
                <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('shell.common.copy')" @click="copyText(command)"><Copy class="size-3.5" /></TooltipButton>
            </div>
        </template>
        <AgentGuideLink />
        <p v-if="docsUrl" class="text-xs text-muted-foreground">
            <a :href="docsUrl" target="_blank" rel="noopener" class="underline underline-offset-2 hover:text-foreground">{{ t("settings.tokens.connect.docs", { client: label(client.id) }) }}</a>
        </p>
    </div>
</template>
