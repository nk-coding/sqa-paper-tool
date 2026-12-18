<script setup lang="ts">
/**
 * The viewer's control row: page navigation, zoom, search, download.
 *
 * Always ONE row at the editor tab strip's height (h-10), however narrow the pane: the row is a
 * size container, and below 26rem the zoom group folds into a "more" menu (zoom out / in / fit
 * width, with the current zoom); below 17rem the "of N" label goes too. Page navigation, search
 * and download stay. Separation is the gap (`gap-x-3` between groups vs. `gap-0.5` inside; on a phone
 * 12 px inside too, so the 44 px tap targets around the 32 px buttons do not overlap, index.css).
 * The controls stay centred; the optional `status` slot (the editor's build state) sits at the left
 * end in a column as wide as the one on the right, and is the first thing clipped when room runs out;
 * the optional `actions` slot (the manuscript's "open in a separate window") at the right end.
 * On a phone (ADR 7) the row is 48 px for 44 px targets and keeps the page indicator, search, download
 * and the actions: paging is scrolling and zoom is a pinch there.
 */
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronDown, ChevronUp, Download, Ellipsis, Loader2, Maximize, Search, ZoomIn, ZoomOut } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
    DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { downloadFile } from "@/lib/download";

const props = defineProps<{
    currentPage: number;
    totalPages: number;
    zoomPct: number;
    searchOpen: boolean;
    downloadUrl?: string | null;
    downloadName?: string;
}>();

const emit = defineEmits<{
    goPage: [page: number];
    zoomIn: [];
    zoomOut: [];
    fitWidth: [];
    toggleSearch: [];
}>();

const { t } = useI18n();

// Fetched, not a plain link: a link would go out without the OIDC Bearer token (lib/download.ts).
const downloading = ref(false);
const downloadFailed = ref(false);
async function download() {
    if (!props.downloadUrl || downloading.value) return;
    downloading.value = true;
    downloadFailed.value = false;
    try {
        await downloadFile(props.downloadUrl, props.downloadName || "document.pdf");
    } catch {
        downloadFailed.value = true;
    } finally {
        downloading.value = false;
    }
}

// The input keeps what is typed until it is committed; the scroll position
// overwrites it only while it is not being edited.
const pageText = ref(String(props.currentPage));
const editing = ref(false);
watch(
    () => props.currentPage,
    (p) => {
        if (!editing.value) pageText.value = String(p);
    },
);

function commit() {
    const n = Number.parseInt(pageText.value, 10);
    if (Number.isFinite(n)) emit("goPage", n);
    pageText.value = String(props.currentPage);
}
</script>

<template>
    <div
        class="@container grid h-10 shrink-0 grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-x-3 overflow-hidden bg-tab-band px-2 phone:h-12 phone:gap-x-1 phone:px-1"
        data-testid="pdf-toolbar"
    >
        <div class="flex min-w-0 items-center gap-2 overflow-hidden" data-pdf-toolbar-status>
            <slot name="status" />
        </div>
        <div class="flex items-center justify-center gap-x-3">
            <div class="flex shrink-0 items-center gap-0.5 phone:gap-3">
                <TooltipButton
                    variant="ghost"
                    size="icon-sm"
                    class="phone:hidden"
                    :disabled="currentPage <= 1"
                    :tooltip="t('pdf.prevPage')"
                    @click="emit('goPage', currentPage - 1)"
                >
                    <ChevronUp class="size-4" />
                </TooltipButton>
                <Input
                    v-model="pageText"
                    inputmode="numeric"
                    class="h-7 w-11 px-1 text-center text-xs tabular-nums md:text-xs"
                    :aria-label="t('pdf.pageInput')"
                    @focus="editing = true; ($event.target as HTMLInputElement).select()"
                    @blur="editing = false; commit()"
                    @keydown.enter.prevent="commit(); ($event.target as HTMLInputElement).select()"
                    @keydown.esc="pageText = String(currentPage); ($event.target as HTMLInputElement).blur()"
                />
                <span class="whitespace-nowrap px-1 text-xs text-muted-foreground @max-[17rem]:hidden">
                    {{ t("pdf.pageOf", { total: totalPages }) }}
                </span>
                <TooltipButton
                    variant="ghost"
                    size="icon-sm"
                    class="phone:hidden"
                    :disabled="currentPage >= totalPages"
                    :tooltip="t('pdf.nextPage')"
                    @click="emit('goPage', currentPage + 1)"
                >
                    <ChevronDown class="size-4" />
                </TooltipButton>
            </div>

            <div class="flex shrink-0 items-center gap-0.5 phone:gap-3 @max-[26rem]:hidden">
                <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('pdf.zoomOut')" @click="emit('zoomOut')">
                    <ZoomOut class="size-4" />
                </TooltipButton>
                <span class="w-10 text-center text-xs tabular-nums text-muted-foreground">{{ zoomPct }}%</span>
                <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('pdf.zoomIn')" @click="emit('zoomIn')">
                    <ZoomIn class="size-4" />
                </TooltipButton>
                <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('pdf.fitWidth')" @click="emit('fitWidth')">
                    <Maximize class="size-4" />
                </TooltipButton>
            </div>

            <div class="flex shrink-0 items-center gap-0.5 phone:gap-3">
                <DropdownMenu>
                    <DropdownMenuTrigger as-child>
                        <TooltipButton variant="ghost" size="icon-sm" class="hidden @max-[26rem]:inline-flex phone:hidden!" :tooltip="t('pdf.more')" data-testid="pdf-more">
                            <Ellipsis class="size-4" />
                        </TooltipButton>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                        <DropdownMenuLabel class="text-xs tabular-nums text-muted-foreground">{{ t("pdf.zoom", { pct: zoomPct }) }}</DropdownMenuLabel>
                        <DropdownMenuSeparator />
                        <DropdownMenuItem @select="emit('zoomOut')"><ZoomOut />{{ t("pdf.zoomOut") }}</DropdownMenuItem>
                        <DropdownMenuItem @select="emit('zoomIn')"><ZoomIn />{{ t("pdf.zoomIn") }}</DropdownMenuItem>
                        <DropdownMenuItem @select="emit('fitWidth')"><Maximize />{{ t("pdf.fitWidth") }}</DropdownMenuItem>
                    </DropdownMenuContent>
                </DropdownMenu>
                <TooltipButton
                    :variant="searchOpen ? 'secondary' : 'ghost'"
                    size="icon-sm"
                    :aria-pressed="searchOpen"
                    :tooltip="t('pdf.openSearch')"
                    @click="emit('toggleSearch')"
                >
                    <Search class="size-4" />
                </TooltipButton>
                <TooltipButton
                    v-if="downloadUrl"
                    variant="ghost"
                    size="icon-sm"
                    :class="downloadFailed && 'text-destructive'"
                    :disabled="downloading"
                    :tooltip="downloadFailed ? t('pdf.downloadFailed') : t('pdf.download')"
                    data-testid="pdf-download"
                    @click="download"
                >
                    <Loader2 v-if="downloading" class="size-4 animate-spin" />
                    <Download v-else class="size-4" />
                </TooltipButton>
            </div>
        </div>
        <div class="flex min-w-0 items-center justify-end gap-0.5 overflow-hidden phone:gap-3" data-pdf-toolbar-actions>
            <slot name="actions" />
        </div>
    </div>
</template>
