<script setup lang="ts">
/** Downloads: the PDF of the latest build that has one, and the sources as ZIP. */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Download, FileArchive, FileText } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { errorText } from "@/lib/api";
import { downloadFile } from "@/lib/download";
import { useSession } from "./inject";

const { t } = useI18n();
const session = useSession();
const failed = ref<string | null>(null);

const build = computed(() => session.builds.pdfBuild.value);
const base = computed(() => (session.project.value?.slug || session.ctx.title.value || "project").replace(/[^\w.-]+/g, "-"));

async function get(url: string, name: string) {
    failed.value = null;
    try {
        await downloadFile(url, name);
    } catch (err) {
        failed.value = errorText(err);
    }
}
</script>

<template>
    <DropdownMenu>
        <DropdownMenuTrigger as-child>
            <TooltipButton variant="ghost" size="icon-sm" class="size-7" side="bottom" :tooltip="failed ?? t('editor.download.title')">
                <Download class="size-4" :class="failed ? 'text-destructive' : ''" />
            </TooltipButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
            <DropdownMenuItem :disabled="!build?.pdf_url" @select="build && get(session.api.pdfUrl(build.number), `${base}.pdf`)">
                <FileText />{{ t("editor.download.pdf") }}
            </DropdownMenuItem>
            <DropdownMenuItem @select="get(session.api.zipUrl(), `${base}.zip`)">
                <FileArchive />{{ t("editor.download.zip") }}
            </DropdownMenuItem>
        </DropdownMenuContent>
    </DropdownMenu>
</template>
