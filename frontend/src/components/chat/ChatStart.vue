<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import type { ChatScope } from "@/lib/chatApi";
import { relatedState } from "@/lib/relatedApi";
import { useViewport } from "@/lib/viewport";
import type { ProjectPaper } from "@/types";
import ChatComposer from "./ChatComposer.vue";
import ChatScopePicker from "./ChatScopePicker.vue";

/**
 * The chat view without an open chat (ChatGPT-like): the composer, focused (not on a phone: the
 * keyboard would cover the view and the tab bar step aside before anything is asked), with the scope as an
 * optional pill under it (all papers unless some are picked; `presetPapers` from `?papers=`).
 * The first message starts the chat: `start` carries the text and the scope, the view creates.
 */
const props = defineProps<{ papers: ProjectPaper[]; presetPapers?: string[]; busy?: boolean }>();
const emit = defineEmits<{ start: [text: string, scope: ChatScope] }>();
const { t } = useI18n();

const picked = ref<string[]>([]);
watch(() => props.presetPapers, (ids) => (picked.value = [...(ids ?? [])]), { immediate: true });

const ready = computed(() => props.papers.filter((p) => relatedState(p.state) === "ready"));
/** The papers `#` can name: the picked ones, or all of the project's. */
const named = computed(() => (picked.value.length ? props.papers.filter((p) => picked.value.includes(p.id)) : props.papers));

const composer = ref<InstanceType<typeof ChatComposer> | null>(null);
const { phone } = useViewport();
onMounted(() => phone.value || composer.value?.focus());

function start(text: string) {
    emit("start", text, picked.value.length ? { paper_ids: [...picked.value] } : {});
}

defineExpose({ setText: (text: string) => composer.value?.setText(text) });
</script>

<template>
    <div class="flex flex-1 flex-col items-center justify-center p-6" data-chat-start>
        <div class="w-full max-w-3xl space-y-3">
            <p class="mx-auto max-w-xl text-center text-sm text-muted-foreground">{{ t("chat.intro") }}</p>
            <ChatComposer ref="composer" :papers="named" :busy="busy" :disabled="busy" @send="start" />
            <div class="flex flex-wrap items-center gap-2">
                <ChatScopePicker v-model="picked" :ready="ready" />
                <p v-if="!ready.length" class="text-xs text-muted-foreground">{{ t("chat.scope.noPapers") }}</p>
            </div>
        </div>
    </div>
</template>
