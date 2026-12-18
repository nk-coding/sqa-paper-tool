<script setup lang="ts">
/** The download entries (PDF, ZIP), in the download menu or in the top bar's "…" menu. */
import { useI18n } from "vue-i18n";
import { FileArchive, FileText } from "@lucide/vue";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu";
import type { Downloads } from "./useDownloads";

defineProps<{ downloads: Downloads }>();
const { t } = useI18n();
</script>

<template>
    <DropdownMenuItem :disabled="!downloads.hasPdf.value" @select="downloads.pdf()"><FileText />{{ t("editor.download.pdf") }}</DropdownMenuItem>
    <DropdownMenuItem @select="downloads.zip()"><FileArchive />{{ t("editor.download.zip") }}</DropdownMenuItem>
</template>
