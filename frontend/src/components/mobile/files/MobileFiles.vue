<script setup lang="ts">
/**
 * The project's files on a phone, read-only (ADR 7 §3, decision 5: the source editor stays on the
 * desktop): the files as rows (name, folder), a row opens the file's text (`?path=`) with line numbers
 * and find; no Monaco, no writing. Binary files are listed but not shown.
 */
import { TooltipHint } from "@/components/ui/tooltip";
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink, useRoute } from "vue-router";
import { FileText, Search } from "@lucide/vue";
import Findable from "@/components/common/find/Findable.vue";
import { fetchProjectText } from "@/components/editor/pdf/useManuscriptPdf";
import { useSession } from "@/components/editor/shell/inject";
import { useProjectShell } from "@/components/layout/projectShell";
import { errorText } from "@/lib/api";
import { useRowListKeys } from "@/lib/rowList";
import { findByPath } from "@/lib/writing/tree";
import MobileTopBar from "../MobileTopBar.vue";

const { t } = useI18n();
const route = useRoute();
const session = useSession();
const shell = useProjectShell();
const path = computed(() => (typeof route.query.path === "string" ? route.query.path : null));
const files = computed(() => session.files.value.filter((f) => f.kind !== "folder").sort((x, y) => x.path.localeCompare(y.path)));
const split = (p: string) => ({ name: p.split("/").pop() ?? p, dir: p.includes("/") ? p.slice(0, p.lastIndexOf("/")) : "" });
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

const file = computed(() => (path.value ? findByPath(session.files.value, path.value) : null));
const lines = ref<string[] | null>(null);
const error = ref<string | null>(null);
watch(() => [file.value?.id, file.value?.updated_at] as const, async () => {
    const f = file.value;
    lines.value = null;
    error.value = null;
    if (!f || f.kind !== "text") return;
    try {
        lines.value = (await fetchProjectText(session, f.id, f.updated_at ?? null)).split("\n");
    } catch (err) {
        error.value = errorText(err);
    }
}, { immediate: true });
const findable = ref<InstanceType<typeof Findable> | null>(null);
const back = computed(() => (path.value && shell ? shell.to("files") : shell?.guest ? null : { name: "projects" }));
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col" data-mobile-screen="files">
        <MobileTopBar
            :title="path ? split(path).name : t('mobile.more.files')"
            :subtitle="path ? split(path).dir : (shell?.project.value?.title ?? '')"
            :back="back"
            :back-label="path ? t('mobile.top.back') : t('mobile.top.backToProjects')"
            :bell="!shell?.guest"
        >
            <template v-if="lines" #action>
                <TooltipHint :text="t('mobile.files.find')" side="bottom">
                    <button type="button" class="flex size-11 shrink-0 items-center justify-center rounded-md" :aria-label="t('mobile.files.find')" data-mobile-find @click="findable?.show()">
                        <Search class="size-5" />
                    </button>
                </TooltipHint>
            </template>
        </MobileTopBar>
        <div class="sheet mx-1.5 mb-1.5 flex min-h-0 flex-1 flex-col overflow-hidden">
            <template v-if="path">
                <p v-if="!file" class="p-6 text-sm text-muted-foreground">{{ t("mobile.files.missing") }}</p>
                <p v-else-if="file.kind !== 'text'" class="p-6 text-sm text-muted-foreground">{{ t("mobile.files.binary") }}</p>
                <p v-else-if="error" class="p-6 text-sm text-destructive">{{ error }}</p>
                <p v-else-if="!lines" class="p-6 text-sm text-muted-foreground">{{ t("shell.common.loading") }}</p>
                <Findable v-else ref="findable" class="min-h-0 flex-1">
                    <div class="min-h-0 flex-1 overflow-auto py-2 font-mono text-[13px] leading-5" data-file-text>
                        <div v-for="(l, i) in lines" :key="i" class="flex">
                            <span class="w-10 shrink-0 pr-2 text-right text-muted-foreground select-none">{{ i + 1 }}</span>
                            <span class="min-w-0 pr-3 whitespace-pre-wrap break-words">{{ l || " " }}</span>
                        </div>
                    </div>
                </Findable>
            </template>
            <template v-else>
                <p class="shrink-0 bg-panel-header px-4 py-2 text-xs text-muted-foreground">{{ t("mobile.files.readOnly") }}</p>
                <ul ref="list" class="min-h-0 flex-1 divide-y divide-border overflow-y-auto" data-mobile-files>
                    <li v-for="f in files" :key="f.id" class="row-focus" data-row>
                        <RouterLink :to="{ query: { path: f.path } }" class="flex min-h-12 items-center gap-3 px-4 py-2" data-row-main :data-file="f.path">
                            <FileText class="size-4 shrink-0 text-muted-foreground" />
                            <span class="min-w-0 flex-1">
                                <span class="block truncate text-sm">{{ split(f.path).name }}</span>
                                <span v-if="split(f.path).dir" class="block truncate text-xs text-muted-foreground">{{ split(f.path).dir }}</span>
                            </span>
                        </RouterLink>
                    </li>
                </ul>
            </template>
        </div>
    </div>
</template>
