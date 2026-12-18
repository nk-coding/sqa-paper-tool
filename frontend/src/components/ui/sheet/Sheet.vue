<script setup lang="ts">
/**
 * A bottom sheet (ADR 7 §2): how the mobile shell shows threads, citations, evidence, menus and
 * dialogs. One component on reka's Dialog, so it is a dialog in every respect but its edge: modal,
 * focus trapped inside, Escape and the veil close it, the focus goes back where it came from. It sits
 * on the dialog layer (`--z-dialog`) and opens with the `motion-sheet` role.
 *
 * - A drag handle and the title row on top: dragging them down moves the sheet with the finger, and a
 *   release far enough down (or a flick) closes it (sheetDrag.ts). Controls in the row stay plain taps.
 * - Opening focuses the sheet itself, not its first field: on a phone a focused text field brings up
 *   the keyboard over the content one came to read. A field is focused once someone taps it.
 * - Safe-area insets: the content stays above the home indicator, a full sheet below the notch.
 * - `full`: full height (settings), else as tall as its content up to the screen.
 * - Slots: default (scrolls), `actions` (beside the title), `footer` (pinned below the content, e.g. a
 *   reply box).
 */
import { computed, ref, watch, type HTMLAttributes } from "vue";
import { useI18n } from "vue-i18n";
import { X } from "@lucide/vue";
import { DialogClose, DialogContent, DialogDescription, DialogOverlay, DialogPortal, DialogRoot, DialogTitle } from "reka-ui";
import { cn } from "@/lib/utils";
import { DRAG_SLOP, closesOnRelease, pulled, type DragSample } from "./sheetDrag";

const props = withDefaults(defineProps<{ title: string; description?: string; full?: boolean; class?: HTMLAttributes["class"] }>(), {
    description: "",
    full: false,
    class: undefined,
});
const open = defineModel<boolean>("open", { default: false });
const { t } = useI18n();

const panel = ref<{ $el: HTMLElement } | null>(null);
const offset = ref(0);
let drag: { start: number; prev: DragSample; last: DragSample; captured: boolean } | null = null;

const panelEl = () => panel.value?.$el ?? null;
const isControl = (target: EventTarget | null) => !!(target as Element | null)?.closest?.("button, a, input, textarea, [role=button]");

function down(e: PointerEvent) {
    if (e.button !== 0 || isControl(e.target)) return;
    const s = { y: e.clientY, t: e.timeStamp };
    drag = { start: e.clientY, prev: s, last: s, captured: false };
}

function move(e: PointerEvent) {
    if (!drag) return;
    drag.prev = drag.last;
    drag.last = { y: e.clientY, t: e.timeStamp };
    offset.value = pulled(drag.start, e.clientY);
    if (!drag.captured && offset.value > DRAG_SLOP) {
        drag.captured = true;
        (e.currentTarget as Element).setPointerCapture?.(e.pointerId);
    }
}

function up() {
    if (!drag) return;
    const d = drag;
    drag = null;
    // A sheet let go far enough leaves from where the finger left it: the offset stays through the exit
    // (the out animation's transform adds to it), else the sheet would jump back up first.
    if (closesOnRelease(offset.value, panelEl()?.offsetHeight ?? 0, d.prev, d.last)) open.value = false;
    else offset.value = 0;
}
watch(open, (v) => {
    if (v) offset.value = 0;
});

/** The sheet itself takes the focus on opening (see above), so the trap starts inside it. */
function focusPanel(e: Event) {
    e.preventDefault();
    panelEl()?.focus({ preventScroll: true });
}

const panelClass = computed(() =>
    cn(
        "motion-sheet fixed inset-x-0 bottom-0 z-(--z-dialog) flex flex-col rounded-t-2xl bg-background pb-[env(safe-area-inset-bottom)] shadow-lg outline-none",
        props.full ? "h-[calc(100dvh-0.75rem-env(safe-area-inset-top))]" : "max-h-[calc(100dvh-1.5rem-env(safe-area-inset-top))]",
        props.class,
    ),
);
</script>

<template>
    <DialogRoot v-model:open="open">
        <DialogPortal>
            <DialogOverlay class="motion-veil fixed inset-0 z-(--z-dialog) bg-black/40" />
            <DialogContent
                ref="panel"
                data-sheet
                tabindex="-1"
                :class="panelClass"
                :style="offset ? { translate: `0 ${offset}px` } : undefined"
                @open-auto-focus="focusPanel"
            >
                <div class="shrink-0 touch-none select-none" data-sheet-grip @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up">
                    <div class="mx-auto mt-2 mb-1 h-1.5 w-10 rounded-full bg-border" aria-hidden="true" />
                    <div class="flex min-h-11 items-center gap-1 border-b border-border/60 pr-1 pl-4">
                        <DialogTitle class="min-w-0 flex-1 truncate text-[15px] font-semibold" data-sheet-title>{{ title }}</DialogTitle>
                        <slot name="actions" />
                        <DialogClose class="flex size-11 shrink-0 items-center justify-center rounded-md text-muted-foreground outline-none focus-visible:ring-3 focus-visible:ring-ring/50" :aria-label="t('shell.common.close')" data-sheet-close>
                            <X class="size-5" />
                        </DialogClose>
                    </div>
                    <DialogDescription v-if="description" class="sr-only">{{ description }}</DialogDescription>
                </div>
                <div class="min-h-0 flex-1 overflow-y-auto overscroll-contain" data-sheet-body>
                    <slot />
                </div>
                <div v-if="$slots.footer" class="shrink-0 border-t border-border/60" data-sheet-footer>
                    <slot name="footer" />
                </div>
            </DialogContent>
        </DialogPortal>
    </DialogRoot>
</template>
