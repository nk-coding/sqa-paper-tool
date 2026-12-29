<script setup lang="ts">
/**
 * The *Sources* tab of the evidence dialog (Verify key A, a claim card's "add evidence"): the project's
 * sources as rows (filter, ↑/↓, Enter); beside them the chosen one in its viewer in pick mode; *Attach* adds the selection's address (`src:<key>@<version>#<selector>`), or the whole source.
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Paperclip } from "@lucide/vue";
import PickerPanes from "@/components/common/PickerPanes.vue";
import { Button } from "@/components/ui/button";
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
    <PickerPanes :empty="!chosen" :hint="t('sources.picker.choose')" data-source-picker>
        <template #list>
            <Input v-model="q" class="h-8 shrink-0 text-xs md:text-xs" :placeholder="t('sources.filter')" :aria-label="t('sources.filter')" data-picker-search />
            <p v-if="store.error" class="text-xs text-destructive">{{ store.error }}</p>
            <p v-else-if="!rows.length" class="px-1 text-xs text-muted-foreground">{{ store.sources.length ? t("sources.noMatch") : t("sources.picker.none") }}</p>
            <ul v-else ref="list" class="min-h-0 divide-y divide-border overflow-y-auto rounded-md border">
                <li v-for="s in rows" :key="s.id">
                    <button
                        type="button"
                        class="row-focus flex w-full items-center gap-2 px-2.5 py-1.5 text-left text-xs hover:bg-accent"
                        :class="s.id === chosen?.id && 'bg-accent'"
                        :aria-current="s.id === chosen?.id"
                        data-row
                        :data-pick-source="s.key"
                        @click="choose(s)"
                    >
                        <component :is="kindIcon(s.kind)" class="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
                        <SourceName :source="s" class="min-w-0 flex-1" />
                        <SourcePills :source="s" :only="['version', 'confidential']" />
                    </button>
                </li>
            </ul>
        </template>
        <template #preview>
            <SourceStage v-if="ctx.api.value && chosen?.head" :key="chosen.id" :api="ctx.api.value" :source="chosen" :version="chosen.head.version" head :selector="selector" mode="pick" @select="(s) => (selector = s)" />
        </template>
        <template #actions>
            <p class="line-clamp-2 min-w-0 flex-1 text-xs text-muted-foreground phone:basis-full">
                <span v-if="selector" class="font-mono" data-pick-selector>{{ selector }}</span>
                <template v-else-if="chosen">{{ t("sources.picker.hint") }}</template>
            </p>
            <Button size="sm" variant="ghost" :disabled="!chosen" data-pick-whole @click="attach(true)">{{ t("sources.picker.whole") }}</Button>
            <Button size="sm" :disabled="!selector" data-pick-attach @click="attach()"><Paperclip />{{ t("sources.picker.attach") }}</Button>
        </template>
    </PickerPanes>
</template>
