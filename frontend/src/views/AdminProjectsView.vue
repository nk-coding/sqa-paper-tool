<script setup lang="ts">
/**
 * Admin → Projects: every project's resource demands as rows (docs/develop/deployment.md "Project usage
 * overview"). A project is only its three-character title prefix and its owner (the server truncates).
 * Columns sort on click (again: reverse); the totals row sums every project plus calls without one;
 * its storage is what the server really uses (a file several projects hold counts once), the sum below it.
 */
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { ArrowDown, ArrowUp } from "@lucide/vue";
import AdminTabs from "@/components/admin/AdminTabs.vue";
import {
    SORT_KEYS, formatBytes, formatCount, formatDuration, loadUsage, quotaPercent, sortRows, totals,
    type LlmFigures, type ModelTokens, type SortKey, type UsageOverview,
} from "@/components/admin/projectUsage";
import AppHeader from "@/components/layout/AppHeader.vue";
import PageShell from "@/components/layout/PageShell.vue";
import { Button } from "@/components/ui/button";
import { errorText } from "@/lib/api";

const { t, locale } = useI18n();
const data = ref<UsageOverview | null>(null);
const error = ref<string | null>(null);
const sortKey = ref<SortKey>("storage");
const ascending = ref(false);

const GRID = "grid grid-cols-[minmax(9rem,1.3fr)_repeat(6,minmax(7.5rem,1fr))] gap-x-4 px-3";
const days = computed(() => data.value?.window_days ?? 30);
const rows = computed(() => (data.value ? sortRows(data.value.projects, sortKey.value, ascending.value) : []));
const sum = computed(() => (data.value ? totals(data.value) : null));
const note = computed(() => t("settings.admin.usage.note", {
    days: days.value, minutes: Math.round((data.value?.git_cache_seconds ?? 300) / 60),
}));

function label(key: SortKey): string {
    return t(`settings.admin.usage.${key}`, { days: days.value });
}
function sortBy(key: SortKey) {
    if (sortKey.value === key) ascending.value = !ascending.value;
    else [sortKey.value, ascending.value] = [key, false];
}
const bytes = (n: number) => formatBytes(n, locale.value);
const count = (n: number) => formatCount(n, locale.value);
function inOut(prompt: number, completion: number): string {
    return t("settings.admin.usage.inOut", { in: count(prompt), out: count(completion) });
}
function models(llm: LlmFigures, recent: boolean): string[] {
    const pick = (m: ModelTokens) => (recent ? [m.prompt_30d, m.completion_30d] : [m.prompt, m.completion]);
    return llm.models.filter((m) => pick(m)[0] + pick(m)[1] > 0).map((m) => t("settings.admin.usage.model", {
        model: m.model, in: count(pick(m)[0]), out: count(pick(m)[1]),
    }));
}
function ofQuota(used: number, maxMb: number): string {
    return t("settings.admin.usage.ofQuota", { percent: quotaPercent(used, maxMb), max: bytes(maxMb * 1024 * 1024) });
}

onMounted(async () => {
    try {
        data.value = await loadUsage();
    } catch (err) {
        error.value = errorText(err);
    }
});
</script>

<template>
    <PageShell>
        <template #header>
            <AppHeader :note="data ? note : undefined"><template #title><AdminTabs /></template></AppHeader>
        </template>
        <p v-if="error" class="px-3 py-2 text-xs text-destructive">{{ error }}</p>
        <div v-else-if="data" class="min-h-0 flex-1 overflow-auto">
            <div class="min-w-[64rem]">
                <div :class="[GRID, 'sticky top-0 z-(--z-sticky) border-b bg-panel-header py-1 text-xs text-muted-foreground']">
                    <span class="self-center">{{ t("settings.admin.usage.project") }}</span>
                    <Button
                        v-for="key in SORT_KEYS"
                        :key="key"
                        variant="ghost"
                        size="sm"
                        class="h-7 justify-start px-1 text-xs font-normal"
                        :class="sortKey === key && 'text-foreground'"
                        :aria-label="t('settings.admin.usage.sortBy', { column: label(key) })"
                        :aria-pressed="sortKey === key"
                        @click="sortBy(key)"
                    >
                        <span class="truncate">{{ label(key) }}</span>
                        <component :is="ascending ? ArrowUp : ArrowDown" v-if="sortKey === key" class="size-3.5" />
                    </Button>
                </div>
                <p v-if="!rows.length" class="px-3 py-4 text-sm text-muted-foreground">{{ t("settings.admin.usage.empty") }}</p>
                <ul class="divide-y">
                    <li v-for="(row, i) in rows" :key="i" :class="[GRID, 'py-2 text-xs tabular-nums']">
                        <div class="min-w-0">
                            <p class="text-sm font-medium">{{ row.title_prefix }}</p>
                            <p class="truncate text-muted-foreground">
                                {{ row.owner.display_name || row.owner.username }}
                                <span class="font-mono">{{ row.owner.username }}</span>
                            </p>
                        </div>
                        <div class="min-w-0">
                            <p class="text-sm">{{ bytes(row.storage.bytes) }}</p>
                            <p class="text-muted-foreground">{{ ofQuota(row.storage.bytes, data.quota.project_max_mb) }}</p>
                            <p class="text-muted-foreground">{{ t("settings.admin.usage.files", { n: row.storage.files }) }}</p>
                            <p v-if="row.storage.paper_files" class="text-muted-foreground">
                                {{ t("settings.admin.usage.papers", { size: bytes(row.storage.paper_bytes), n: row.storage.paper_files }) }}
                            </p>
                        </div>
                        <div class="min-w-0">
                            <p class="text-sm">{{ bytes(row.git_bytes) }}</p>
                            <p class="text-muted-foreground">{{ ofQuota(row.git_bytes, data.quota.git_repo_max_mb) }}</p>
                        </div>
                        <div class="min-w-0">
                            <p class="text-sm">{{ inOut(row.llm.prompt_30d, row.llm.completion_30d) }}</p>
                            <p v-for="line in models(row.llm, true)" :key="line" class="truncate text-muted-foreground">{{ line }}</p>
                        </div>
                        <div class="min-w-0">
                            <p class="text-sm">{{ inOut(row.llm.prompt, row.llm.completion) }}</p>
                            <p v-for="line in models(row.llm, false)" :key="line" class="truncate text-muted-foreground">{{ line }}</p>
                        </div>
                        <div class="min-w-0">
                            <p class="text-sm">{{ row.builds.count_30d }}</p>
                            <p class="text-muted-foreground">{{ t("settings.admin.usage.buildTime", { time: formatDuration(row.builds.ms_total, locale) }) }}</p>
                        </div>
                        <div class="min-w-0">
                            <p class="text-sm">{{ t("settings.admin.usage.calls", { n: count(row.agents.calls_30d) }) }}</p>
                            <p class="text-muted-foreground">{{ t("settings.admin.usage.chars", { n: count(row.agents.chars_30d) }) }}</p>
                        </div>
                    </li>
                </ul>
                <div v-if="sum && rows.length" :class="[GRID, 'border-t bg-panel-header py-2 text-xs tabular-nums']">
                    <p class="text-sm font-medium">{{ t("settings.admin.usage.totals") }}</p>
                    <div>
                        <p class="text-sm" data-usage-disk>{{ t("settings.admin.usage.onDisk", { size: bytes(data.disk.blob_bytes + data.disk.database_bytes) }) }}</p>
                        <p class="text-muted-foreground">{{ t("settings.admin.usage.storedFiles", { size: bytes(data.disk.blob_bytes) }) }}</p>
                        <p class="text-muted-foreground">{{ t("settings.admin.usage.database", { size: bytes(data.disk.database_bytes) }) }}</p>
                        <p class="text-muted-foreground" data-usage-sum>
                            {{ t("settings.admin.usage.summed", { size: bytes(sum.storage.bytes + sum.storage.paper_bytes) }) }}
                        </p>
                    </div>
                    <p class="text-sm">{{ bytes(sum.git_bytes) }}</p>
                    <div>
                        <p class="text-sm">{{ inOut(sum.llm.prompt_30d, sum.llm.completion_30d) }}</p>
                        <p v-for="line in models(sum.llm, true)" :key="line" class="truncate text-muted-foreground">{{ line }}</p>
                    </div>
                    <div>
                        <p class="text-sm">{{ inOut(sum.llm.prompt, sum.llm.completion) }}</p>
                        <p v-if="data.unattributed_llm.prompt + data.unattributed_llm.completion" class="text-muted-foreground">
                            {{ t("settings.admin.usage.unattributed", { n: count(data.unattributed_llm.prompt + data.unattributed_llm.completion) }) }}
                        </p>
                    </div>
                    <div>
                        <p class="text-sm">{{ sum.builds.count_30d }}</p>
                        <p class="text-muted-foreground">{{ t("settings.admin.usage.buildTime", { time: formatDuration(sum.builds.ms_total, locale) }) }}</p>
                    </div>
                    <div>
                        <p class="text-sm">{{ t("settings.admin.usage.calls", { n: count(sum.agents.calls_30d) }) }}</p>
                        <p class="text-muted-foreground">{{ t("settings.admin.usage.chars", { n: count(sum.agents.chars_30d) }) }}</p>
                    </div>
                </div>
            </div>
        </div>
        <p v-else class="px-3 py-4 text-sm text-muted-foreground">{{ t("shell.common.loading") }}</p>
    </PageShell>
</template>
