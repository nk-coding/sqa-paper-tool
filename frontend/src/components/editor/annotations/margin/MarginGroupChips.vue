<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import SignoffPill from "@/components/verify/groups/SignoffPill.vue";
import { reviewMargin } from "@/lib/annotations/margin";
import type { ValidationGroup } from "@/lib/annotations/types";

/** The margin's validation-group chips (under its header): one per group with its progress and sign-off;
 *  a click shows only that group's claims, a second click shows everything again. */
defineProps<{ groups: readonly ValidationGroup[] }>();
const { t } = useI18n();
const pick = (id: string) => (reviewMargin.group = reviewMargin.group === id ? null : id);
const chip = (on: boolean) =>
    ["inline-flex h-6 max-w-40 shrink-0 items-center gap-1 rounded-md px-1.5 text-[11px] tabular-nums", on ? "bg-background font-medium text-foreground shadow-xs" : "text-muted-foreground hover:text-foreground"];
</script>

<template>
    <div v-if="groups.length" class="flex h-8 shrink-0 items-center gap-0.5 overflow-x-auto border-b border-border bg-panel-header px-1.5 scrollbar-none" role="toolbar" :aria-label="t('annotations.groups.chips')" data-margin-groups>
        <Tooltip v-for="g in groups" :key="g.id">
            <TooltipTrigger as-child>
                <button type="button" :class="chip(reviewMargin.group === g.id)" :aria-pressed="reviewMargin.group === g.id" :data-margin-group="g.id" @click="pick(g.id)">
                    <span class="min-w-0 truncate">{{ g.name }}</span>
                    <span class="text-muted-foreground">{{ g.progress.verified }}/{{ g.progress.total }}</span>
                    <SignoffPill v-if="g.signoff.status !== 'none'" :status="g.signoff.status" compact class="px-0.5 py-0" />
                </button>
            </TooltipTrigger>
            <TooltipContent>{{ t("annotations.groups.filter") }}: {{ g.name }} · {{ t("annotations.groups.progress", { done: g.progress.verified, total: g.progress.total }) }}</TooltipContent>
        </Tooltip>
    </div>
</template>
