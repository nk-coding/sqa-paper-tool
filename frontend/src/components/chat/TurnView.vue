<script setup lang="ts">
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronRight, FilePen, LoaderCircle } from "@lucide/vue";
import { citedNumbers } from "@/lib/citations";
import type { ChatSource, Turn } from "@/lib/chatTypes";
import { useAnnotationsStore } from "@/lib/annotations/store";
import AnswerBody from "./AnswerBody.vue";
import TurnSteps from "./TurnSteps.vue";
import { sourceParts } from "./openSource";
import { verdictsByNo } from "./reduce";
import { turnSuggestions, type SuggestionLink } from "./suggestions";

/**
 * One question (right-aligned bubble) and the agent's answer with its steps. `compact` (the chat
 * dock beside the editor): the steps fold behind one line and the cited sources follow the answer
 * as chips. Edits the agent proposed link to the review margin.
 */
const props = defineProps<{ turn: Turn; sources: ReadonlyMap<number, ChatSource>; compact?: boolean }>();
const emit = defineEmits<{ cite: [no: number]; suggestion: [link: SuggestionLink] }>();
const { t } = useI18n();
const annotations = useAnnotationsStore();

const live = computed(() => props.turn.status === "running");
const verdicts = computed(() => verdictsByNo(props.turn));
const stepsOpen = ref(false);
const stepCount = computed(() => props.turn.steps.filter((s) => !(s.kind === "tool" && s.subagent != null)).length);
const showSteps = computed(() => !props.compact || stepsOpen.value);
const cited = computed(() =>
    props.compact ? citedNumbers(props.turn.answer).map((n) => props.sources.get(n)).filter((s): s is ChatSource => !!s) : []);
const suggestions = computed(() => turnSuggestions(props.turn, annotations.suggestions));
</script>

<template>
    <article class="space-y-2">
        <div class="flex justify-end">
            <p class="max-w-[85%] rounded-lg bg-primary px-3 py-1.5 text-sm whitespace-pre-wrap text-primary-foreground">{{ turn.user_text }}</p>
        </div>
        <div class="min-w-0">
            <button
                v-if="compact && (stepCount || turn.reasoning)"
                type="button"
                class="mb-1 flex items-center gap-1 text-[11px] text-muted-foreground hover:text-foreground"
                :aria-expanded="stepsOpen"
                @click="stepsOpen = !stepsOpen"
            >
                <LoaderCircle v-if="live" class="size-3 animate-spin" />
                {{ t("chat.dock.steps", stepCount) }}
                <ChevronRight class="size-3 transition-transform" :class="stepsOpen && 'rotate-90'" />
            </button>
            <TurnSteps v-if="showSteps" :turn="turn" @cite="emit('cite', $event)" />
            <AnswerBody
                v-if="turn.answer"
                :text="turn.answer"
                :sources="sources"
                :verdicts="verdicts"
                :live="live"
                @cite="emit('cite', $event)"
            />
            <p v-else-if="live" class="flex items-center gap-1.5 text-xs text-muted-foreground">
                <LoaderCircle class="size-3.5 animate-spin" />{{ t("chat.thinking") }}
            </p>
            <ul v-if="cited.length && !live" class="mt-1.5 flex flex-wrap gap-1" :aria-label="t('chat.dock.cited')">
                <li v-for="s in cited" :key="s.no">
                    <button
                        type="button"
                        class="flex max-w-56 items-center gap-1 rounded-full bg-muted px-2 py-0.5 text-[11px] hover:bg-accent"
                        :data-dock-source="s.no"
                        @click="emit('cite', s.no)"
                    >
                        <span class="font-medium text-primary tabular-nums">{{ s.no }}</span>
                        <span class="truncate text-muted-foreground">{{ sourceParts(s).ref }}<template v-if="sourceParts(s).label"> · {{ sourceParts(s).label }}</template></span>
                    </button>
                </li>
            </ul>
            <ul v-if="suggestions.length" class="mt-1.5 space-y-1">
                <li v-for="(s, i) in suggestions" :key="(s.id ?? s.path) + i">
                    <button
                        type="button"
                        class="flex items-center gap-1.5 text-xs text-accent-blue-ink hover:underline"
                        data-dock-suggestion
                        @click="emit('suggestion', s)"
                    >
                        <FilePen class="size-3.5 shrink-0" />{{ t("chat.suggestion.open", { path: s.path }) }}
                    </button>
                </li>
            </ul>
            <p v-if="turn.status === 'error'" class="mt-1 text-xs text-destructive">{{ t("chat.failed", { detail: turn.error ?? "" }) }}</p>
            <p v-else-if="turn.status === 'cancelled'" class="mt-1 text-xs text-muted-foreground">{{ t("chat.stopped") }}</p>
        </div>
    </article>
</template>
