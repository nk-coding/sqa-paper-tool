<script setup lang="ts">
import { computed, reactive } from "vue";
import { useI18n } from "vue-i18n";
import { MessageCircleQuestionMark } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import type { AskStep } from "@/lib/chatTypes";

/**
 * The agent's open question above the composer. A single question with
 * options is answered by one click (sent as the next message); a batch is a
 * small form whose answers go as `answers` (question id → answer).
 */
const props = defineProps<{ ask: AskStep; busy?: boolean }>();
const emit = defineEmits<{ answer: [text: string, answers?: Record<string, string | string[] | null>] }>();
const { t } = useI18n();

const batch = computed(() => (props.ask.questions?.length ?? 0) > 1 || !!props.ask.questions?.some((q) => q.multi));
const values = reactive<Record<string, string | string[]>>({});

function toggle(id: string, option: string, multi?: boolean) {
    if (!multi) {
        values[id] = values[id] === option ? "" : option;
        return;
    }
    const cur = Array.isArray(values[id]) ? (values[id] as string[]) : [];
    values[id] = cur.includes(option) ? cur.filter((o) => o !== option) : [...cur, option];
}
function selected(id: string, option: string): boolean {
    const v = values[id];
    return Array.isArray(v) ? v.includes(option) : v === option;
}
function submitBatch() {
    const answers: Record<string, string | string[] | null> = {};
    const lines: string[] = [];
    for (const q of props.ask.questions ?? []) {
        const v = values[q.id];
        const empty = !v || (Array.isArray(v) && !v.length);
        answers[q.id] = empty ? null : v;
        lines.push(`${q.question} → ${empty ? t("chat.ask.skipped") : Array.isArray(v) ? v.join(", ") : v}`);
    }
    emit("answer", lines.join("\n"), answers);
}
</script>

<template>
    <div class="rounded-lg border border-accent-blue/40 bg-accent-blue/5 px-3 py-2 text-sm">
        <p class="flex items-start gap-1.5 font-medium">
            <MessageCircleQuestionMark class="mt-0.5 size-4 shrink-0 text-accent-blue-ink" />{{ ask.question }}
        </p>
        <div v-if="!batch && ask.options?.length" class="mt-2 flex flex-wrap gap-1.5">
            <Button v-for="o in ask.options" :key="o" size="sm" variant="outline" :disabled="busy" @click="emit('answer', o)">{{ o }}</Button>
        </div>
        <form v-else-if="batch" class="mt-2 space-y-2" @submit.prevent="submitBatch">
            <fieldset v-for="q in ask.questions" :key="q.id" class="space-y-1">
                <legend class="text-xs font-medium">{{ q.question }}</legend>
                <div class="flex flex-wrap gap-1.5">
                    <Button
                        v-for="o in q.options ?? []"
                        :key="o"
                        type="button"
                        size="sm"
                        :variant="selected(q.id, o) ? 'default' : 'outline'"
                        @click="toggle(q.id, o, q.multi)"
                    >{{ o }}</Button>
                    <input
                        v-if="!q.options?.length"
                        v-model="values[q.id] as string"
                        class="h-8 w-full rounded-md border border-input bg-background px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
                    />
                </div>
            </fieldset>
            <Button type="submit" size="sm" :disabled="busy">{{ t("chat.ask.send") }}</Button>
        </form>
        <p v-else class="mt-1 text-xs text-muted-foreground">{{ t("chat.ask.typeBelow") }}</p>
    </div>
</template>
