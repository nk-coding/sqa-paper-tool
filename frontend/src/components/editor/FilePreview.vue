<script setup lang="ts">
/** A binary file in a tab: images and PDFs are shown, anything else offers a download. */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Download, FileQuestion } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import PdfViewer from "@/components/pdf/PdfViewer.vue";
import { downloadFile } from "@/lib/download";
import { formatBytes } from "@/lib/format";
import { baseName, previewKind } from "@/lib/writing/tree";
import type { EditorFile } from "@/lib/writing/types";
import { useSession } from "./shell/inject";

const props = defineProps<{ file: EditorFile; active: boolean }>();
const { t, locale } = useI18n();
const session = useSession();

const kind = computed(() => previewKind(props.file));
const url = computed(() => session.api.rawUrl(props.file.id, props.file.updated_at));
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div v-if="kind === 'image'" class="flex min-h-0 flex-1 items-center justify-center overflow-auto bg-muted/40 p-4">
            <img :src="url" :alt="file.path" class="max-h-full max-w-full object-contain shadow-sm" />
        </div>
        <PdfViewer
            v-else-if="kind === 'pdf'"
            :kind="`project-file:${file.id}`"
            :label="file.path"
            :url="url"
            :active="active"
            :filename="baseName(file.path)"
        />
        <div v-else class="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center text-sm text-muted-foreground">
            <FileQuestion class="size-6 text-muted-foreground/60" />
            <p>{{ t("editor.file.noPreview") }}</p>
            <p v-if="file.size !== null" class="text-xs tabular-nums">{{ formatBytes(file.size, locale) }}</p>
            <Button variant="outline" size="sm" @click="downloadFile(url, baseName(file.path))">
                <Download class="size-3.5" />{{ t("editor.download.file") }}
            </Button>
        </div>
    </div>
</template>
