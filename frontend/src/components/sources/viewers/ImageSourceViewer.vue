<script setup lang="ts">
/**
 * An image source (ADR 2 §11): zoom and pan, the selection `rect:x0,y0,x1,y1` drawn over it (original
 * pixels, top-left origin). In view and pick mode dragging draws a new rectangle (tool *Select area*;
 * *Pan* moves instead), arrows nudge it and Esc clears it; focus mode is read-only and starts on the
 * cited rectangle. Beside the image, what vision models said about the region, labelled as model
 * output. Images are never edited here.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Hand, Maximize, SquareDashedMousePointer, ZoomIn, ZoomOut } from "@lucide/vue";
import Segmented from "@/components/editor/shell/Segmented.vue";
import { TooltipButton } from "@/components/ui/button";
import { TooltipHint } from "@/components/ui/tooltip";
import { parseRect, rectSelector, type Box } from "@/lib/sources/viewSelectors";
import ImageCanvas from "../image/ImageCanvas.vue";
import { useImageVersion } from "../image/imageVersion";
import VisionList from "../image/VisionList.vue";
import type { SourceViewerProps } from "../registry";

const props = defineProps<SourceViewerProps>();
const emit = defineEmits<{ select: [selector: string] }>();
const { t } = useI18n();
const canvas = ref<InstanceType<typeof ImageCanvas> | null>(null);
const { image, vision, error } = useImageVersion(() => ({ api: props.api, key: props.source.key, version: props.version, selector: props.selector }));

const selectable = computed(() => props.mode !== "focus");
const tool = ref<"draw" | "pan">(selectable.value ? "draw" : "pan");
const TOOLS = computed(() => [
    { value: "draw" as const, label: t("sources.image.draw"), icon: SquareDashedMousePointer },
    { value: "pan" as const, label: t("sources.image.pan"), icon: Hand },
]);
const selection = computed(() => parseRect(props.selector));
const marks = computed(() => (selection.value ? [{ box: selection.value, tone: "cited" as const }] : []));
/** The view starts on the selection (the cited rectangle in focus mode) and moves to a selection that
 *  comes from outside (a cited span picked); one drawn here stays where it was drawn. */
const frame = ref<Box | null>(selection.value);
let drawn: string | null = null;
watch(() => props.version, () => (frame.value = selection.value));
watch(() => props.selector, (s) => {
    if (s !== drawn && parseRect(s)) frame.value = parseRect(s);
    drawn = null;
});
const zoom = ref(1);
const percent = computed(() => `${Math.round(zoom.value * 100)} %`);
const showVision = computed(() => props.mode !== "pick" && vision.value.length > 0);
const sizeText = computed(() => {
    const box = selection.value;
    const img = image.value;
    if (!img) return "";
    return box ? t("sources.image.selected", { w: box.x1 - box.x0, h: box.y1 - box.y0, x: box.x0, y: box.y0 }) : t("sources.image.size", { w: img.width, h: img.height });
});

function draw(box: Box) {
    drawn = rectSelector(box);
    emit("select", drawn);
}
function clear() {
    drawn = "";
    emit("select", "");
}
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-source-viewer="image">
        <div class="flex h-8 shrink-0 items-center gap-1 px-2 text-[11px] text-muted-foreground" data-image-toolbar>
            <Segmented v-if="selectable" v-model="tool" size="row" :options="TOOLS" :label="t('sources.image.tool')" data-image-tool />
            <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('sources.image.zoomOut')" data-image-zoom-out @click="canvas?.zoomOut()"><ZoomOut /></TooltipButton>
            <TooltipHint :text="t('sources.image.actual')">
                <button type="button" class="h-6 min-w-12 rounded px-1 tabular-nums outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50" data-image-zoom @click="canvas?.actual()">{{ percent }}</button>
            </TooltipHint>
            <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('sources.image.zoomIn')" data-image-zoom-in @click="canvas?.zoomIn()"><ZoomIn /></TooltipButton>
            <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('sources.image.fit')" data-image-fit @click="canvas?.fit()"><Maximize /></TooltipButton>
            <TooltipHint :text="selectable ? t('sources.image.keys') : ''">
                <span class="ml-auto truncate tabular-nums" data-image-size>{{ sizeText }}</span>
            </TooltipHint>
        </div>
        <p v-if="error" class="p-3 text-xs text-destructive">{{ error }}</p>
        <p v-else-if="!image" class="p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <div v-else class="flex min-h-0 flex-1">
            <div class="min-w-0 flex-1">
                <ImageCanvas
                    ref="canvas"
                    :src="image.src"
                    :full="image.full"
                    :src-scale="image.srcScale"
                    :width="image.width"
                    :height="image.height"
                    :marks="marks"
                    :selection="selection"
                    :tool="selectable ? tool : 'pan'"
                    :selectable="selectable"
                    :frame="frame"
                    :label="t('sources.image.label', { name: source.name })"
                    @draw="draw"
                    @clear="clear"
                    @zoom="(s) => (zoom = s)"
                />
            </div>
            <VisionList v-if="showVision" class="w-72 shrink-0" :items="vision" />
        </div>
    </div>
</template>
