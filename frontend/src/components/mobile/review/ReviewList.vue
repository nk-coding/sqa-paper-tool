<script setup lang="ts">
/** The Review rows as a list (rows with dividers, the list keyboard of lib/rowList.ts); a row opens its item's sheet. */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { useAnnotationsStore } from "@/lib/annotations/store";
import type { MarginEntry } from "@/lib/annotations/marginEntries";
import { useRowListKeys } from "@/lib/rowList";
import ReviewRow from "./ReviewRow.vue";

defineProps<{ rows: readonly MarginEntry[]; pathOf: (fileId: string | null) => string }>();
const emit = defineEmits<{ opened: [] }>();
const { t } = useI18n();
const store = useAnnotationsStore();
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

function open(e: MarginEntry) {
    emit("opened");
    store.focusItem(e.kind, e.key, false);
}
</script>

<template>
    <p v-if="!rows.length" class="px-4 py-10 text-center text-sm text-muted-foreground" data-review-empty>{{ t("mobile.review.empty") }}</p>
    <ul v-else ref="list" class="divide-y divide-border/60" data-review-list>
        <li v-for="e in rows" :key="e.key"><ReviewRow :entry="e" :path="pathOf(e.item.anchor.file_id)" @open="open(e)" /></li>
    </ul>
</template>
