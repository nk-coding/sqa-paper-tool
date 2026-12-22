<script setup lang="ts">
/**
 * A web link (ADR 2 §9, §11): the extracted text layer in our own typography (headings by level,
 * paragraphs), never the fetched HTML, so a viewer's browser loads nothing from the page's host. The
 * header carries the URL, the fetch date and state and *Refetch*. Selecting text cites the sentences it
 * touches (`s:a-b`), a click on a paragraph cites it (`p:n`), a heading's button its section (`sec:n`);
 * the cited passage is marked and, when it comes from outside (Verify, a link), scrolled into view.
 * Ctrl/Cmd+F finds in the text (`Findable`). A code link (and a plain-text link whose cited span is lines)
 * shows its lines in read-only Monaco instead, like a code source: selecting lines cites `L<a>-L<b>`.
 */
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Hash } from "@lucide/vue";
import Findable from "@/components/common/find/Findable.vue";
import { TooltipButton } from "@/components/ui/button";
import { errorText } from "@/lib/api";
import { linesSelector, parseLines, type LineSpan } from "@/lib/sources/address";
import type { SourceBrief } from "@/lib/sources/types";
import { blockPieces, passageMarks, passageSelector, sectionOfHeading, selectionSelector, showsLines, type WebBlock } from "@/lib/sources/web";
import { scrollIntoContainer } from "@/lib/utils";
import MonacoText from "../MonacoText.vue";
import { languageFile } from "../monacoText";
import type { SourceViewerProps } from "../registry";
import WebFetchBar from "./WebFetchBar.vue";
import { loadWebLayer, type WebVersionText } from "./webLayer";

const props = defineProps<SourceViewerProps>();
const emit = defineEmits<{ select: [selector: string]; saved: [source: SourceBrief] }>();
const { t } = useI18n();
const data = ref<WebVersionText | null>(null);
const error = ref<string | null>(null);
const article = ref<HTMLElement | null>(null);
/** The last selector this viewer chose itself (no scrolling to it: the reader is looking at it). */
let own: string | null = null;

watch(() => [props.source.id, props.version] as const, async ([id, version], _old, onCleanup) => {
    let stale = false;
    onCleanup(() => (stale = true));
    error.value = null;
    data.value = null;
    try {
        const value = await loadWebLayer(props.api, id, props.source.key, version);
        if (!stale) data.value = value;
    } catch (err) {
        if (!stale) error.value = errorText(err);
    }
}, { immediate: true });

/** Blocks with their sentences cut out, and the section a heading opens (`sec:<n>`). */
const blocks = computed(() => {
    const layer = data.value?.layer;
    return (layer?.blocks ?? []).map((b) => ({ ...b, pieces: blockPieces(b), section: b.level ? (sectionOfHeading(layer!, b.no)?.no ?? null) : null }));
});
const marks = computed(() => passageMarks(data.value?.layer ?? null, props.selector));
const selecting = computed(() => props.mode !== "focus");
const lineView = computed(() => showsLines(data.value?.layer ?? null, props.selector));

function lines(span: LineSpan) {
    choose(linesSelector(span.start, span.end));
}

function tagOf(b: WebBlock): string {
    return b.level >= 1 && b.level <= 6 ? `h${b.level}` : "p";
}
const HEADING = ["", "text-xl font-semibold", "text-lg font-semibold", "text-base font-semibold", "text-sm font-semibold", "text-sm font-semibold", "text-sm font-medium"];

function choose(selector: string | null) {
    if (!selector || !selecting.value) return;
    own = selector;
    emit("select", selector);
}

function pointOf(node: Node | null): { block: number | null; sentence: number | null } {
    const el = node ? (node.nodeType === Node.ELEMENT_NODE ? (node as Element) : node.parentElement) : null;
    if (!el || !article.value?.contains(el)) return { block: null, sentence: null };
    const s = el.closest<HTMLElement>("[data-s]")?.dataset.s;
    const b = el.closest<HTMLElement>("[data-block]")?.dataset.block;
    return { block: b ? Number(b) : null, sentence: s ? Number(s) : null };
}

/** A drag over text cites its sentences; a plain click on a paragraph cites the paragraph. */
function onMouseup(e: MouseEvent) {
    if (!selecting.value || (e.target as Element | null)?.closest?.("button")) return;
    const sel = window.getSelection();
    if (sel && !sel.isCollapsed) {
        const picked = selectionSelector(pointOf(sel.anchorNode), pointOf(sel.focusNode));
        if (picked) sel.removeAllRanges();
        return choose(picked);
    }
    const block = pointOf(e.target as Node).block;
    if (block !== null) choose(passageSelector("p", block));
}

/** Bring a passage chosen elsewhere into view (centred), once the text is there. */
watch(() => [marks.value, props.selector] as const, async ([m, selector]) => {
    if (m.first === null || selector === own) return;
    await nextTick();
    const first = [...m.sentences][0];
    const el = article.value?.querySelector(first ? `[data-s="${first}"]` : `[data-block="${m.first}"]`);
    if (el) scrollIntoContainer(el, { block: "center" });
}, { flush: "post" });

function updated(source: SourceBrief) {
    emit("saved", source);
}
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-source-viewer="web">
        <WebFetchBar :api="api" :source="source" :meta="data?.meta ?? null" :can-refetch="editable" @updated="updated" />
        <p v-if="error" class="p-3 text-xs text-destructive">{{ error }}</p>
        <p v-else-if="!data" class="p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
        <MonacoText
            v-else-if="lineView"
            :text="data.layer.line_text ?? ''"
            :format="data.layer.language ?? 'plaintext'"
            :file="languageFile(source)"
            read-only
            :highlight="parseLines(selector)"
            :label="source.name"
            data-web-lines
            @lines="lines"
        />
        <p v-else-if="!blocks.length" class="p-3 text-xs text-muted-foreground" data-web-empty>{{ t("sources.web.empty") }}</p>
        <Findable v-else class="min-h-0 flex-1">
            <div class="min-h-0 flex-1 overflow-auto">
                <article
                    ref="article"
                    class="mx-auto max-w-[44rem] px-6 py-4 text-sm leading-relaxed"
                    :class="selecting && 'cursor-text'"
                    :aria-label="source.name"
                    data-web-text
                    @mouseup="onMouseup"
                >
                    <component
                        :is="tagOf(b)"
                        v-for="b in blocks"
                        :key="b.no"
                        class="group relative -mx-2 rounded-sm px-2 break-words whitespace-pre-wrap"
                        :class="[b.level ? `${HEADING[b.level]} mt-5 mb-2 leading-snug` : 'my-2', marks.blocks.has(b.no) && 'bg-accent-blue/12 shadow-[inset_3px_0_0_var(--accent-blue)]']"
                        :data-block="b.no"
                        :data-cited="marks.blocks.has(b.no) || undefined"
                    >
                        <span
                            v-for="(piece, i) in b.pieces"
                            :key="i"
                            :data-s="piece.no ?? undefined"
                            :class="piece.no !== null && marks.sentences.has(piece.no) && 'rounded-sm bg-accent-blue/20'"
                            :data-cited="(piece.no !== null && marks.sentences.has(piece.no)) || undefined"
                        >{{ piece.text }}</span>
                        <TooltipButton
                            v-if="b.section !== null && selecting"
                            variant="ghost"
                            size="icon-xs"
                            class="ml-1 align-middle opacity-0 group-hover:opacity-100 phone:opacity-100 focus-visible:opacity-100"
                            :tooltip="t('sources.web.citeSection', { n: b.section })"
                            :data-web-cite-section="b.section"
                            @click="choose(passageSelector('sec', b.section))"
                        >
                            <Hash class="size-3" />
                        </TooltipButton>
                    </component>
                </article>
            </div>
        </Findable>
    </div>
</template>
