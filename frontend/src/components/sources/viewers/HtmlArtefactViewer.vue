<script setup lang="ts">
/**
 * An HTML artefact (ADR 2 §9; rules in docs/develop/claim-verification.md "The sandboxed viewer"): the
 * page runs in `<iframe sandbox="allow-scripts">` from `srcdoc` only, an opaque origin with the server's
 * no-network policy in front of it, rendered only after that policy is checked against the ADR's
 * literal. Nothing comes back from the frame (no `message` listener): what can be cited is the
 * *Elements* list beside it, the static text the checker judges; choosing one selects `el:<key>`.
 * Guard: htmlArtefactFrameIsSandboxedWithoutSameOriginOrNetwork.test.ts.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { RotateCcw, ShieldAlert, ShieldCheck } from "@lucide/vue";
import Findable from "@/components/common/find/Findable.vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { TooltipHint } from "@/components/ui/tooltip";
import { errorText } from "@/lib/api";
import { artefactFrameIsSafe, elementOf, elementSelector, type ArtefactDocument } from "@/lib/sources/artefact";
import type { SourceViewerProps } from "../registry";
import ArtefactElementList from "./ArtefactElementList.vue";

const props = defineProps<SourceViewerProps>();
const emit = defineEmits<{ select: [selector: string] }>();
const { t } = useI18n();
const doc = ref<ArtefactDocument | null>(null);
const error = ref<string | null>(null);
const showRefs = ref(false);
/** Bumped by *Reload*: a page that tried to navigate away is left blank (the navigation is refused). */
const reloads = ref(0);
const safe = computed(() => artefactFrameIsSafe(doc.value));
const chosen = computed(() => elementOf(props.selector));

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

function choose(key: string) {
    if (props.mode !== "focus") emit("select", elementSelector(key));
}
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
            <div class="flex min-h-0 flex-1" :class="mode === 'pick' ? 'flex-col' : 'flex-row'">
                <!-- A page draws on a browser's white canvas: light, whatever the app's theme. -->
                <div class="relative min-h-0 min-w-0 flex-1 bg-white [color-scheme:light]" :class="mode === 'pick' && 'max-h-[45%]'">
                    <iframe
                        v-if="safe"
                        :key="`${doc.version}:${reloads}`"
                        sandbox="allow-scripts"
                        referrerpolicy="no-referrer"
                        allow=""
                        :srcdoc="doc.srcdoc"
                        :title="t('sources.html.frameTitle', { name: source.name })"
                        class="block size-full border-0"
                        data-artefact-frame
                    />
                    <div v-else class="flex size-full items-center justify-center gap-2 p-6 text-xs text-destructive" role="alert" data-artefact-unsafe>
                        <ShieldAlert class="size-4 shrink-0" aria-hidden="true" />{{ t("sources.html.unsafe") }}
                    </div>
                </div>
                <!-- The frame's page cannot be searched from here (nothing comes back from it); Ctrl/Cmd+F
                     inside the frame is the browser's. The Elements list, its static text, can. -->
                <Findable class="min-h-0 shrink-0" :class="mode === 'pick' ? 'flex-1 border-t border-border/60' : 'w-80 max-w-[45%] border-l border-border/60'">
                    <ArtefactElementList
                        class="min-h-0 flex-1"
                        :elements="doc.elements"
                        :truncated="doc.elements_truncated"
                        :chosen="chosen"
                        :read-only="mode === 'focus'"
                        @choose="choose"
                    />
                </Findable>
            </div>
        </template>
    </div>
</template>
