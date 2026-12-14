<script setup lang="ts">
/**
 * What vision models said about the region shown (`content.vision`; only there when the server has a
 * vision model and a check asked it). Model output, clearly apart from the image: the image has no text
 * layer, and people verify images.
 */
import { useI18n } from "vue-i18n";
import { Sparkles } from "@lucide/vue";
import { TooltipHint } from "@/components/ui/tooltip";
import { formatDateTime } from "@/lib/format";
import type { VisionDescription } from "@/lib/sources/viewTypes";

defineProps<{ items: VisionDescription[] }>();
const { t, locale } = useI18n();
</script>

<template>
    <aside class="flex min-h-0 flex-col border-l border-border" :aria-label="t('sources.image.vision.title')" data-image-vision>
        <div class="flex h-8 shrink-0 items-center gap-1.5 bg-panel-header px-2 text-[11px]">
            <Sparkles class="size-3.5 text-muted-foreground" aria-hidden="true" />
            <span class="font-medium">{{ t("sources.image.vision.title") }}</span>
            <TooltipHint :text="t('sources.image.vision.hint')">
                <span class="ml-auto rounded-full bg-accent-amber/15 px-1.5 py-px text-accent-amber" data-vision-pill>{{ t("sources.image.vision.pill") }}</span>
            </TooltipHint>
        </div>
        <ul class="min-h-0 flex-1 divide-y divide-border overflow-auto">
            <li v-for="v in items" :key="`${v.model}:${v.created_at}`" class="space-y-1 px-2 py-1.5 text-xs" data-vision-row>
                <p class="whitespace-pre-wrap">{{ v.description }}</p>
                <p class="truncate text-[11px] text-muted-foreground">
                    <span class="font-mono">{{ v.model }}</span> · {{ formatDateTime(v.created_at, locale) }}
                </p>
            </li>
        </ul>
    </aside>
</template>
