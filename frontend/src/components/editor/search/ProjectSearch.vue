<script setup lang="ts">
/**
 * Search (and replace) across the project's text files: the side panel of the project rail's
 * Search & replace section. Results are grouped by file with the matched line; a click (or ↑/↓ and Enter, lib/rowList.ts) opens the match. Replace
 * works per match, per file or for the whole project (the latter two after a confirm with the
 * count); the server refuses when the files changed since the search (409) and we search again.
 *
 * UX after mdeo-cloud's workbench search panel and VS Code (reimplemented, see results.ts).
 */
import { computed, inject, nextTick, onBeforeUnmount, ref, shallowRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { watchDebounced } from "@vueuse/core";
import { ChevronRight, Ellipsis, RefreshCw, Replace, ReplaceAll } from "@lucide/vue";
import {
    AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
    AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ApiError } from "@/lib/api";
import { useRowListKeys } from "@/lib/rowList";
import { EDITOR_CTX } from "../context";
import { searchApi, type FileResult, type ReplaceRequest, type SearchMatch, type SearchOptions, type SearchResult } from "./api";
import { LEFT_PANE } from "./leftPane";
import { expectedCounts, previewParts, replacementPreview, resultRows } from "./results";
import SearchToggles from "./SearchToggles.vue";

const { t } = useI18n();
const ctx = inject(EDITOR_CTX)!;
const pane = inject(LEFT_PANE, null);
const api = searchApi(ctx.projectId, { shareToken: ctx.shareToken, get guestName() { return ctx.guestName.value; } });

const opts = ref<SearchOptions>({ q: "", regex: false, case: false, word: false, include: "", exclude: "" });
const replacement = ref("");
const replaceOpen = ref(false);
const filtersOpen = ref(false);
const result = shallowRef<SearchResult | null>(null);
const searched = ref<SearchOptions | null>(null);
const loading = ref(false);
const error = ref<string | null>(null);
const notice = ref<string | null>(null);
const collapsed = ref(new Set<string>());
/** Files of a pending "replace all" (kept when the dialog closes, the action reads them). */
const confirmFiles = shallowRef<FileResult[]>([]);
const confirmOpen = ref(false);
const input = ref<InstanceType<typeof Input> | null>(null);
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);
let inflight: AbortController | null = null;

const rows = computed(() => resultRows(result.value?.files ?? [], collapsed.value));
const writable = computed(() => (result.value?.files ?? []).filter((f) => !f.generated));
const showReplace = computed(() => replaceOpen.value && ctx.canEdit.value);

const status = computed(() => {
    const r = result.value;
    if (loading.value && !r) return t("editor.search.searching");
    if (!r || !searched.value) return "";
    if (!r.total) return t("editor.search.noResults");
    const files = t("editor.search.inFiles", { n: r.file_count }, r.file_count);
    if (r.truncated) return t("editor.search.truncated", { n: r.listed, files });
    return `${t("editor.search.results", { n: r.total }, r.total)} ${files}`;
});

async function run(): Promise<void> {
    inflight?.abort();
    const o = { ...opts.value };
    if (!o.q) {
        result.value = searched.value = null;
        error.value = null;
        return;
    }
    const ctl = (inflight = new AbortController());
    loading.value = true;
    try {
        const r = await api.search(o, ctl.signal);
        if (ctl !== inflight) return;
        result.value = r;
        searched.value = o;
        error.value = null;
    } catch (err) {
        if (ctl !== inflight || (err as Error).name === "AbortError") return;
        error.value = err instanceof ApiError ? err.detail : String(err);
        result.value = null;
    } finally {
        if (ctl === inflight) loading.value = false;
    }
}

watchDebounced(opts, () => void run(), { debounce: 250, maxWait: 800, deep: true });
const offFiles = ctx.onEvent("files", () => {
    if (searched.value) void run();
});
onBeforeUnmount(() => {
    offFiles();
    inflight?.abort();
});

// Ctrl/Cmd+Shift+F (project shell) focuses the field, seeded with the editor's selection.
watch(() => pane?.focusRequest.value, async (req) => {
    if (!req) return;
    if (req.seed) opts.value.q = req.seed;
    await nextTick();
    const el = (input.value?.$el ?? null) as HTMLInputElement | null;
    el?.focus();
    el?.select();
}, { immediate: true });

function toggleFile(id: string): void {
    const next = new Set(collapsed.value);
    if (!next.delete(id)) next.add(id);
    collapsed.value = next;
}

function open(file: FileResult, m: SearchMatch): void {
    ctx.openFile(file.file_id, { from: m.from, to: m.to });
}

async function replace(body: Omit<ReplaceRequest, keyof SearchOptions | "replacement">): Promise<void> {
    const o = searched.value;
    if (!o) return;
    try {
        const r = await api.replace({ ...o, replacement: replacement.value, ...body });
        notice.value = t("editor.search.replaced", { n: r.total }, r.total);
    } catch (err) {
        const changed = err instanceof ApiError && err.status === 409;
        notice.value = changed ? t("editor.search.changed") : err instanceof ApiError ? err.detail : String(err);
    }
    await run();
}

function replaceMatch(file: FileResult, m: SearchMatch): void {
    void replace({ files: [file.file_id], match_from: m.from, expected_counts: { [file.file_id]: file.count } });
}

function askReplace(files: FileResult[]): void {
    confirmFiles.value = files;
    confirmOpen.value = true;
}

function confirmReplace(): void {
    const files = confirmFiles.value;
    confirmOpen.value = false;
    void replace({ files: files.map((f) => f.file_id), expected_counts: expectedCounts(files) });
}

const confirmCount = computed(() => confirmFiles.value.reduce((n, f) => n + f.count, 0));
const confirmText = computed(() =>
    t("editor.search.confirmText", {
        n: confirmCount.value,
        files: t("editor.search.inFiles", { n: confirmFiles.value.length }, confirmFiles.value.length),
        replacement: replacement.value,
    }, confirmCount.value),
);

function onInputKeydown(e: KeyboardEvent): void {
    if (e.key === "Enter") {
        e.preventDefault();
        void run();
    }
}
</script>

<template>
    <div class="flex h-full min-h-0 flex-col">
        <div class="flex shrink-0 flex-col gap-1.5 border-b border-border px-2 py-2">
            <div class="flex items-start gap-1">
                <TooltipButton
                    v-if="ctx.canEdit.value"
                    variant="ghost"
                    size="icon-sm"
                    class="size-8 shrink-0"
                    side="bottom"
                    :tooltip="t('editor.search.toggleReplace')"
                    :aria-expanded="replaceOpen"
                    @click="replaceOpen = !replaceOpen"
                >
                    <ChevronRight class="size-3.5 transition-transform" :class="replaceOpen ? 'rotate-90' : ''" />
                </TooltipButton>
                <div class="flex min-w-0 flex-1 flex-col gap-1.5">
                    <div class="relative">
                        <Input
                            ref="input"
                            v-model="opts.q"
                            class="h-8 pr-21 text-xs md:text-xs"
                            :aria-invalid="!!error || undefined"
                            :placeholder="t('editor.search.projectPlaceholder')"
                            :aria-label="t('editor.search.projectPlaceholder')"
                            @keydown="onInputKeydown"
                        />
                        <SearchToggles
                            v-model:case-sensitive="opts.case"
                            v-model:whole-word="opts.word"
                            v-model:regexp="opts.regex"
                            class="absolute top-1/2 right-1 -translate-y-1/2"
                        />
                    </div>
                    <div v-if="showReplace" class="flex items-center gap-1">
                        <Input
                            v-model="replacement"
                            class="h-8 text-xs md:text-xs"
                            :placeholder="t('editor.search.replace')"
                            :aria-label="t('editor.search.replace')"
                        />
                        <TooltipButton
                            variant="ghost"
                            size="icon-sm"
                            class="shrink-0"
                            side="bottom"
                            :tooltip="result?.truncated ? t('editor.search.replaceAllTruncated') : t('editor.search.replaceAll')"
                            :disabled="!writable.length || !!result?.truncated || loading"
                            @click="askReplace(writable)"
                        >
                            <ReplaceAll class="size-4" />
                        </TooltipButton>
                    </div>
                </div>
            </div>
            <div class="flex items-center gap-1 pl-9">
                <p class="min-w-0 flex-1 truncate text-[11px]" :class="error ? 'text-destructive' : 'text-muted-foreground'" aria-live="polite">
                    {{ error ?? notice ?? status }}
                </p>
                <TooltipButton variant="ghost" size="icon-sm" class="size-6" side="bottom" :tooltip="t('editor.search.refresh')" :disabled="!opts.q" @click="notice = null; run()">
                    <RefreshCw class="size-3.5" :class="loading ? 'animate-spin' : ''" />
                </TooltipButton>
                <TooltipButton variant="ghost" size="icon-sm" class="size-6" side="bottom" :tooltip="t('editor.search.filters')" :aria-expanded="filtersOpen" @click="filtersOpen = !filtersOpen">
                    <Ellipsis class="size-3.5" />
                </TooltipButton>
            </div>
            <div v-if="filtersOpen" class="flex flex-col gap-1.5 pl-9">
                <Input v-model.lazy="opts.include" class="h-7 text-xs md:text-xs" :placeholder="t('editor.search.include')" :aria-label="t('editor.search.include')" />
                <Input v-model.lazy="opts.exclude" class="h-7 text-xs md:text-xs" :placeholder="t('editor.search.exclude')" :aria-label="t('editor.search.exclude')" />
            </div>
        </div>
        <ul ref="list" class="min-h-0 flex-1 overflow-auto py-1 text-xs" role="tree">
            <li v-for="row in rows" :key="row.key" class="group row-focus relative" data-row>
                <template v-if="row.kind === 'file'">
                    <button type="button" class="flex h-6 w-full items-center gap-1 px-2 text-left hover:bg-accent/60" :aria-expanded="!row.collapsed" data-row-main @click="toggleFile(row.file.file_id)">
                        <ChevronRight class="size-3.5 shrink-0 transition-transform" :class="row.collapsed ? '' : 'rotate-90'" />
                        <span class="truncate font-medium">{{ row.name }}</span>
                        <span class="min-w-0 flex-1 truncate text-muted-foreground">{{ row.folder }}</span>
                        <span v-if="row.file.generated" class="shrink-0 rounded-full bg-muted px-1.5 text-[10px] text-muted-foreground">{{ t("editor.search.generated") }}</span>
                        <span class="shrink-0 rounded-full bg-muted px-1.5 tabular-nums text-muted-foreground">{{ row.file.count }}</span>
                    </button>
                    <TooltipButton
                        v-if="showReplace && !row.file.generated"
                        variant="ghost"
                        size="icon-sm"
                        class="absolute top-0 right-1 hidden size-6 bg-background group-hover:inline-flex"
                        :tooltip="t('editor.search.replaceAllInFile')"
                        :disabled="!!result?.truncated && row.file.count !== row.file.matches.length"
                        @click="askReplace([row.file])"
                    >
                        <ReplaceAll class="size-3.5" />
                    </TooltipButton>
                </template>
                <template v-else>
                    <button type="button" class="flex h-6 w-full items-center pr-2 pl-7 text-left hover:bg-accent/60" data-row-main @click="open(row.file, row.match)">
                        <span class="truncate font-mono text-[11px]">
                            <span class="text-muted-foreground">{{ previewParts(row.match).before }}</span>
                            <span v-if="showReplace && replacement" class="rounded-sm bg-destructive/15 line-through">{{ row.match.match }}</span>
                            <span v-if="showReplace && replacement" class="rounded-sm bg-accent-blue/20">{{ replacementPreview(searched ?? opts, row.match.match, replacement) }}</span>
                            <span v-else class="rounded-sm bg-accent-amber/35 text-foreground">{{ row.match.match }}</span>
                            <span class="text-muted-foreground">{{ row.match.after }}</span>
                        </span>
                    </button>
                    <TooltipButton
                        v-if="showReplace && !row.file.generated"
                        variant="ghost"
                        size="icon-sm"
                        class="absolute top-0 right-1 hidden size-6 bg-background group-hover:inline-flex"
                        :tooltip="t('editor.search.replaceOne')"
                        @click="replaceMatch(row.file, row.match)"
                    >
                        <Replace class="size-3.5" />
                    </TooltipButton>
                </template>
            </li>
        </ul>
        <AlertDialog v-model:open="confirmOpen">
            <AlertDialogContent>
                <AlertDialogHeader>
                    <AlertDialogTitle>{{ t("editor.search.confirmTitle") }}</AlertDialogTitle>
                    <AlertDialogDescription>{{ confirmText }}</AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                    <AlertDialogCancel>{{ t("shell.common.cancel") }}</AlertDialogCancel>
                    <AlertDialogAction @click="confirmReplace">{{ t("editor.search.replaceAll") }}</AlertDialogAction>
                </AlertDialogFooter>
            </AlertDialogContent>
        </AlertDialog>
    </div>
</template>
