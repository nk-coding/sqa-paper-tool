<script setup lang="ts">
/**
 * "Track changes" in the editor toolbar: on, typing becomes the person's own pending changes that an
 * editor accepts or rejects; off, typing changes the text for everyone. Locked on (and saying why)
 * when the project makes everyone track or the role is commenter. Hidden for those who cannot track
 * (viewers, share-link guests). docs/develop/track-changes.md.
 */
import { computed, inject } from "vue";
import { useI18n } from "vue-i18n";
import { FilePenLine } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { EDITOR_CTX } from "@/components/editor/context";
import { trackMode } from "@/lib/trackChanges/mode";

const ctx = inject(EDITOR_CTX)!;
const { t } = useI18n();
const mode = trackMode(ctx);
const state = computed(() => mode.state.value);
const hint = computed(() => {
    const s = state.value;
    if (s.forced) return t(`trackChanges.toggle.forced.${s.forced}`);
    return s.on ? t("trackChanges.toggle.turnOff") : t("trackChanges.toggle.turnOn");
});
</script>

<template>
    <Tooltip v-if="state.available">
        <TooltipTrigger as-child>
            <!-- A disabled button gets no hover: the locked state stays a pressed, inert button. -->
            <Button
                variant="ghost"
                size="sm"
                class="h-7 gap-1 px-1.5 text-xs"
                :class="state.on && 'bg-accent text-accent-foreground'"
                :aria-pressed="state.on"
                :aria-disabled="!!state.forced || undefined"
                :aria-label="t('trackChanges.toggle.label')"
                data-track-changes-toggle
                @click="!state.forced && mode.set(!state.on)"
            >
                <FilePenLine class="size-4" />
                <span v-if="state.on">{{ t("trackChanges.toggle.on") }}</span>
            </Button>
        </TooltipTrigger>
        <TooltipContent side="bottom">{{ hint }}</TooltipContent>
    </Tooltip>
</template>
