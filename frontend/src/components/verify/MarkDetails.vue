<script setup lang="ts">
/**
 * A needs-evidence mark in the Verify queue (desktop details strip, phone claim tab): its note, who set it
 * (a member, an agent token or the project chat) and when; with `hint` what can be done (A, D).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { formatDateTime } from "@/lib/format";
import type { UnsupportedStatement } from "@/lib/annotations/types";

const props = defineProps<{ item: UnsupportedStatement; hint?: boolean }>();
const { t, locale } = useI18n();
const by = computed(() => {
    const { set_by: who, written_via: via, created_at: at } = props.item;
    return [
        who ? t("annotations.verify.markedBy", { name: who.display_name }) : null,
        via !== "user" ? t(`annotations.verify.markedVia.${via}`) : null,
        formatDateTime(at, locale.value),
    ].filter(Boolean).join(" · ");
});
</script>

<template>
    <div class="rounded-md bg-accent-amber/10 px-3 py-2" data-verify-statement>
        <p class="font-medium">{{ t("annotations.verify.statement") }}</p>
        <p v-if="item.note" class="mt-0.5 whitespace-pre-wrap break-words" data-verify-mark-note>{{ item.note }}</p>
        <p v-if="by" class="mt-0.5 text-muted-foreground" data-verify-mark-by>{{ by }}</p>
        <p v-if="hint" class="mt-0.5 text-muted-foreground">{{ t("annotations.verify.statementHint") }}</p>
    </div>
</template>
