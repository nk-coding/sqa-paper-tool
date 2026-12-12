<script setup lang="ts">
/** A read-only value (URL, clone command) with a copy button. */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { Check, Copy } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const props = defineProps<{ value: string; label?: string }>();
const { t } = useI18n();
const copied = ref(false);

async function copy() {
    try {
        await navigator.clipboard.writeText(props.value);
        copied.value = true;
        window.setTimeout(() => (copied.value = false), 1500);
    } catch {
        /* clipboard refused (insecure context): the field stays selectable */
    }
}
</script>

<template>
    <div class="flex items-center gap-1">
        <Input :model-value="value" readonly class="h-8 font-mono text-xs md:text-xs" :aria-label="label" @focus="($event.target as HTMLInputElement).select()" />
        <TooltipButton variant="ghost" size="icon-sm" :tooltip="copied ? t('shell.common.copied') : t('shell.common.copy')" @click="copy">
            <component :is="copied ? Check : Copy" class="size-3.5" />
        </TooltipButton>
    </div>
</template>
