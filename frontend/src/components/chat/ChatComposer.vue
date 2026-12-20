<script setup lang="ts">
import { computed, nextTick, ref } from "vue";
import { useI18n } from "vue-i18n";
import { SendHorizontal, Square } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import type { Paper } from "@/types";
import { paperTitle } from "@/lib/paper";
import { fitToContent } from "@/lib/autoGrow";
import { useViewport } from "@/lib/viewport";

/**
 * The message field: Enter sends, Shift+Enter breaks the line, no send button
 * (mpa) — except on a phone (ADR 7), whose keyboard may have no Enter that sends. `#` opens a list of the chat's papers; picking one inserts its ref
 * (`#arxiv:2401.01234`), which the agent reads as "this paper".
 */
const props = defineProps<{ papers: Paper[]; busy?: boolean; disabled?: boolean; compact?: boolean }>();
const emit = defineEmits<{ send: [text: string]; stop: []; focus: [] }>();
const { t } = useI18n();
const { phone } = useViewport();

const text = ref("");
const field = ref<HTMLTextAreaElement | null>(null);
const mention = ref<{ start: number; query: string } | null>(null);
const active = ref(0);

const matches = computed(() => {
    if (!mention.value) return [];
    const q = mention.value.query.toLowerCase();
    return props.papers
        .filter((p) => !q || p.ref.toLowerCase().includes(q) || (p.title ?? "").toLowerCase().includes(q))
        .slice(0, 8);
});

function onInput() {
    const el = field.value;
    if (!el) return;
    const upto = text.value.slice(0, el.selectionStart);
    const m = /(^|\s)#([^\s#]*)$/.exec(upto);
    mention.value = m ? { start: upto.length - m[2].length - 1, query: m[2] } : null;
    active.value = 0;
    fitToContent(el);
}

async function pick(p: Paper) {
    if (!mention.value || !field.value) return;
    const end = mention.value.start + 1 + mention.value.query.length;
    const insert = `#${p.ref} `;
    text.value = text.value.slice(0, mention.value.start) + insert + text.value.slice(end);
    const caret = mention.value.start + insert.length;
    mention.value = null;
    await nextTick();
    field.value.focus();
    field.value.setSelectionRange(caret, caret);
}

function onKeydown(e: KeyboardEvent) {
    if (mention.value && matches.value.length) {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            const n = matches.value.length;
            active.value = (active.value + (e.key === "ArrowDown" ? 1 : n - 1)) % n;
            return;
        }
        if (e.key === "Enter" || e.key === "Tab") {
            e.preventDefault();
            void pick(matches.value[active.value]);
            return;
        }
        if (e.key === "Escape") {
            mention.value = null;
            return;
        }
    }
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        submit();
    }
}

function submit() {
    const value = text.value.trim();
    if (!value || props.busy || props.disabled) return;
    emit("send", value);
    text.value = "";
    void nextTick(onInput);
}

/** Put `value` in the field (the dock's "ask about this"), caret at the end. */
async function setText(value: string) {
    text.value = value;
    await nextTick();
    onInput();
    field.value?.focus();
    field.value?.setSelectionRange(value.length, value.length);
}

defineExpose({ focus: () => field.value?.focus(), setText });
</script>

<template>
    <div class="relative">
        <ul
            v-if="mention && matches.length"
            class="absolute bottom-full left-0 z-(--z-popover) mb-1 w-full divide-y divide-border overflow-hidden rounded-md border bg-popover text-xs shadow-md"
        >
            <li v-for="(p, i) in matches" :key="p.id">
                <button
                    type="button"
                    class="flex w-full min-w-0 items-baseline gap-2 px-2 py-1.5 text-left hover:bg-accent"
                    :class="i === active && 'bg-accent'"
                    @mousedown.prevent="pick(p)"
                >
                    <span class="shrink-0 font-mono text-muted-foreground">{{ p.ref }}</span>
                    <span class="truncate">{{ paperTitle(p) }}</span>
                </button>
            </li>
        </ul>
        <div class="flex items-end gap-1.5 rounded-md border border-input bg-background px-2 py-1.5 focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50">
            <textarea
                ref="field"
                v-model="text"
                rows="1"
                :disabled="disabled"
                :placeholder="t('chat.composer.placeholder')"
                class="max-h-[200px] min-h-6 flex-1 resize-none bg-transparent text-sm outline-none placeholder:text-muted-foreground"
                @input="onInput"
                @keydown="onKeydown"
                @focus="emit('focus')"
            />
            <TooltipButton v-if="busy" variant="ghost" size="icon-xs" :tooltip="t('chat.composer.stop')" @click="emit('stop')">
                <Square class="size-3.5 fill-current" />
            </TooltipButton>
            <TooltipButton v-else-if="phone" variant="ghost" size="icon-xs" :tooltip="t('chat.composer.send')" :disabled="disabled || !text.trim()" data-chat-send @mousedown.prevent @click="submit">
                <SendHorizontal class="size-3.5" />
            </TooltipButton>
        </div>
        <p v-if="!compact && !phone" class="mt-1 text-[11px] text-muted-foreground">{{ t("chat.composer.hint") }}</p>
    </div>
</template>
