<script setup lang="ts">
/** Downloads: the PDF of the latest build that has one, and the sources as ZIP. */
import { useI18n } from "vue-i18n";
import { Download } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import DownloadMenuItems from "./DownloadMenuItems.vue";
import type { Downloads } from "./useDownloads";

defineProps<{ downloads: Downloads }>();
const { t } = useI18n();
</script>

<template>
    <DropdownMenu>
        <DropdownMenuTrigger as-child>
            <TooltipButton variant="ghost" size="icon-sm" class="size-7" side="bottom" :tooltip="downloads.failed.value ?? t('editor.download.title')">
                <Download class="size-4" :class="downloads.failed.value ? 'text-destructive' : ''" />
            </TooltipButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
            <DownloadMenuItems :downloads="downloads" />
        </DropdownMenuContent>
    </DropdownMenu>
</template>
