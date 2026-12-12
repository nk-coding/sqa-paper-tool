<script setup lang="ts">
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import { Users } from "@lucide/vue";
import { useRelated } from "@/components/related/context";
import type { Report } from "@/lib/chatTypes";
import { formatDateTime } from "@/lib/format";
import { useRowListKeys } from "@/lib/rowList";
import { useAuthStore } from "@/stores/auth";

/** The project's reports the user wrote or that were shared with them, newest first. */
defineProps<{ reports: Report[]; activeId?: string | null }>();
const { t, locale } = useI18n();
const auth = useAuthStore();
const { to } = useRelated();
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);
</script>

<template>
    <div class="min-h-0 flex-1 overflow-y-auto">
        <p v-if="!reports.length" class="p-4 text-xs text-muted-foreground">{{ t("reports.empty") }}</p>
        <ul ref="list" class="divide-y divide-border">
            <li v-for="r in reports" :key="r.id" class="row-focus" :class="r.id === activeId && 'bg-accent'" data-row>
                <RouterLink
                    :to="to('report', { reportId: r.id })"
                    class="flex items-center gap-2 px-3 py-1.5 hover:bg-accent"
                    :aria-current="r.id === activeId ? 'page' : undefined"
                    data-row-main
                >
                    <div class="min-w-0 flex-1">
                        <p class="truncate text-xs font-medium">{{ r.title }}</p>
                        <p class="truncate text-[11px] text-muted-foreground">
                            {{ t("reports.sourceCount", { n: r.sources?.length ?? 0 }) }} · {{ formatDateTime(r.updated_at, locale) }}
                            <template v-if="r.owner_id !== auth.me?.id"> · {{ t("reports.sharedBy", { name: r.owner_name ?? "?" }) }}</template>
                        </p>
                    </div>
                    <Users v-if="r.shared_all || r.shared_with?.length" class="size-3.5 shrink-0 text-muted-foreground" :aria-label="t('reports.shared')" />
                </RouterLink>
            </li>
        </ul>
    </div>
</template>
