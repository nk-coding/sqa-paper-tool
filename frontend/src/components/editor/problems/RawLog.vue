<script setup lang="ts">
/** The raw log of the latest build: monospace, searchable (matching lines highlighted, next/previous). */
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronDown, ChevronUp } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorText } from "@/lib/api";
import { useSession } from "../shell/inject";

const { t } = useI18n();
const session = useSession();
const text = ref<string | null>(null);
const error = ref<string | null>(null);
const query = ref("");
const current = ref(0);
const scroller = ref<HTMLElement | null>(null);

const build = computed(() => session.builds.lastBuild.value);
const lines = computed(() => (text.value ?? "").split("\n"));
const hits = computed(() => {
    const q = query.value.trim().toLowerCase();
    if (!q) return [];
    return lines.value.flatMap((l, i) => (l.toLowerCase().includes(q) ? [i] : []));
});
const hitSet = computed(() => new Set(hits.value));

watch(
    () => build.value?.number,
    async (n) => {
        text.value = null;
        error.value = null;
        if (n === undefined) return;
        try {
            text.value = await session.api.log(n);
        } catch (err) {
            error.value = errorText(err);
        }
    },
    { immediate: true },
);

watch(hits, () => (current.value = 0));

function step(delta: number) {
    if (!hits.value.length) return;
    current.value = (current.value + delta + hits.value.length) % hits.value.length;
    void nextTick(() => scroller.value?.querySelector(`[data-line='${hits.value[current.value]}']`)?.scrollIntoView({ block: "center" }));
}
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col">
        <div class="flex shrink-0 items-center gap-1 px-2 py-1">
            <Input v-model="query" :placeholder="t('editor.problems.searchLog')" class="h-7 text-xs" @keydown.enter.prevent="step($event.shiftKey ? -1 : 1)" />
            <span class="shrink-0 px-1 text-[11px] text-muted-foreground tabular-nums">
                {{ hits.length ? `${current + 1}/${hits.length}` : query ? "0" : "" }}
            </span>
            <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('editor.problems.prevHit')" :disabled="!hits.length" @click="step(-1)">
                <ChevronUp class="size-3.5" />
            </TooltipButton>
            <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('editor.problems.nextHit')" :disabled="!hits.length" @click="step(1)">
                <ChevronDown class="size-3.5" />
            </TooltipButton>
        </div>
        <p v-if="error" class="px-3 text-xs text-destructive">{{ error }}</p>
        <p v-else-if="!build" class="px-3 text-xs text-muted-foreground">{{ t("editor.problems.noBuild") }}</p>
        <p v-else-if="text === null" class="px-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <div v-else ref="scroller" class="min-h-0 flex-1 overflow-auto px-2 pb-2 font-mono text-[11px] leading-snug whitespace-pre">
            <div
                v-for="(l, i) in lines"
                :key="i"
                :data-line="i"
                :class="hitSet.has(i) ? (hits[current] === i ? 'bg-accent-amber/40' : 'bg-accent-amber/15') : ''"
            >{{ l || " " }}</div>
        </div>
    </div>
</template>
