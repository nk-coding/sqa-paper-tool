<script setup lang="ts">
/**
 * The guide for agents that the server itself serves (`<app>/api/v1/agent/guide`: any agent token or
 * a signed-in user; docs/develop/agent-api.md, "The guide for agents"): its address to open or hand
 * to an agent. Built from `appRoot()`, so it keeps the app's path prefix; needs no docs site.
 */
import { useI18n } from "vue-i18n";
import { Copy } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { agentGuideUrl } from "@/lib/agentClients";
import { appRoot } from "@/lib/basePath";
import { copyText } from "@/lib/paper";

const { t } = useI18n();
const url = agentGuideUrl(appRoot());
</script>

<template>
    <div class="space-y-1">
        <p class="text-xs text-muted-foreground">{{ t("settings.tokens.guide.hint") }}</p>
        <div class="flex items-center gap-2">
            <a
                data-testid="agent-guide-link"
                :href="url"
                target="_blank"
                rel="noopener"
                class="min-w-0 flex-1 truncate rounded bg-muted px-2 py-1 font-mono text-xs underline-offset-2 hover:underline"
            >{{ url }}</a>
            <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('shell.common.copy')" @click="copyText(url)"><Copy class="size-3.5" /></TooltipButton>
        </div>
    </div>
</template>
