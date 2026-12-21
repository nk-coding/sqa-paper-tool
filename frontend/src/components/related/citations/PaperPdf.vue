<script setup lang="ts">
/**
 * An analysed paper's PDF (the Literature reader, the Claims area's evidence pane, the phone reader)
 * with its citation markers live (ADR 12 §3): hovering one shows the reference card, a click (a tap on
 * a phone) pins it; text stays selectable and a publisher link on the spot still follows. Everything
 * else is PdfViewer's (its `kind` is the paper id): attributes, listeners and slots pass through.
 */
import { ref } from "vue";
import PdfViewer from "@/components/pdf/PdfViewer.vue";
import ReferenceCardHost from "./ReferenceCardHost.vue";

defineOptions({ inheritAttrs: false });
const props = defineProps<{ paperId: string; url: string | null; active: boolean }>();
const viewer = ref<InstanceType<typeof PdfViewer> | null>(null);
const scale = () => viewer.value?.scale ?? 0;
defineExpose({ viewer });
</script>

<template>
    <ReferenceCardHost v-slot="{ card }" :prefetch="paperId">
        <div
            class="flex min-h-0 flex-1 flex-col"
            data-paper-pdf
            @pointermove="(e: PointerEvent) => card.onPdfPointerMove(props.paperId, e, scale())"
            @pointerleave="card.onPointerLeave"
            @click.capture="(e: MouseEvent) => card.onPdfClick(props.paperId, e, scale())"
        >
            <PdfViewer ref="viewer" :kind="paperId" :url="url" :active="active" v-bind="$attrs">
                <template v-for="(_, name) in $slots" #[name]="slotProps"><slot :name="name" v-bind="slotProps ?? {}" /></template>
            </PdfViewer>
        </div>
    </ReferenceCardHost>
</template>
