<script setup lang="ts">
/**
 * The *Elements* list of an HTML artefact: every citable element (key, tag, a *generated* pill for keys
 * the server made up, its static text = what the checker judges), windowed (a page may have 10 000).
 * Choosing a row emits its key; the chosen element is marked and kept in view (Verify's focus mode).
 */
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Input } from "@/components/ui/input";
import { TooltipHint } from "@/components/ui/tooltip";
import { filterElements, type ArtefactElement } from "@/lib/sources/artefact";
import { useRowListKeys } from "@/lib/rowList";
import { useRowWindow } from "@/lib/rowWindow";

const props = defineProps<{ elements: ArtefactElement[]; truncated: boolean; chosen: string | null; readOnly: boolean }>();
const emit = defineEmits<{ choose: [key: string] }>();
const { t } = useI18n();
const q = ref("");
const scroller = ref<HTMLElement | null>(null);
const list = ref<HTMLElement | null>(null);
const shown = computed(() => filterElements(props.elements, q.value));
const view = useRowWindow(scroller, () => shown.value.length, { rowHeight: 45, rowSelector: "[data-artefact-element]", border: 1 });
const rows = computed(() => shown.value.slice(view.win.value.from, view.win.value.to));
useRowListKeys(list);

/** Keep the chosen element in view (it may be far down a long page). */
watch(() => [props.chosen, shown.value] as const, async ([key]) => {
    if (!key) return;
    await nextTick();
    view.reveal(shown.value.findIndex((e) => e.key === key));
}, { immediate: true, flush: "post" });
</script>

<template>
    <section class="flex flex-col" :aria-label="t('sources.html.elements')" data-artefact-elements>
        <div class="flex h-9 shrink-0 items-center gap-2 px-2">
            <TooltipHint :text="t('sources.html.elementsHint')">
                <span class="shrink-0 text-[11px] font-medium text-muted-foreground">{{ t("sources.html.elements") }}</span>
            </TooltipHint>
            <Input v-model="q" class="h-7 px-2 text-xs md:text-xs" :placeholder="t('sources.html.filter')" :aria-label="t('sources.html.filter')" data-artefact-filter />
        </div>
        <p v-if="truncated" class="shrink-0 px-2 pb-1 text-[11px] text-accent-amber" data-artefact-truncated>{{ t("sources.html.truncated") }}</p>
        <div ref="scroller" class="min-h-0 flex-1 overflow-auto">
            <p v-if="!elements.length" class="p-3 text-xs text-muted-foreground">{{ t("sources.html.noElements") }}</p>
            <p v-else-if="!shown.length" class="p-3 text-xs text-muted-foreground">{{ t("sources.html.noMatch") }}</p>
            <ul v-else ref="list" class="divide-y divide-border/60">
                <li class="border-0" aria-hidden="true" :style="{ height: `${view.win.value.before}px` }" />
                <li
                    v-for="e in rows"
                    :key="e.key"
                    class="group row-focus relative px-2 py-1"
                    :class="e.key === chosen ? 'bg-accent' : !readOnly && 'hover:bg-accent/60'"
                    :aria-current="e.key === chosen ? 'true' : undefined"
                    :data-artefact-element="e.key"
                    data-row
                >
                    <button
                        type="button"
                        class="block w-full text-left outline-none after:absolute after:inset-0 after:content-['']"
                        :class="readOnly && 'cursor-default'"
                        :aria-label="t('sources.html.cite', { key: e.key })"
                        data-row-main
                        @click="!readOnly && emit('choose', e.key)"
                    >
                        <span class="flex items-center gap-1.5 text-[11px] leading-4">
                            <span class="min-w-0 truncate font-mono font-medium">{{ e.key }}</span>
                            <span class="shrink-0 font-mono text-muted-foreground">&lt;{{ e.tag }}&gt;</span>
                            <TooltipHint v-if="e.generated" :text="t('sources.html.generatedHint')">
                                <span class="relative z-10 inline-flex shrink-0 items-center rounded-full bg-muted px-1.5 text-[10px] leading-4 text-muted-foreground" data-artefact-generated>
                                    {{ t("sources.html.generated") }}
                                </span>
                            </TooltipHint>
                        </span>
                        <span v-if="e.chars > 0" class="block truncate text-xs leading-5" data-artefact-text>{{ e.text }}</span>
                        <span v-else class="block truncate text-xs leading-5 text-muted-foreground italic" data-artefact-script-only>{{ t("sources.html.scriptOnly") }}</span>
                    </button>
                </li>
                <li class="border-0" aria-hidden="true" :style="{ height: `${view.win.value.after}px` }" />
            </ul>
        </div>
    </section>
</template>
