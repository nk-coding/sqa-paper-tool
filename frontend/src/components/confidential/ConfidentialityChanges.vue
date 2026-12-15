<script setup lang="ts">
/**
 * Project settings, General, for the owner: the latest flips of the confidential flag of papers and
 * sources (ADR 3 §3: editors may un-flag, the owner sees who did). Rows with dividers, newest first.
 */
import { onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Lock, LockOpen } from "@lucide/vue";
import { errorText } from "@/lib/api";
import { personName } from "@/lib/annotations/display";
import { formatDateTime } from "@/lib/format";
import { projectsApi } from "@/lib/writing/api";
import type { ConfidentialityChange } from "@/lib/writing/types";

const props = defineProps<{ projectId: string }>();
const { t, locale } = useI18n();
const rows = ref<ConfidentialityChange[]>([]);
const error = ref<string | null>(null);

async function load() {
    error.value = null;
    try {
        rows.value = await projectsApi.confidentialityChanges(props.projectId);
    } catch (err) {
        error.value = errorText(err);
    }
}
onMounted(load);
watch(() => props.projectId, load);
</script>

<template>
    <section class="space-y-2" data-testid="confidentiality-changes">
        <h2 class="text-sm font-semibold">{{ t("library.changes.title") }}</h2>
        <p class="max-w-lg text-xs text-muted-foreground">{{ t("library.changes.intro") }}</p>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
        <p v-else-if="!rows.length" class="text-xs text-muted-foreground">{{ t("library.changes.empty") }}</p>
        <ul v-else class="divide-y rounded-lg border">
            <li v-for="(c, i) in rows" :key="`${c.at}-${i}`" class="flex items-center gap-2 px-3 py-1.5 text-xs" data-confidentiality-change>
                <Lock v-if="c.confidential" class="size-3.5 shrink-0 text-muted-foreground" />
                <LockOpen v-else class="size-3.5 shrink-0 text-muted-foreground" />
                <span class="shrink-0 text-muted-foreground">{{ t(`library.changes.${c.kind}`) }}</span>
                <span class="min-w-0 flex-1 truncate">{{ c.label || "–" }}</span>
                <span class="shrink-0">{{ t(c.confidential ? "library.changes.confidential" : "library.changes.open") }}</span>
                <span class="shrink-0 text-muted-foreground">{{ personName(c.by) || "–" }} · {{ formatDateTime(c.at, locale) }}</span>
            </li>
        </ul>
    </section>
</template>
