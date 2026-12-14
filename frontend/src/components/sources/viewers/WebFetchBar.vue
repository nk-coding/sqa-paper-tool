<script setup lang="ts">
/**
 * A web link's header (ADR 2 §11): the URL (opens the original in a new tab, without referrer), when
 * the shown version was fetched, the state of the worker's fetch (`source.fetch`: queued or fetching →
 * the source is polled until it ends; failed → the reason by its `code`) and *Refetch* for editors.
 * Emits `updated` with the source whenever its fetch state changed, so the view can load a new version.
 */
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ExternalLink, LoaderCircle, RefreshCw } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { TooltipHint } from "@/components/ui/tooltip";
import { errorText } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { SourcesApi } from "@/lib/sources/api";
import type { SourceBrief } from "@/lib/sources/types";
import { fetchErrorKey, fetchPending } from "@/lib/sources/web";

/** How often a pending fetch is polled. */
const FETCH_POLL_MS = 2000;

const props = defineProps<{
    api: SourcesApi;
    source: SourceBrief;
    /** The shown version's fetch facts (`meta`: `fetched_at`, `final_url`); null before the first fetch. */
    meta?: Record<string, unknown> | null;
    canRefetch: boolean;
}>();
const emit = defineEmits<{ updated: [source: SourceBrief] }>();
const { t, locale } = useI18n();
const live = ref<SourceBrief>(props.source);
const busy = ref(false);
const error = ref<string | null>(null);
let timer: ReturnType<typeof setTimeout> | null = null;

watch(() => props.source, (s) => (live.value = s));
const fetch = computed(() => live.value.fetch);
const pending = computed(() => fetchPending(fetch.value));
const url = computed(() => live.value.url ?? "");
const finalUrl = computed(() => String(props.meta?.final_url ?? ""));
const fetchedAt = computed(() => formatDateTime(typeof props.meta?.fetched_at === "string" ? props.meta.fetched_at : null, locale.value) || null);

function stop() {
    if (timer) clearTimeout(timer);
    timer = null;
}

async function poll() {
    timer = null;
    try {
        const next = await props.api.get(live.value.key);
        const before = live.value;
        live.value = next;
        if (next.fetch?.state !== before.fetch?.state || next.head?.version !== before.head?.version) emit("updated", next);
    } catch (err) {
        error.value = errorText(err);
    }
    schedule();
}

function schedule() {
    stop();
    if (pending.value) timer = setTimeout(poll, FETCH_POLL_MS);
}

watch(pending, schedule, { immediate: true });
onBeforeUnmount(stop);

async function refetch() {
    busy.value = true;
    error.value = null;
    try {
        live.value = await props.api.refetch(live.value.key);
        emit("updated", live.value);
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}
</script>

<template>
    <div class="flex min-h-8 shrink-0 flex-wrap items-center gap-x-2 gap-y-0.5 px-3 py-1 text-[11px] text-muted-foreground" data-web-fetch-bar>
        <TooltipHint :text="finalUrl && finalUrl !== url ? t('sources.web.redirected', { url: finalUrl }) : t('sources.web.openHint')">
            <a :href="url" target="_blank" rel="noreferrer noopener" referrerpolicy="no-referrer" class="inline-flex min-w-0 items-center gap-1 text-foreground hover:underline" data-web-url>
                <span class="truncate font-mono">{{ url }}</span><ExternalLink class="size-3 shrink-0" aria-hidden="true" />
            </a>
        </TooltipHint>
        <span v-if="fetchedAt" class="tabular-nums" data-web-fetched>{{ t("sources.web.fetched", { date: fetchedAt }) }}</span>
        <span
            v-if="pending"
            class="inline-flex items-center gap-1 rounded-full bg-muted px-1.5 py-px text-[10px] leading-4 font-medium text-foreground"
            :data-web-fetch-state="fetch?.state"
        >
            <LoaderCircle class="size-3 animate-spin motion-reduce:animate-none" aria-hidden="true" />{{ t(`sources.web.state.${fetch?.state}`) }}
        </span>
        <TooltipHint v-else-if="fetch?.state === 'failed'" :text="fetch.error ?? ''">
            <span class="inline-flex items-center gap-1.5" data-web-fetch-state="failed">
                <span class="rounded-full bg-destructive/10 px-1.5 py-px text-[10px] leading-4 font-medium text-destructive">{{ t("sources.web.state.failed") }}</span>
                <span class="text-destructive" :data-web-fetch-error="fetch.code ?? 'failed'">{{ t(fetchErrorKey(fetch)) }}</span>
            </span>
        </TooltipHint>
        <span v-if="error" class="text-destructive">{{ error }}</span>
        <TooltipButton
            v-if="canRefetch"
            variant="ghost"
            size="xs"
            class="ml-auto h-6 text-[11px]"
            :tooltip="t('sources.web.refetchHint')"
            :disabled="busy || pending"
            data-web-refetch
            @click="refetch"
        >
            <RefreshCw class="size-3" aria-hidden="true" />{{ t("sources.web.refetch") }}
        </TooltipButton>
    </div>
</template>
