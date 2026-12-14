<script setup lang="ts">
/**
 * "Copy setup for agent": copies the one text an agent sets itself up from (lib/agentSetup.ts) for
 * this token. With `secret` (right after creation) the text holds the token; for an existing token
 * a placeholder with its prefix. `compact` = an icon button with the label as tooltip (token rows).
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { Check, ClipboardCopy } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { agentSetupText } from "@/lib/agentSetup";
import { appRoot } from "@/lib/basePath";
import { copyText } from "@/lib/paper";
import type { TokenScope } from "@/types";

const props = defineProps<{
    token: { prefix: string; scopes: TokenScope[] };
    project: { id: string; title: string; slug: string };
    username: string;
    secret?: string | null;
    cloneUrl?: string | null;
    compact?: boolean;
}>();
const { t } = useI18n();
const copied = ref(false);

async function copy() {
    const text = agentSetupText({
        base: appRoot(),
        project: props.project,
        scopes: props.token.scopes,
        token: props.secret ?? null,
        prefix: props.token.prefix,
        username: props.username,
        cloneUrl: props.cloneUrl,
    });
    if (!(await copyText(text))) return;
    copied.value = true;
    window.setTimeout(() => (copied.value = false), 1500);
}
</script>

<template>
    <TooltipButton
        v-if="compact"
        variant="ghost"
        size="icon-sm"
        data-testid="copy-agent-setup"
        :tooltip="copied ? t('settings.tokens.copiedSetup') : t('settings.tokens.copySetupPlaceholder')"
        @click="copy"
    >
        <component :is="copied ? Check : ClipboardCopy" class="size-3.5" />
    </TooltipButton>
    <Button v-else size="sm" data-testid="copy-agent-setup" @click="copy">
        <component :is="copied ? Check : ClipboardCopy" />{{ copied ? t("settings.tokens.copiedSetup") : t("settings.tokens.copySetup") }}
    </Button>
</template>
