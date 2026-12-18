<script setup lang="ts">
/**
 * A comment box with @-mentions (ADR 6 §2): typing `@` offers the project's members (username or a
 * word of their name); ↑/↓ choose, Enter or Tab put `@username ` in, Escape closes the list. Other keys
 * go to the owner (`keydown`), so Enter still sends where the box sends on Enter. The box grows with its
 * text. Share-link guests and boxes outside a project get no list (the server resolves mentions anyway).
 */
import { computed, inject, nextTick, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Textarea } from "@/components/ui/textarea";
import { EDITOR_CTX } from "@/components/editor/context";
import { vAutoGrow } from "@/lib/autoGrow";
import { insertMention, matchingPeople, mentionAt, type MentionPerson } from "@/lib/notifications/mentions";
import { mentionPeople } from "@/lib/notifications/mentionPeople";

defineOptions({ inheritAttrs: false });
const model = defineModel<string>({ required: true });
const emit = defineEmits<{ keydown: [e: KeyboardEvent] }>();
const { t } = useI18n();
const ctx = inject(EDITOR_CTX, null);
const people = ctx && !ctx.shareToken ? mentionPeople(ctx.projectId) : ref<MentionPerson[]>([]);
const box = ref<{ $el: HTMLTextAreaElement } | null>(null);
const at = ref<{ start: number; query: string } | null>(null);
const index = ref(0);
const matches = computed(() => (at.value ? matchingPeople(people.value, at.value.query) : []));
const open = computed(() => !!at.value && people.value.length > 0);

const el = () => box.value?.$el ?? null;
function track() {
    const area = el();
    at.value = area && area.selectionStart === area.selectionEnd ? mentionAt(model.value, area.selectionStart) : null;
    index.value = 0;
}

async function pick(p: MentionPerson) {
    if (!at.value) return;
    const next = insertMention(model.value, at.value, p.username);
    model.value = next.text;
    at.value = null;
    await nextTick();
    el()?.focus();
    el()?.setSelectionRange(next.caret, next.caret);
}

function keydown(e: KeyboardEvent) {
    if (open.value && matches.value.length) {
        const n = matches.value.length;
        const keys: Record<string, () => void> = {
            ArrowDown: () => (index.value = (index.value + 1) % n),
            ArrowUp: () => (index.value = (index.value + n - 1) % n),
            Enter: () => void pick(matches.value[index.value]),
            Tab: () => void pick(matches.value[index.value]),
            Escape: () => (at.value = null),
        };
        const act = !e.shiftKey || e.key !== "Enter" ? keys[e.key] : undefined;
        if (act) {
            e.preventDefault();
            e.stopPropagation();
            act();
            return;
        }
    }
    emit("keydown", e);
}

defineExpose({ textarea: el });
</script>

<template>
    <div class="relative min-w-0 flex-1">
        <Textarea
            ref="box"
            v-model="model"
            v-auto-grow
            v-bind="$attrs"
            role="combobox"
            :aria-expanded="open"
            aria-autocomplete="list"
            @input="track"
            @click="track"
            @keyup.left="track"
            @keyup.right="track"
            @keydown="keydown"
            @blur="at = null"
        />
        <ul
            v-if="open"
            role="listbox"
            :aria-label="t('notifications.mention.suggestions')"
            class="absolute inset-x-0 top-full z-20 mt-1 overflow-hidden rounded-md border bg-popover py-1 text-xs shadow-md"
            data-testid="mention-menu"
        >
            <li v-if="!matches.length" class="px-2 py-1 text-muted-foreground">{{ t("notifications.mention.noMatch") }}</li>
            <li
                v-for="(p, i) in matches"
                :key="p.id"
                role="option"
                :aria-selected="i === index"
                class="flex cursor-pointer items-baseline gap-1.5 px-2 py-1"
                :class="i === index ? 'bg-accent text-accent-foreground' : 'hover:bg-accent/60'"
                :data-mention-option="p.username"
                @mousedown.prevent="pick(p)"
            >
                <span class="truncate font-medium">{{ p.display_name }}</span>
                <span class="shrink-0 text-muted-foreground">@{{ p.username }}</span>
            </li>
        </ul>
    </div>
</template>
