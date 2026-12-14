<script setup lang="ts">
/**
 * The Sources panel's add menu (editors): Upload file, From project file (projects with files), New
 * note, Add link. Add link is offered once the server resolves web sources (`GET /api/source-kinds`);
 * until then it stays in the menu, disabled, with a tooltip saying why.
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { FileUp, FolderInput, Globe, NotebookPen, Plus } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { TooltipHint } from "@/components/ui/tooltip";

const props = defineProps<{ kinds: string[] | null; files: boolean; busy?: boolean }>();
const emit = defineEmits<{ files: [files: File[]]; projectFile: []; note: []; link: [] }>();
const { t } = useI18n();
const picker = ref<HTMLInputElement | null>(null);
const canLink = computed(() => !!props.kinds?.includes("web"));

function picked(e: Event) {
    const el = e.target as HTMLInputElement;
    const files = [...(el.files ?? [])];
    el.value = "";
    if (files.length) emit("files", files);
}
</script>

<template>
    <DropdownMenu>
        <DropdownMenuTrigger as-child>
            <TooltipButton variant="ghost" size="icon-sm" class="size-7" side="bottom" :tooltip="t('sources.add.title')" :disabled="busy" data-add-source>
                <Plus class="size-4" />
            </TooltipButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" class="w-52">
            <DropdownMenuItem data-add-source-upload @select="picker?.click()"><FileUp />{{ t("sources.add.upload") }}</DropdownMenuItem>
            <DropdownMenuItem v-if="files" data-add-source-file @select="emit('projectFile')"><FolderInput />{{ t("sources.add.projectFile") }}</DropdownMenuItem>
            <DropdownMenuItem data-add-source-note @select="emit('note')"><NotebookPen />{{ t("sources.add.note") }}</DropdownMenuItem>
            <DropdownMenuItem v-if="canLink" data-add-source-link @select="emit('link')"><Globe />{{ t("sources.add.link") }}</DropdownMenuItem>
            <TooltipHint v-else :text="t('sources.add.linkLater')" side="left">
                <div tabindex="-1" data-add-source-link-off>
                    <DropdownMenuItem disabled><Globe />{{ t("sources.add.link") }}</DropdownMenuItem>
                </div>
            </TooltipHint>
        </DropdownMenuContent>
    </DropdownMenu>
    <input ref="picker" type="file" multiple class="hidden" @change="picked" />
</template>
