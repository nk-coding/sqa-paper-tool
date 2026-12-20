<script setup lang="ts">
/**
 * A comment or suggested edit being written at its selection (ADR 11 §4): a small app popover anchored
 * at the passage (`draft.at`, editor/draftAnchor.ts), so the side panel stays as it is (the file tree,
 * for example). It follows the editor while it scrolls and hides while the passage is out of view.
 * The form is the draft form of the Review panel (DraftCard): Ctrl+Enter saves, Escape or *Cancel*
 * drops it. Once saved, the item is focused; if the Review panel is open, its row opens there.
 */
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import DraftCard from "../margin/DraftCard.vue";
import { useAnnotations } from "../useAnnotations";

const a = useAnnotations();
const { store } = a;
const box = ref<HTMLElement | null>(null);
const pos = ref<{ left: number; top: number } | null>(null);
const draft = computed(() => (store.draft?.at ? store.draft : null));

const GAP = 6;
const EDGE = 8;
/** Below the passage, or above it when there is no room below; inside the window. */
function place() {
    const at = draft.value?.at?.() ?? null;
    const el = box.value;
    if (!at || !el) return (pos.value = null);
    const { width, height } = el.getBoundingClientRect();
    const below = at.bottom + GAP;
    const top = below + height > window.innerHeight - EDGE ? Math.max(EDGE, at.top - GAP - height) : below;
    const left = Math.min(Math.max(EDGE, at.left), window.innerWidth - width - EDGE);
    pos.value = { left, top };
}

let frame = 0;
function follow() {
    place();
    frame = requestAnimationFrame(follow);
}
/** Where the keyboard was before the popover took it (the editor): it goes back there on close. */
let before: HTMLElement | null = null;
watch(draft, async (d, old) => {
    cancelAnimationFrame(frame);
    if (!d) {
        pos.value = null;
        if (old && box.value?.contains(document.activeElement)) before?.focus({ preventScroll: true });
        return;
    }
    await nextTick();
    follow();
    // An invisible box takes no focus: wait until the placement has rendered.
    await nextTick();
    if (d === old) return;
    before = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    box.value?.querySelector<HTMLElement>("textarea, input")?.focus({ preventScroll: true });
}, { immediate: true });
onBeforeUnmount(() => cancelAnimationFrame(frame));
</script>

<template>
    <Teleport to="body">
        <div
            v-if="draft"
            ref="box"
            role="dialog"
            class="fixed top-0 left-0 z-(--z-popover) w-80 rounded-md border bg-popover p-2.5 text-xs text-popover-foreground shadow-md"
            :class="!pos && 'invisible'"
            :style="pos ? { transform: `translate(${pos.left}px, ${pos.top}px)` } : undefined"
            data-draft-popover
            @keydown.esc.stop="store.draft = null"
        >
            <DraftCard :draft="draft" :a="a" />
        </div>
    </Teleport>
</template>
