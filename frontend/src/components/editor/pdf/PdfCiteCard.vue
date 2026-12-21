<script setup lang="ts">
/**
 * The card of a citation in the manuscript PDF (citeHover.ts): what the editor's hover over a
 * `\cite` key says (citeCardOf), under the citation (above it near the window's bottom edge), with
 * "Open in Literature" where the paper is one of the project's and an editor can open it. The
 * pointer may move onto the card (its action stays reachable).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import CiteLabel from "@/components/common/CiteLabel.vue";
import { Button } from "@/components/ui/button";
import type { CiteCardShown } from "./citeHover";

const props = defineProps<{ card: CiteCardShown | null; canOpen: boolean }>();
const emit = defineEmits<{ open: [paperRef: string]; enter: []; leave: [] }>();
const { t } = useI18n();

const GAP = 4;
const WIDTH = 352; // max-w-88
const place = computed(() => {
    const b = props.card?.box;
    if (!b) return { side: "bottom", style: {} };
    const below = b.bottom + 160 < window.innerHeight;
    const left = Math.max(8, Math.min(b.left, window.innerWidth - WIDTH - 8));
    return below
        ? { side: "bottom", style: { left: `${left}px`, top: `${b.bottom + GAP}px` } }
        : { side: "top", style: { left: `${left}px`, bottom: `${window.innerHeight - b.top + GAP}px` } };
});
</script>

<template>
    <Teleport to="body">
        <Transition name="motion-anchored">
            <div
                v-if="card"
                data-pdf-cite-card
                :data-side="place.side"
                class="motion-anchored fixed z-(--z-popover) flex max-w-88 flex-col gap-2 rounded-md border bg-popover p-2.5 text-xs text-popover-foreground shadow-md"
                :style="place.style"
                @pointerenter="emit('enter')"
                @pointerleave="emit('leave')"
            >
                <div v-for="e in card.entries" :key="e.key" class="flex flex-col gap-1">
                    <template v-if="e.known">
                        <p class="font-medium leading-snug"><CiteLabel :cite-key="e.key" class="mr-1" />{{ e.title }}</p>
                        <p v-if="e.meta" class="text-muted-foreground">{{ e.meta }}</p>
                        <Button v-if="canOpen && e.paperRef" variant="link" size="xs" class="h-auto self-start p-0" @click="emit('open', e.paperRef)">
                            {{ t("latex.hover.openInReader") }}
                        </Button>
                    </template>
                    <p v-else><code class="font-mono">{{ e.key }}</code> — {{ t("latex.hover.unknownKey") }}</p>
                </div>
            </div>
        </Transition>
    </Teleport>
</template>
