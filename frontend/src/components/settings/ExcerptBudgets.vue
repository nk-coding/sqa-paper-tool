<script setup lang="ts">
/**
 * The lifetime excerpt budgets of the project's confidential papers (ADR 3 §8; owner only): over all
 * time one member's agent tokens get at most a quarter of a confidential paper's text. One row per
 * member and paper with their use since the last reset; "Reset" starts it again (audited on the
 * server). Shown under the agent tokens in the project settings.
 */
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RotateCcw } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { errorText } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { projectApi } from "@/lib/writing/api";
import type { ExcerptBudgetUse } from "@/lib/writing/types";

const props = defineProps<{ projectId: string }>();
const { t, locale } = useI18n();
const api = projectApi(props.projectId);
const rows = ref<ExcerptBudgetUse[]>([]);
const error = ref<string | null>(null);
const busy = ref<string | null>(null);

const keyOf = (r: ExcerptBudgetUse) => `${r.user_id}:${r.paper_id}`;
const percent = (r: ExcerptBudgetUse) => (r.cap > 0 ? Math.min(100, Math.round((100 * r.used) / r.cap)) : 100);

async function load() {
    try {
        rows.value = (await api.excerptBudgets()).usage;
    } catch (err) {
        error.value = errorText(err);
    }
}
async function reset(row: ExcerptBudgetUse) {
    error.value = null;
    busy.value = keyOf(row);
    try {
        await api.resetExcerptBudget(row.user_id, row.paper_id);
        await load();
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = null;
    }
}

onMounted(load);
</script>

<template>
    <section class="space-y-2" data-testid="excerpt-budgets">
        <div>
            <h3 class="text-sm font-semibold">{{ t("settings.tokens.budgets.title") }}</h3>
            <p class="text-xs text-muted-foreground">{{ t("settings.tokens.budgets.hint") }}</p>
        </div>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
        <p v-if="!rows.length" class="text-xs text-muted-foreground">{{ t("settings.tokens.budgets.none") }}</p>
        <ul v-else class="divide-y rounded-lg border">
            <li v-for="r in rows" :key="keyOf(r)" class="flex items-center gap-3 px-3 py-2" data-testid="excerpt-budget-row">
                <div class="min-w-0 flex-1 space-y-0.5">
                    <p class="truncate text-sm">{{ r.paper_title || r.paper_ref }}</p>
                    <p class="text-xs text-muted-foreground">
                        {{ r.display_name || r.username }} ·
                        {{ t("settings.tokens.budgets.used", { used: r.used.toLocaleString(locale), cap: r.cap.toLocaleString(locale), percent: percent(r) }) }} ·
                        {{ formatDateTime(r.last_at, locale) }}
                    </p>
                </div>
                <Button variant="outline" size="sm" :disabled="busy === keyOf(r)" @click="reset(r)">
                    <RotateCcw />{{ t("settings.tokens.budgets.reset") }}
                </Button>
            </li>
        </ul>
    </section>
</template>
