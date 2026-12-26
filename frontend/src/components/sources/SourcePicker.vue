<script setup lang="ts">
/**
 * The *Sources* tab of the evidence picker (Verify key A, a claim card's "add manually"): the project's
 * sources as rows (filter, ↑/↓, Enter); a chosen source opens in its viewer in pick mode, and *Attach*
 * adds the selection's address (`src:<key>@<version>#<selector>`), or the whole source.
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { ArrowLeft, Paperclip } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useRowListKeys } from "@/lib/rowList";
import { sourceAddress } from "@/lib/sources/address";
import type { SourceBrief } from "@/lib/sources/types";
import { useSources } from "./context";
import { kindIcon } from "./kinds";
import SourceName from "./SourceName.vue";
import SourcePills from "./SourcePills.vue";
import SourceStage from "./SourceStage.vue";

const emit = defineEmits<{ attach: [address: string] }>();
const { t } = useI18n();
const { ctx, store } = useSources();
const q = ref("");
const chosen = ref<SourceBrief | null>(null);
const selector = ref("");
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

const rows = computed(() => {
    const needle = q.value.trim().toLowerCase();
    return store.sources.filter((s) => !!s.head && (!needle || [s.name, s.detail, s.key, s.path].some((x) => x?.toLowerCase().includes(needle))));
});

function choose(s: SourceBrief) {
    chosen.value = s;
    selector.value = "";
}
function attach(whole = false) {
    const s = chosen.value;
    if (!s?.head) return;
    emit("attach", sourceAddress(s.key, s.head.version, whole ? "" : selector.value));
}
</script>

<template>
    <div class="space-y-1.5" data-source-picker>
        <template v-if="!chosen">
            <Input v-model="q" class="h-7 text-xs md:text-xs" :placeholder="t('sources.filter')" :aria-label="t('sources.filter')" />
            <p v-if="store.error" class="text-xs text-destructive">{{ store.error }}</p>
            <p v-else-if="!rows.length" class="px-1 text-xs text-muted-foreground">{{ store.sources.length ? t("sources.noMatch") : t("sources.picker.none") }}</p>
            <ul ref="list" class="max-h-56 divide-y divide-border overflow-y-auto rounded-md border">
                <li v-for="s in rows" :key="s.id">
                    <button type="button" class="row-focus flex w-full items-center gap-2 px-2 py-1 text-left text-xs hover:bg-accent" data-row :data-pick-source="s.key" @click="choose(s)">
                        <component :is="kindIcon(s.kind)" class="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
                        <SourceName :source="s" class="min-w-0 flex-1" />
                        <SourcePills :source="s" :only="['version', 'confidential']" />
                    </button>
                </li>
            </ul>
        </template>
        <template v-else-if="ctx.api.value && chosen.head">
            <div class="flex items-center gap-1">
                <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('sources.picker.back')" @click="chosen = null"><ArrowLeft /></TooltipButton>
                <component :is="kindIcon(chosen.kind)" class="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
                <SourceName :source="chosen" class="min-w-0 flex-1 text-xs font-medium" />
                <span class="font-mono text-[11px] text-muted-foreground" data-pick-selector>{{ selector || t("sources.evidence.whole") }}</span>
            </div>
            <div class="h-64 overflow-hidden rounded-md border">
                <SourceStage :api="ctx.api.value" :source="chosen" :version="chosen.head.version" head :selector="selector" mode="pick" @select="(s) => (selector = s)" />
            </div>
            <p class="text-[11px] text-muted-foreground">{{ t("sources.picker.hint") }}</p>
            <div class="flex justify-end gap-1.5">
                <Button size="xs" variant="ghost" data-pick-whole @click="attach(true)">{{ t("sources.picker.whole") }}</Button>
                <Button size="xs" :disabled="!selector" data-pick-attach @click="attach()"><Paperclip />{{ t("sources.picker.attach") }}</Button>
            </div>
        </template>
    </div>
</template>
