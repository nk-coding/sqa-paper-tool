<script setup lang="ts">
/**
 * "Link to claim…" for a viewer's selection: the project's claims as rows (the passage, its file; a
 * filter; ↑/↓, Enter) and the chosen one gets the selection's address as evidence. Editors only (as
 * linking claims in the editor); share-link guests never.
 */
import { computed, inject, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Link2 } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { EDITOR_CTX } from "@/components/editor/context";
import { errorText } from "@/lib/api";
import { createAnnotationsApi } from "@/lib/annotations/api";
import type { Claim } from "@/lib/annotations/types";
import { focusRow, rowsOf, useRowListKeys } from "@/lib/rowList";

const MAX_ROWS = 100;
const props = defineProps<{ address: string }>();
const emit = defineEmits<{ linked: [claim: Claim] }>();
const { t } = useI18n();
const ctx = inject(EDITOR_CTX, null);
const open = ref(false);
const q = ref("");
const claims = ref<Claim[]>([]);
const busy = ref(false);
const error = ref<string | null>(null);
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);
const api = () => createAnnotationsApi(ctx!);

watch(open, async (o) => {
    if (!o || !ctx) return;
    q.value = "";
    error.value = null;
    try {
        claims.value = (await api().claims.list()).filter((c) => c.anchor.state !== "orphaned");
    } catch (err) {
        error.value = errorText(err);
    }
    await nextTick();
    const first = list.value ? rowsOf(list.value)[0] : null;
    if (first && !q.value) focusRow(first);
});

const rows = computed(() => {
    const needle = q.value.trim().toLowerCase();
    return claims.value.filter((c) => !needle || `${c.anchor.quote} ${c.anchor.path ?? ""}`.toLowerCase().includes(needle)).slice(0, MAX_ROWS);
});

async function link(c: Claim) {
    busy.value = true;
    error.value = null;
    try {
        emit("linked", await api().claims.addEvidence(c.id, props.address));
        open.value = false;
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}
</script>

<template>
    <Popover v-model:open="open">
        <PopoverTrigger as-child>
            <Button size="xs" variant="outline" data-source-link-claim><Link2 />{{ t("sources.selection.link") }}</Button>
        </PopoverTrigger>
        <PopoverContent align="start" class="w-96 p-0 text-xs" data-link-claim>
            <div class="space-y-1.5 border-b border-border bg-panel-header p-2">
                <p class="font-medium">{{ t("sources.selection.linkTitle") }}</p>
                <Input v-model="q" class="h-7 text-xs md:text-xs" :placeholder="t('sources.selection.linkFilter')" :aria-label="t('sources.selection.linkFilter')" />
            </div>
            <p v-if="error" class="px-3 py-1.5 text-destructive">{{ error }}</p>
            <p v-else-if="!rows.length" class="px-3 py-2 text-muted-foreground">{{ t("sources.selection.noClaims") }}</p>
            <ul ref="list" class="max-h-72 divide-y divide-border overflow-auto">
                <li v-for="c in rows" :key="c.id">
                    <button type="button" class="row-focus block w-full px-3 py-1.5 text-left hover:bg-accent/50 disabled:opacity-50" :disabled="busy" data-row :data-link-claim-row="c.id" @click="link(c)">
                        <span class="line-clamp-2">{{ c.anchor.quote }}</span>
                        <span class="block truncate font-mono text-[11px] text-muted-foreground">{{ c.anchor.path }}</span>
                    </button>
                </li>
            </ul>
        </PopoverContent>
    </Popover>
</template>
