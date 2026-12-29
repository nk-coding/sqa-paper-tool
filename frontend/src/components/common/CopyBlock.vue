<script setup lang="ts">
/** Commands of several lines with a copy button; the text stays selectable where the clipboard is refused. */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { Check, Copy } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { copyText } from "@/lib/paper";

const props = defineProps<{ value: string; label: string }>();
const { t } = useI18n();
const copied = ref(false);

async function copy() {
    if (!(await copyText(props.value))) return;
    copied.value = true;
    window.setTimeout(() => (copied.value = false), 1500);
}
</script>

<template>
    <div class="flex items-start gap-1 rounded-md bg-muted" role="group" :aria-label="label">
        <pre class="min-w-0 flex-1 select-text overflow-x-auto px-2 py-1.5 font-mono text-[11px] leading-relaxed" data-copy-block>{{ value }}</pre>
        <TooltipButton variant="ghost" size="icon-sm" :tooltip="copied ? t('shell.common.copied') : t('shell.common.copy')" @click="copy">
            <component :is="copied ? Check : Copy" class="size-3.5" />
        </TooltipButton>
    </div>
</template>
