<script setup lang="ts">
/**
 * The links of one page over its text (pdfLinks.ts): a box per link annotation, placed as shares
 * of the page so it follows every zoom without being laid out again. A web address is a real link
 * that opens in a new tab; a link into the document emits `follow` (the viewer scrolls there).
 * Hovering one emits `hover` with its box on screen (the manuscript's citation card), leaving it
 * `hover` with null.
 */
import { shallowRef, watch } from "vue";
import type { PDFPageProxy } from "./pdfjs";
import { pageLinks, type LinkTarget, type PdfLink } from "./pdfLinks";

const props = defineProps<{ page: PDFPageProxy | null }>();
const emit = defineEmits<{ follow: [target: LinkTarget]; hover: [link: PdfLink | null, box: DOMRect | null] }>();

const links = shallowRef<PdfLink[]>([]);

watch(
    () => props.page,
    async (p) => {
        links.value = [];
        if (!p) return;
        try {
            const annotations = await p.getAnnotations({ intent: "display" });
            if (props.page === p) links.value = pageLinks(annotations, p.getViewport({ scale: 1 }));
        } catch {
            /* page released or document replaced meanwhile: no links */
        }
    },
    { immediate: true },
);

const pct = (v: number) => `${v * 100}%`;

function follow(e: MouseEvent, link: PdfLink) {
    e.stopPropagation(); // not a click on a review item's mark under it
    if (link.target.kind === "url") return; // the browser opens it (target=_blank)
    e.preventDefault();
    emit("follow", link.target);
}
</script>

<template>
    <!-- Over the text layer (z 1) and the highlights (z ≤ 3), so a click on a link reaches it. -->
    <div v-if="links.length" class="pointer-events-none absolute inset-0 z-[4]" data-pdf-links>
        <a
            v-for="(link, i) in links"
            :key="i"
            class="pointer-events-auto absolute cursor-pointer"
            :style="{ left: pct(link.left), top: pct(link.top), width: pct(link.width), height: pct(link.height) }"
            :href="link.target.kind === 'url' ? link.target.url : '#'"
            :target="link.target.kind === 'url' ? '_blank' : undefined"
            :rel="link.target.kind === 'url' ? 'noopener noreferrer' : undefined"
            :data-pdf-link="link.target.kind"
            :data-pdf-dest="link.target.kind === 'dest' && typeof link.target.dest === 'string' ? link.target.dest : undefined"
            tabindex="-1"
            draggable="false"
            @click="follow($event, link)"
            @pointerenter="emit('hover', link, ($event.currentTarget as HTMLElement).getBoundingClientRect())"
            @pointerleave="emit('hover', null, null)"
        />
    </div>
</template>

