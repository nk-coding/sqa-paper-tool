<script setup lang="ts">
/**
 * The card of a citation in the manuscript PDF (citeHover.ts): what the editor's hover over a
 * `\cite` key says (citeCardOf), under the citation (above it near the window's bottom edge), with
 * "Open in Literature" where the paper is one of the project's and an editor can open it. The
 * pointer may move onto the card (its action stays reachable).
 */
import { useI18n } from "vue-i18n";
import CiteLabel from "@/components/common/CiteLabel.vue";
import { Button } from "@/components/ui/button";
import type { CiteCardShown } from "./citeHover";
import PdfHoverCard from "./PdfHoverCard.vue";

defineProps<{ card: CiteCardShown | null; canOpen: boolean }>();
const emit = defineEmits<{ open: [paperRef: string]; enter: []; leave: [] }>();
const { t } = useI18n();
</script>

<template>
    <PdfHoverCard :box="card?.box ?? null" data-pdf-cite-card @enter="emit('enter')" @leave="emit('leave')">
        <template v-if="card">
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
        </template>
    </PdfHoverCard>
</template>
