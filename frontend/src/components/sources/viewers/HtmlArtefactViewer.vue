<script setup lang="ts">
/**
 * An HTML artefact (ADR 2 §9; rules in docs/develop/claim-verification.md "The sandboxed viewer"): the
 * page runs in `<iframe sandbox="allow-scripts">` from `srcdoc` only, an opaque origin with the server's
 * no-network policy in front of it, rendered only after that policy is checked against the ADR's
 * literal. What is cited is marked on the page itself, and clicking a passage selects `el:<key>`: a
 * script of ours in the frame (artefactMarks.js, useArtefactMarks.ts) draws the marks and names the
 * clicked element. The evidence is always the server's static text of that element, never the page's.
 * Guard: htmlArtefactFrameIsSandboxedWithoutSameOriginOrNetwork.test.ts.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { RotateCcw, ShieldAlert, ShieldCheck } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { TooltipHint } from "@/components/ui/tooltip";
import { errorText } from "@/lib/api";
import { artefactFrameIsSafe, artefactPage, elementOf, elementSelector, type ArtefactDocument } from "@/lib/sources/artefact";
import type { SourceDetail } from "@/lib/sources/types";
import type { SourceViewerProps } from "../registry";
import marksScript from "./artefactMarks.js?raw";
import { useArtefactMarks } from "./useArtefactMarks";

const props = defineProps<SourceViewerProps>();
const emit = defineEmits<{ select: [selector: string] }>();
const { t } = useI18n();
const doc = ref<ArtefactDocument | null>(null);
const error = ref<string | null>(null);
const showRefs = ref(false);
/** Bumped by *Reload*: a page that tried to navigate away is left blank (the navigation is refused). */
const reloads = ref(0);
const safe = computed(() => artefactFrameIsSafe(doc.value));
const page = computed(() => (doc.value && safe.value ? artefactPage(doc.value, marksScript) : ""));
const chosen = computed(() => elementOf(props.selector));
/** The elements of this version that claims cite (the source view knows them; Verify shows one evidence alone). */
const cited = computed(() => {
    const evidence = props.mode === "view" ? ((props.source as Partial<SourceDetail>).evidence ?? []) : [];
    const keys = evidence.filter((e) => e.state === "current" && e.version === props.version).map((e) => elementOf(e.selector));
    return [...new Set(keys.filter((k): k is string => !!k))];
});
const frame = ref<HTMLIFrameElement | null>(null);
const { hidden } = useArtefactMarks({
    frame,
    elements: () => doc.value?.elements ?? [],
    marks: () => ({ chosen: chosen.value, cited: cited.value, pick: props.mode !== "focus" }),
    onPick: (key) => props.mode !== "focus" && emit("select", elementSelector(key)),
});
/** What the page cannot show about the chosen element: that it is not visible, or has nothing to judge. */
const note = computed(() => {
    const element = doc.value?.elements.find((e) => e.key === chosen.value);
    if (!element) return null;
    if (!element.chars) return t("sources.html.scriptOnly");
    return hidden.value === element.key ? t("sources.html.notVisible", { text: element.text ?? "" }) : null;
});

watch(() => [props.source.key, props.version] as const, async ([key, version], _old, onCleanup) => {
    let stale = false;
    onCleanup(() => (stale = true));
    error.value = null;
    doc.value = null;
    showRefs.value = false;
    try {
        const d = await props.api.document(key, version);
        if (!stale) doc.value = d;
    } catch (err) {
        if (!stale) error.value = errorText(err);
    }
}, { immediate: true });
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-source-viewer="html">
        <p v-if="error" class="p-3 text-xs text-destructive">{{ error }}</p>
        <p v-else-if="!doc" class="p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <template v-else>
            <div class="flex h-8 shrink-0 items-center gap-2 px-3 text-[11px] text-muted-foreground">
                <TooltipHint :text="t('sources.html.sandboxedHint')">
                    <span class="inline-flex items-center gap-1" data-artefact-sandboxed>
                        <ShieldCheck class="size-3.5" aria-hidden="true" />{{ t("sources.html.sandboxed") }}
                    </span>
                </TooltipHint>
                <span v-if="doc.scripts" class="tabular-nums">{{ t("sources.html.scripts", { n: doc.scripts }, doc.scripts) }}</span>
                <template v-if="doc.external_ref_count > 0">
                    <TooltipHint :text="doc.blocked ?? t('sources.html.blockedHint')">
                        <span class="inline-flex items-center rounded-full bg-accent-amber/15 px-1.5 py-px text-[10px] leading-4 font-medium text-accent-amber" data-artefact-blocked>
                            {{ t("sources.html.blocked", { n: doc.external_ref_count }, doc.external_ref_count) }}
                        </span>
                    </TooltipHint>
                    <Button variant="ghost" size="xs" class="h-6 text-[11px]" :aria-expanded="showRefs" data-artefact-refs-toggle @click="showRefs = !showRefs">
                        {{ showRefs ? t("sources.html.hideRefs") : t("sources.html.showRefs") }}
                    </Button>
                </template>
                <TooltipButton v-if="safe" variant="ghost" size="icon-xs" class="ml-auto" :tooltip="t('sources.html.reload')" data-artefact-reload @click="reloads++">
                    <RotateCcw class="size-3.5" />
                </TooltipButton>
            </div>
            <ul v-if="showRefs" class="max-h-32 shrink-0 divide-y divide-border/60 overflow-auto px-3 pb-1 text-[11px]" data-artefact-refs>
                <li v-for="(r, i) in doc.external_refs" :key="i" class="flex gap-2 py-0.5">
                    <span class="shrink-0 font-mono text-muted-foreground">{{ r.element }}[{{ r.attribute }}]</span>
                    <span class="min-w-0 truncate font-mono">{{ r.url }}</span>
                </li>
                <li v-if="doc.external_refs.length < doc.external_ref_count" class="py-0.5 text-muted-foreground">
                    {{ t("sources.html.moreRefs", { n: doc.external_ref_count - doc.external_refs.length }) }}
                </li>
            </ul>
            <p v-if="note" class="shrink-0 px-3 pb-1 text-[11px] text-accent-amber" role="status" data-artefact-note>{{ note }}</p>
            <!-- A page draws on a browser's white canvas: light, whatever the app's theme. -->
            <div class="relative min-h-0 min-w-0 flex-1 bg-white [color-scheme:light]">
                <iframe
                    v-if="safe"
                    ref="frame"
                    :key="`${doc.version}:${reloads}`"
                    sandbox="allow-scripts"
                    referrerpolicy="no-referrer"
                    allow=""
                    :srcdoc="page"
                    :title="t('sources.html.frameTitle', { name: source.name })"
                    class="block size-full border-0"
                    data-artefact-frame
                />
                <div v-else class="flex size-full items-center justify-center gap-2 p-6 text-xs text-destructive" role="alert" data-artefact-unsafe>
                    <ShieldAlert class="size-4 shrink-0" aria-hidden="true" />{{ t("sources.html.unsafe") }}
                </div>
            </div>
        </template>
    </div>
</template>
