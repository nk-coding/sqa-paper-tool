<script setup lang="ts">
/**
 * One group of open-source parts in *Settings → About*: a row each with name, version and licence. A row
 * opens to its homepage and the licence texts it ships, loaded with the first opening when `loadText` is
 * given.
 */
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronRight, ExternalLink } from "@lucide/vue";
import type { LicensedPart } from "@/lib/about";
import { errorText } from "@/lib/api";

const props = defineProps<{ title: string; parts: LicensedPart[]; loadText?: (name: string) => Promise<string> }>();
const { t } = useI18n();
const open = ref<string | null>(null);
const texts = ref<Record<string, string>>({});
const idOf = (p: LicensedPart) => `${p.name}@${p.version ?? ""}`;
watch(() => props.parts, () => (open.value = null));

async function toggle(p: LicensedPart) {
    const id = idOf(p);
    open.value = open.value === id ? null : id;
    if (open.value === null || id in texts.value) return;
    if (p.text !== undefined || !props.loadText) {
        texts.value[id] = p.text ?? "";
        return;
    }
    try {
        texts.value[id] = await props.loadText(p.name);
    } catch (err) {
        texts.value[id] = errorText(err);
    }
}
</script>

<template>
    <div v-if="parts.length" class="space-y-1.5">
        <h3 class="text-xs font-medium">{{ title }} <span class="font-normal text-muted-foreground">({{ parts.length }})</span></h3>
        <ul class="divide-y rounded-lg border">
            <li v-for="p in parts" :key="idOf(p)" :data-license="p.name">
                <button type="button" class="row-focus flex w-full items-center gap-2 px-2 py-1.5 text-left text-xs hover:bg-accent/60" :aria-expanded="open === idOf(p)" @click="toggle(p)">
                    <ChevronRight class="size-3.5 shrink-0 text-muted-foreground" :class="open === idOf(p) && 'rotate-90'" aria-hidden="true" />
                    <span class="min-w-0 flex-1 truncate">{{ p.name }} <span class="text-muted-foreground">{{ p.version }}</span></span>
                    <span class="max-w-[50%] shrink-0 truncate text-muted-foreground">{{ p.license }}</span>
                </button>
                <div v-if="open === idOf(p)" class="space-y-2 px-3 pt-1 pb-3 text-xs">
                    <a v-if="p.homepage" :href="p.homepage" target="_blank" rel="noopener noreferrer" class="inline-flex max-w-full items-center gap-1 text-accent-blue-ink hover:underline">
                        <span class="truncate">{{ p.homepage }}</span><ExternalLink class="size-3 shrink-0" aria-hidden="true" />
                    </a>
                    <pre v-if="texts[idOf(p)]" class="max-h-72 overflow-auto rounded-md bg-muted p-2 font-mono text-[11px] leading-snug whitespace-pre-wrap" data-license-text>{{ texts[idOf(p)] }}</pre>
                    <p v-else-if="!(idOf(p) in texts)" class="text-muted-foreground">{{ t("shell.common.loading") }}</p>
                    <p v-else class="text-muted-foreground">{{ t("settings.about.noText") }}</p>
                </div>
            </li>
        </ul>
    </div>
</template>
