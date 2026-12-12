<script setup lang="ts">
import { computed, ref, type Component } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import {
    BookOpen, Brain, ChevronRight, CircleAlert, FileText, GitCompare, Image, ListTree, LoaderCircle,
    MessageCircleQuestionMark, Quote, Search, ShieldCheck, Users, Wrench,
} from "@lucide/vue";
import type { Step, Turn } from "@/lib/chatTypes";
import { useRelated } from "@/components/related/context";
import StepRow from "./StepRow.vue";
import VerifyStep from "./VerifyStep.vue";

/**
 * What the agent did before (and after) answering, as one foldable step tree:
 * its reasoning, every tool call with its summary, subagents, a report it
 * wrote, and the citation check (mpa AgentTimeline).
 */
const props = defineProps<{ turn: Turn }>();
const emit = defineEmits<{ cite: [no: number] }>();
const { t, te } = useI18n();
const { to } = useRelated();
const showReasoning = ref(false);

const ICONS: Record<string, Component> = {
    search: Search,
    search_papers: Search,
    outline: ListTree,
    list_items: Image,
    get_item: Quote,
    read_section: BookOpen,
    passage: BookOpen,
    verify_claim: ShieldCheck,
    compare_papers: GitCompare,
    research: Users,
    ask_user: MessageCircleQuestionMark,
    write_report: FileText,
};

/** Top-level steps; a subagent's own tool calls fold under it. */
const steps = computed(() => props.turn.steps.filter((s) => !(s.kind === "tool" && s.subagent != null)));
const childrenOf = (index: number) => props.turn.steps.filter((s) => s.kind === "tool" && s.subagent === index);
const rows = computed(() => (props.turn.reasoning ? 1 : 0) + steps.value.length + (props.turn.verification ? 1 : 0));

function toolLabel(name: string): string {
    const key = `chat.tools.${name}`;
    return te(key) ? t(key) : name;
}
function argsLine(step: Step): string {
    if (step.kind !== "tool" || !step.args) return "";
    return Object.values(step.args)
        .filter((v) => typeof v === "string" || typeof v === "number")
        .map(String)
        .join(" · ");
}
</script>

<template>
    <div v-if="rows" class="mb-2">
        <StepRow v-if="turn.reasoning" first :last="rows === 1" :expanded="showReasoning">
            <template #icon><Brain class="size-3.5" /></template>
            <div class="px-1.5 py-1 text-xs">
                <button type="button" class="flex items-center gap-1 font-medium" @click="showReasoning = !showReasoning">
                    {{ t("chat.steps.reasoning") }}
                    <ChevronRight class="size-3.5 transition-transform" :class="showReasoning && 'rotate-90'" />
                </button>
                <p v-if="showReasoning" class="mt-1 whitespace-pre-wrap text-[11px] leading-snug text-muted-foreground">{{ turn.reasoning }}</p>
            </div>
        </StepRow>

        <StepRow
            v-for="(s, i) in steps"
            :key="s.kind + ('id' in s ? s.id : s.index)"
            :first="!turn.reasoning && i === 0"
            :last="!turn.verification && i === steps.length - 1"
        >
            <template #icon>
                <LoaderCircle v-if="'status' in s && s.status === 'active'" class="size-3.5 animate-spin text-primary" />
                <CircleAlert v-else-if="'status' in s && s.status === 'error'" class="size-3.5 text-destructive" />
                <Users v-else-if="s.kind === 'subagent'" class="size-3.5" />
                <MessageCircleQuestionMark v-else-if="s.kind === 'ask_user'" class="size-3.5" />
                <FileText v-else-if="s.kind === 'report'" class="size-3.5" />
                <component :is="ICONS[s.kind === 'tool' ? s.name : ''] ?? Wrench" v-else class="size-3.5" />
            </template>
            <div class="px-1.5 py-1 text-xs">
                <template v-if="s.kind === 'tool'">
                    <div class="flex min-w-0 items-center gap-1.5">
                        <span class="shrink-0 font-medium">{{ toolLabel(s.name) }}</span>
                        <span class="min-w-0 flex-1 truncate text-muted-foreground">{{ argsLine(s) }}</span>
                    </div>
                    <p v-if="s.summary" class="mt-0.5 text-[11px] leading-snug" :class="s.status === 'error' ? 'text-destructive' : 'text-muted-foreground'">{{ s.summary }}</p>
                </template>
                <template v-else-if="s.kind === 'subagent'">
                    <p class="font-medium">{{ t("chat.steps.subagent", { n: s.index + 1 }) }}</p>
                    <p v-if="s.task" class="text-[11px] text-muted-foreground">{{ s.task }}</p>
                    <ul v-if="childrenOf(s.index).length" class="mt-0.5 space-y-0.5 border-l border-border pl-2 text-[11px] text-muted-foreground">
                        <li v-for="c in childrenOf(s.index)" :key="'id' in c ? c.id : ''" class="truncate">
                            {{ c.kind === "tool" ? toolLabel(c.name) : "" }} <span class="opacity-70">{{ argsLine(c) }}</span>
                        </li>
                    </ul>
                    <p v-if="s.summary" class="mt-0.5 text-[11px] text-muted-foreground">{{ s.summary }}</p>
                </template>
                <template v-else-if="s.kind === 'ask_user'">
                    <p class="font-medium">{{ t("chat.steps.asked") }}</p>
                    <p class="text-[11px] text-muted-foreground">{{ s.question }}</p>
                </template>
                <template v-else-if="s.kind === 'report'">
                    <RouterLink :to="to('report', { reportId: s.id })" class="font-medium text-accent-blue-ink hover:underline">
                        {{ t("chat.steps.report", { title: s.title }) }}
                    </RouterLink>
                </template>
            </div>
        </StepRow>

        <VerifyStep v-if="turn.verification" :verification="turn.verification" last @cite="emit('cite', $event)" />
    </div>
</template>
