<script setup lang="ts">
/**
 * The project's files on a phone, read-only (ADR 7 §3, decision 5: the source editor stays on the
 * desktop): the file tree (MobileFileTree), a tap on a file opens it (`?path=`): a text file with line
 * numbers and find (no Monaco, no writing), a PDF in the phone's PDF viewer (pinch zoom, find, as on the
 * PDF tab), an image as a picture; any other file offers its download.
 */
import { TooltipHint } from "@/components/ui/tooltip";
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";
import { Download, FileQuestion, Search } from "@lucide/vue";
import Findable from "@/components/common/find/Findable.vue";
import { fetchProjectText } from "@/components/editor/pdf/useManuscriptPdf";
import { useSession } from "@/components/editor/shell/inject";
import { useProjectShell } from "@/components/layout/projectShell";
import PdfViewer from "@/components/pdf/PdfViewer.vue";
import { Button } from "@/components/ui/button";
import { errorText } from "@/lib/api";
import { downloadFile } from "@/lib/download";
import { baseName, dirName, findByPath, previewKind } from "@/lib/writing/tree";
import { colorizedLines } from "@/components/editor/monaco/colorize";
import MobileTopBar from "../MobileTopBar.vue";
import { useOpenFolders } from "@/components/editor/tree/openFolders";
import MobileFileTree from "./MobileFileTree.vue";

const { t } = useI18n();
const route = useRoute();
const session = useSession();
const shell = useProjectShell();
const path = computed(() => (typeof route.query.path === "string" ? route.query.path : null));
const folders = useOpenFolders(session.ctx.projectId);

const file = computed(() => (path.value ? findByPath(session.files.value, path.value) : null));
/** How the open file shows: its text, a viewer, or only its download. */
const shows = computed(() => {
    const f = file.value;
    if (!f) return null;
    return f.kind === "text" ? "text" : previewKind(f) === "none" ? "download" : previewKind(f);
});
const rawUrl = computed(() => (file.value ? session.api.rawUrl(file.value.id, file.value.updated_at ?? undefined) : ""));
const lines = ref<string[] | null>(null);
/** The same lines coloured like the editor, once Monaco has tokenized them (plain until then). */
const coloured = ref<string[] | null>(null);
const error = ref<string | null>(null);
watch(() => [file.value?.id, file.value?.updated_at] as const, async () => {
    const f = file.value;
    lines.value = null;
    coloured.value = null;
    error.value = null;
    if (!f || f.kind !== "text") return;
    let text: string;
    try {
        text = await fetchProjectText(session, f.id, f.updated_at ?? null);
        lines.value = text.split("\n");
    } catch (err) {
        error.value = errorText(err);
        return;
    }
    const html = await colorizedLines(text, f.path).catch(() => null);
    if (file.value?.id === f.id && html?.length === lines.value.length) coloured.value = html;
}, { immediate: true });
const findable = ref<InstanceType<typeof Findable> | null>(null);
const back = computed(() => (path.value && shell ? shell.to("files") : shell?.guest ? null : { name: "projects" }));
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col" data-mobile-screen="files">
        <MobileTopBar
            :title="path ? baseName(path) : t('mobile.more.files')"
            :subtitle="path ? dirName(path) : (shell?.project.value?.title ?? '')"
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
                <div v-else-if="shows === 'pdf'" class="flex min-h-0 flex-1 flex-col" data-mobile-file-pdf>
                    <PdfViewer :kind="`project-file:${file.id}`" :label="file.path" :url="rawUrl" :active="true" :filename="baseName(file.path)" touch keep-view />
                </div>
                <div v-else-if="shows === 'image'" class="flex min-h-0 flex-1 items-center justify-center overflow-auto bg-muted/40 p-3" data-mobile-file-image>
                    <img :src="rawUrl" :alt="file.path" class="max-h-full max-w-full object-contain" />
                </div>
                <div v-else-if="shows === 'download'" class="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center text-sm text-muted-foreground" data-mobile-file-other>
                    <FileQuestion class="size-6 text-muted-foreground/60" aria-hidden="true" />
                    <p>{{ t("mobile.files.binary") }}</p>
                    <Button variant="outline" class="h-11" @click="downloadFile(rawUrl, baseName(file.path))"><Download />{{ t("editor.download.file") }}</Button>
                </div>
                <p v-else-if="error" class="p-6 text-sm text-destructive">{{ error }}</p>
                <p v-else-if="!lines" class="p-6 text-sm text-muted-foreground">{{ t("shell.common.loading") }}</p>
                <Findable v-else ref="findable" class="min-h-0 flex-1">
                    <div class="min-h-0 flex-1 overflow-auto py-2 font-mono text-[13px] leading-5" data-file-text>
                        <div v-for="(l, i) in lines" :key="i" class="flex">
                            <span class="w-10 shrink-0 pr-2 text-right text-muted-foreground select-none">{{ i + 1 }}</span>
                            <!-- eslint-disable-next-line vue/no-v-html -- escaped by Monaco's colorizer (colorize.ts) -->
                            <span v-if="coloured" class="min-w-0 pr-3 whitespace-pre-wrap break-words" v-html="coloured[i] || ' '" />
                            <span v-else class="min-w-0 pr-3 whitespace-pre-wrap break-words">{{ l || " " }}</span>
                        </div>
                    </div>
                </Findable>
            </template>
            <template v-else>
                <p class="shrink-0 bg-panel-header px-4 py-2 text-xs text-muted-foreground">{{ t("mobile.files.readOnly") }}</p>
                <MobileFileTree :files="session.files.value" :open="folders.open.value" @toggle="(p) => folders.set([p], !folders.open.value.has(p))" />
            </template>
        </div>
    </div>
</template>
