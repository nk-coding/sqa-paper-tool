<script setup lang="ts">
/**
 * "Track changes" in the editor toolbar: on, typing becomes the person's own pending changes that an
 * editor accepts or rejects; off, typing changes the text for everyone. Locked on (and saying why)
 * when the project makes everyone track or the role is commenter. Hidden for those who cannot track
 * (viewers, share-link guests). `menu`: the same as an item of a menu (the top bar's "…").
 * docs/develop/track-changes.md.
 */
import { computed, inject } from "vue";
import { useI18n } from "vue-i18n";
import { Check, FilePenLine } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { EDITOR_CTX } from "@/components/editor/context";
import { trackMode } from "@/lib/trackChanges/mode";

defineProps<{ menu?: boolean }>();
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
    <DropdownMenuItem v-if="menu && state.available" :disabled="!!state.forced" @select.prevent="mode.set(!state.on)">
        <FilePenLine />
        <span class="flex-1">{{ t("trackChanges.toggle.label") }}</span>
        <Check class="size-3.5" :class="state.on ? 'opacity-100' : 'opacity-0'" />
    </DropdownMenuItem>
    <Tooltip v-else-if="state.available">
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
