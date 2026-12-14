<script setup lang="ts">
/**
 * Two fetches of a web link compared block by block (the text layer, never the HTML): blocks only in
 * the older version struck through, blocks only in the newer one marked as added, the rest as they are.
 * The cited passage is marked on both sides (before amber, now blue) and the first one shown is
 * scrolled into view.
 */
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { errorText } from "@/lib/api";
import { blockDiff, passageBlocks, type BlockDiffRow } from "@/lib/sources/web";
import { scrollIntoContainer } from "@/lib/utils";
import type { SourceDiffProps } from "../registry";
import { loadWebLayer, type WebVersionText } from "./webLayer";

const props = defineProps<SourceDiffProps>();
const { t } = useI18n();
const pair = ref<[WebVersionText, WebVersionText] | null>(null);
const error = ref<string | null>(null);
const list = ref<HTMLElement | null>(null);

watch(() => [props.source.id, props.from, props.to] as const, async ([id, from, to], _old, onCleanup) => {
    let stale = false;
    onCleanup(() => (stale = true));
    error.value = null;
    pair.value = null;
    try {
        const load = (v: string) => loadWebLayer(props.api, id, props.source.key, v);
        const both = await Promise.all([load(from), load(to)]);
        if (!stale) pair.value = both;
    } catch (err) {
        if (!stale) error.value = errorText(err);
    }
}, { immediate: true });

const rows = computed(() => (pair.value ? blockDiff(pair.value[0].layer.blocks, pair.value[1].layer.blocks) : []));
const before = computed(() => passageBlocks(pair.value?.[0].layer ?? null, props.fromSelector));
const now = computed(() => passageBlocks(pair.value?.[1].layer ?? null, props.toSelector));
const changes = computed(() => rows.value.filter((r) => r.op !== "same").length);

function cited(r: BlockDiffRow): "now" | "before" | null {
    if (r.to !== null && now.value.has(r.to)) return "now";
    if (r.from !== null && before.value.has(r.from)) return "before";
    return null;
}

const TONE = { same: "", removed: "bg-destructive/10 text-muted-foreground line-through decoration-destructive/50", added: "bg-house-in/10" } as const;
const SIGN = { same: "", removed: "−", added: "+" } as const;

watch(rows, async () => {
    await nextTick();
    const el = list.value?.querySelector("[data-cited]") ?? list.value?.querySelector("[data-op='removed'],[data-op='added']");
    if (el) scrollIntoContainer(el, { block: "center" });
}, { flush: "post" });
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-source-diff="web">
        <p v-if="error" class="p-3 text-xs text-destructive">{{ error }}</p>
        <p v-else-if="!pair" class="p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <template v-else>
            <p class="flex h-8 shrink-0 items-center px-3 text-[11px] text-muted-foreground" data-web-diff-summary>
                {{ changes ? t("sources.web.diffChanges", { n: changes }, changes) : t("sources.web.diffSame") }}
            </p>
            <div class="min-h-0 flex-1 overflow-auto">
                <ol ref="list" class="mx-auto max-w-[48rem] px-4 pb-4 text-sm leading-relaxed">
                    <li
                        v-for="(r, i) in rows"
                        :key="i"
                        class="flex gap-2 rounded-sm px-2 py-1"
                        :class="[TONE[r.op], cited(r) === 'now' && 'shadow-[inset_3px_0_0_var(--accent-blue)]', cited(r) === 'before' && 'shadow-[inset_3px_0_0_var(--accent-amber)]']"
                        :data-op="r.op"
                        :data-cited="cited(r) ?? undefined"
                    >
                        <span class="w-3 shrink-0 font-mono text-muted-foreground select-none" aria-hidden="true">{{ SIGN[r.op] }}</span>
                        <span class="min-w-0 break-words whitespace-pre-wrap" :class="r.level ? 'font-semibold' : ''">
                            <span v-if="r.op !== 'same'" class="sr-only">{{ t(`sources.web.diff.${r.op}`) }}</span>{{ r.text }}
                        </span>
                    </li>
                </ol>
            </div>
        </template>
    </div>
</template>
