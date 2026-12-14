<script setup lang="ts">
/**
 * Two versions of an image side by side, older left, each starting on its cited rectangle (the
 * evidence's previous one amber, its current one blue). A rectangle follows a new version only at
 * equal dimensions, so a resized image says that its rectangles are lost.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { parseRect } from "@/lib/sources/viewSelectors";
import ImageCanvas from "../image/ImageCanvas.vue";
import { useImageVersion } from "../image/imageVersion";
import type { SourceDiffProps } from "../registry";

const props = defineProps<SourceDiffProps>();
const { t } = useI18n();
const before = useImageVersion(() => ({ api: props.api, key: props.source.key, version: props.from, selector: "" }));
const after = useImageVersion(() => ({ api: props.api, key: props.source.key, version: props.to, selector: "" }));
const sides = computed(() => [
    { id: "from", img: before.image.value, box: parseRect(props.fromSelector), tone: "prev" as const },
    { id: "to", img: after.image.value, box: parseRect(props.toSelector), tone: "cited" as const },
]);
const resized = computed(() => {
    const a = before.image.value;
    const b = after.image.value;
    return !!a && !!b && (a.width !== b.width || a.height !== b.height);
});
const error = computed(() => before.error.value || after.error.value);
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-source-diff="image">
        <p v-if="error" class="p-3 text-xs text-destructive">{{ error }}</p>
        <p v-if="resized" class="shrink-0 bg-accent-amber/10 px-3 py-1 text-[11px] text-accent-amber" data-image-resized>
            {{ t("sources.image.resized", { a: `${before.image.value!.width} × ${before.image.value!.height}`, b: `${after.image.value!.width} × ${after.image.value!.height}` }) }}
        </p>
        <div class="grid min-h-0 flex-1 grid-cols-2 divide-x divide-border">
            <div v-for="s in sides" :key="s.id" class="flex min-h-0 min-w-0 flex-col" :data-image-side="s.id">
                <p class="flex h-7 shrink-0 items-center gap-1.5 px-2 text-[11px] text-muted-foreground">
                    <span v-if="s.img" class="font-medium text-foreground">v{{ s.img.seq }}</span>
                    <span v-if="s.img" class="tabular-nums">{{ s.img.width }} × {{ s.img.height }} px</span>
                    <span v-if="s.box" class="truncate font-mono">rect:{{ s.box.x0 }},{{ s.box.y0 }},{{ s.box.x1 }},{{ s.box.y1 }}</span>
                </p>
                <p v-if="!s.img" class="p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
                <div v-else class="min-h-0 flex-1">
                    <ImageCanvas
                        :src="s.img.src"
                        :full="s.img.full"
                        :src-scale="s.img.srcScale"
                        :width="s.img.width"
                        :height="s.img.height"
                        :marks="s.box ? [{ box: s.box, tone: s.tone }] : []"
                        tool="pan"
                        :selectable="false"
                        :frame="s.box"
                        :label="t('sources.image.label', { name: `${source.name} v${s.img.seq}` })"
                    />
                </div>
            </div>
        </div>
    </div>
</template>
