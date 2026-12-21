<script setup lang="ts">
/**
 * The checker's hint on secondary citations (ADR 12 §8): "This evidence cites [34] Smith et al., 2020"
 * when an evidence sentence itself cites other work, so the reviewer sees it may only be reporting
 * what that work found. The verdict does not count it. Each marker opens the reference card of the
 * citing paper (Open, or Add to Literature, which searches the work for this claim).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import ReferenceCardHost from "@/components/related/citations/ReferenceCardHost.vue";
import type { PillAt } from "@/components/related/citations/useReferenceCard";
import type { CheckCite, Claim } from "@/lib/annotations/types";

const props = defineProps<{ claim: Claim }>();
const { t } = useI18n();
const cites = computed(() => props.claim.check?.cites ?? []);
const at = (c: CheckCite): PillAt => ({ paperId: c.paper_id, sentence: c.item_key, claimId: props.claim.id });
</script>

<template>
    <ReferenceCardHost v-slot="{ card }">
        <p class="text-xs text-muted-foreground" data-check-cites>
            {{ t("annotations.verification.cites.lead") }}
            <template v-for="(c, i) in cites" :key="`${c.address}:${c.ref_key}`">
                <template v-if="i">; </template>
                <button
                    type="button"
                    class="mx-px inline rounded-sm bg-accent-blue/12 px-0.5 font-mono text-[0.92em] text-accent-blue hover:bg-accent-blue/20"
                    data-inline-target
                    :data-cite-marker="c.marker"
                    @pointerenter="(e: PointerEvent) => card.pill.enter(at(c), [c.ref_key], c.marker, e.currentTarget as HTMLElement)"
                    @pointerleave="card.pill.leave"
                    @click.stop="(e: MouseEvent) => card.pill.click(at(c), [c.ref_key], c.marker, e.currentTarget as HTMLElement)"
                >{{ c.marker }}</button>{{ " " }}<span class="text-foreground">{{ c.name }}</span><template v-if="c.in_project"> ({{ t("annotations.verification.cites.inProject") }})</template>
            </template>.
            {{ t("annotations.verification.cites.hint") }}
        </p>
    </ReferenceCardHost>
</template>
