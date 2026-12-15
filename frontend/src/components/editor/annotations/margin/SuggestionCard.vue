<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Check, CheckCheck, FilePenLine, X } from "@lucide/vue";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { Button, TooltipButton } from "@/components/ui/button";
import { authorLabel } from "@/lib/annotations/display";
import type { Suggestion } from "@/lib/annotations/types";
import { formatShortDate } from "@/lib/format";
import { useAuthStore } from "@/stores/auth";
import AnchorState from "../parts/AnchorState.vue";
import DiffPreview from "../parts/DiffPreview.vue";

/**
 * A pending suggestion as a margin card: who (a pen marks a tracked change) and when, accept/reject,
 * the word diff. Expanded:
 * the rationale, the anchor state and "accept all" of the chat turn (or author) that proposed
 * it when that turn proposed more than this one (`group`).
 */
defineProps<{ suggestion: Suggestion; expanded: boolean; canDecide: boolean; busy: boolean; group: number }>();
const emit = defineEmits<{ accept: []; reject: []; acceptGroup: []; reattach: []; confirm: [] }>();
const { t, locale } = useI18n();
const auth = useAuthStore();
const me = computed(() => (auth.me ? { id: auth.me.id, name: auth.me.display_name || auth.me.username } : null));
</script>

<template>
    <div class="space-y-1">
        <div class="flex items-center gap-1.5 text-[11px] text-muted-foreground">
            <span class="min-w-0 truncate font-medium text-foreground">
                {{ suggestion.author_kind === "agent" ? t("annotations.review.agent") : authorLabel(suggestion.author ?? suggestion.created_by, me, t("annotations.review.member")) }}
            </span>
            <Tooltip v-if="suggestion.tracked">
                <TooltipTrigger as-child>
                    <FilePenLine class="size-3 shrink-0" :aria-label="t('trackChanges.label')" data-tracked-change />
                </TooltipTrigger>
                <TooltipContent>{{ t("trackChanges.label") }}</TooltipContent>
            </Tooltip>
            <span class="shrink-0">{{ formatShortDate(suggestion.created_at, locale) }}</span>
            <span v-if="canDecide" class="ml-auto flex shrink-0">
                <TooltipButton variant="ghost" size="icon-xs" :disabled="busy" :tooltip="t('annotations.review.accept')" @click.stop="emit('accept')"><Check /></TooltipButton>
                <TooltipButton variant="ghost" size="icon-xs" :disabled="busy" :tooltip="t('annotations.review.reject')" @click.stop="emit('reject')"><X /></TooltipButton>
            </span>
        </div>
        <p v-if="suggestion.replacement_withheld" class="text-xs text-muted-foreground" data-replacement-withheld>{{ t("annotations.review.withheld") }}</p>
        <DiffPreview v-else :before="suggestion.anchor.quote" :after="suggestion.replacement" :clamp="!expanded" />
        <template v-if="expanded">
            <p v-if="suggestion.rationale" class="text-xs">{{ suggestion.rationale }}</p>
            <p v-if="suggestion.chat_id" class="text-[11px] text-muted-foreground">{{ t("annotations.review.fromChat") }}</p>
            <AnchorState :anchor="suggestion.anchor" :can-fix="canDecide" :busy="busy" @reattach="emit('reattach')" @confirm="emit('confirm')" />
            <Button v-if="canDecide && group > 1" variant="outline" size="xs" :disabled="busy" @click="emit('acceptGroup')">
                <CheckCheck />{{ t("annotations.review.acceptAll", { n: group }) }}
            </Button>
        </template>
    </div>
</template>
