<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { Download } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { REPORT_FORMATS, type ReportFormat } from "@/lib/annotations/types";

/** Export the validation report (of one group, or all): pick a format. */
defineProps<{ tooltip: string; busy?: boolean }>();
const emit = defineEmits<{ export: [format: ReportFormat] }>();
const { t } = useI18n();
</script>

<template>
    <DropdownMenu>
        <DropdownMenuTrigger as-child>
            <TooltipButton variant="ghost" size="icon-xs" :tooltip="tooltip" :disabled="busy" data-group-export><Download /></TooltipButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" class="min-w-44">
            <DropdownMenuLabel class="text-xs">{{ tooltip }}</DropdownMenuLabel>
            <DropdownMenuItem v-for="f in REPORT_FORMATS" :key="f" class="text-xs" :data-report-format="f" @select="emit('export', f)">
                {{ t(`annotations.groups.format.${f}`) }}
            </DropdownMenuItem>
        </DropdownMenuContent>
    </DropdownMenu>
</template>
