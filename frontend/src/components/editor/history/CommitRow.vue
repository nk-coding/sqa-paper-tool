<script setup lang="ts">
/** One commit of the project history: its files, a diff per file, restore (editors). */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronDown, ChevronRight, RotateCcw } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { TooltipHint } from "@/components/ui/tooltip";
import { errorText } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Commit } from "@/lib/writing/types";
import { useSession } from "../shell/inject";
import DiffView from "./DiffView.vue";

const props = defineProps<{ commit: Commit; version?: string | null }>();
const emit = defineEmits<{ restored: [] }>();
const { t, locale } = useI18n();
const session = useSession();

const open = ref(false);
const shownPath = ref<string | null>(null);
const diff = ref<string | null>(null);
const error = ref<string | null>(null);
const confirming = ref<string | null>(null);

async function showDiff(path: string) {
    if (shownPath.value === path) return void (shownPath.value = null);
    shownPath.value = path;
    diff.value = null;
    try {
        const res = await session.api.diff(props.commit.sha, path);
        diff.value = res.files.map((f) => f.diff).join("\n");
    } catch (err) {
        error.value = errorText(err);
    }
}

/** Restore a file (or, with `null`, every file) as of this commit; asks once more first. */
async function restore(path: string | null) {
    const key = path ?? "*";
    if (confirming.value !== key) {
        confirming.value = key;
        window.setTimeout(() => confirming.value === key && (confirming.value = null), 3000);
        return;
    }
    confirming.value = null;
    try {
        await session.api.restore(props.commit.sha, path ? [path] : undefined);
        emit("restored");
    } catch (err) {
        error.value = errorText(err);
    }
}
</script>

<template>
    <li class="text-xs">
        <button type="button" class="row-focus flex w-full items-start gap-1.5 px-2 py-1.5 text-left hover:bg-accent/60" :aria-expanded="open" data-row @click="open = !open">
            <component :is="open ? ChevronDown : ChevronRight" class="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
            <span class="min-w-0 flex-1">
                <span class="block truncate font-medium">{{ commit.message || commit.sha.slice(0, 8) }}</span>
                <span class="block truncate text-[11px] text-muted-foreground">
                    <template v-if="commit.pushed_by">{{ t("editor.history.pushedBy", { pusher: commit.pushed_by.name, authors: commit.authors.join(", ") }) }}</template>
                    <template v-else>{{ commit.authors.join(", ") }}</template>
                    · {{ formatDateTime(commit.at, locale) }}
                </span>
            </span>
            <span v-if="version" class="shrink-0 rounded-full bg-accent-blue/15 px-1.5 py-0.5 text-[10px] text-accent-blue">{{ version }}</span>
            <span class="shrink-0 font-mono text-[10px] text-muted-foreground">{{ commit.sha.slice(0, 7) }}</span>
        </button>
        <div v-if="open" class="space-y-1 pb-2 pl-7 pr-2">
            <ul>
                <li v-for="f in commit.files" :key="f.path" class="flex items-center gap-1.5">
                    <span class="w-3 font-mono text-[10px] text-muted-foreground">{{ f.status }}</span>
                    <button type="button" class="min-w-0 flex-1 truncate text-left font-mono hover:underline" @click="showDiff(f.path)">{{ f.path }}</button>
                    <TooltipHint v-if="session.ctx.canEdit.value && f.status !== 'D'" :text="t('editor.history.restoreFileHint')">
                        <Button variant="ghost" size="xs" :class="confirming === f.path ? 'text-destructive' : ''" @click="restore(f.path)">
                            <RotateCcw class="size-3" />{{ confirming === f.path ? t("editor.history.confirm") : t("editor.history.restore") }}
                        </Button>
                    </TooltipHint>
                </li>
            </ul>
            <p v-if="error" class="text-destructive">{{ error }}</p>
            <template v-if="shownPath">
                <p v-if="diff === null && !error" class="text-muted-foreground">{{ t("shell.common.loading") }}</p>
                <DiffView v-else-if="diff !== null" :diff="diff" />
            </template>
            <Button v-if="session.ctx.canEdit.value" variant="outline" size="xs" :class="confirming === '*' ? 'text-destructive' : ''" @click="restore(null)">
                <RotateCcw class="size-3" />{{ confirming === "*" ? t("editor.history.confirm") : t("editor.history.restoreAll") }}
            </Button>
        </div>
    </li>
</template>
