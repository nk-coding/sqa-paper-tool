<script setup lang="ts">
/**
 * Row actions of a project in the list: "Tags…" (the user's own tags, a popover at the menu button),
 * copy (owner, ADR 3 §7), archive / restore (editors), delete with confirm (owner). `open()` opens the
 * menu from elsewhere (a long press on the row, ADR 7 §2). The root is a fragment (menu + delete
 * dialog), so attributes such as the row's `class` go to the menu button.
 */
import { nextTick, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Archive, ArchiveRestore, CopyPlus, Ellipsis, Tags, Trash2 } from "@lucide/vue";
import {
    AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
    AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Popover, PopoverAnchor, PopoverContent } from "@/components/ui/popover";
import ProjectTagsPicker from "@/components/projects/ProjectTagsPicker.vue";
import type { ProjectTag } from "@/lib/projectTags";
import type { ProjectSummary } from "@/lib/writing/types";

defineOptions({ inheritAttrs: false });
const props = defineProps<{ project: ProjectSummary; tags: ProjectTag[] }>();
const emit = defineEmits<{
    act: [action: "archive" | "restore" | "delete" | "copy"];
    tagged: [tags: ProjectTag[]];
    tagCreated: [];
}>();
const { t } = useI18n();
const confirmDelete = ref(false);
const menuOpen = ref(false);
const tagsOpen = ref(false);
const trigger = ref<{ $el: HTMLElement } | null>(null);
const canArchive = () => props.project.role === "owner" || props.project.role === "editor";

/** The menu closes first and must not take the focus back to its button: the popover takes it. */
async function openTags() {
    await nextTick();
    tagsOpen.value = true;
}
function menuClosed(event: Event) {
    if (tagsOpen.value) event.preventDefault();
}
defineExpose({ open: () => (menuOpen.value = true) });
function tagsClosed(event: Event) {
    event.preventDefault();
    trigger.value?.$el?.focus?.();
}
</script>

<template>
    <Popover v-model:open="tagsOpen">
        <DropdownMenu v-model:open="menuOpen">
            <PopoverAnchor as-child>
                <DropdownMenuTrigger as-child>
                    <TooltipButton ref="trigger" v-bind="$attrs" variant="ghost" size="icon-sm" align="end" :tooltip="t('editor.projects.actions')" data-testid="project-row-menu">
                        <Ellipsis class="size-4" />
                    </TooltipButton>
                </DropdownMenuTrigger>
            </PopoverAnchor>
            <DropdownMenuContent align="end" @close-auto-focus="menuClosed">
                <DropdownMenuItem data-testid="project-tags-item" @select="openTags"><Tags />{{ t("editor.projects.tags.menu") }}</DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem v-if="project.role === 'owner'" @select="emit('act', 'copy')"><CopyPlus />{{ t("editor.copy.title") }}</DropdownMenuItem>
                <template v-if="canArchive()">
                    <DropdownMenuItem v-if="project.archived" @select="emit('act', 'restore')"><ArchiveRestore />{{ t("editor.projects.restore") }}</DropdownMenuItem>
                    <DropdownMenuItem v-else @select="emit('act', 'archive')"><Archive />{{ t("editor.projects.archive") }}</DropdownMenuItem>
                </template>
                <DropdownMenuItem v-if="project.role === 'owner'" variant="destructive" @select="confirmDelete = true">
                    <Trash2 />{{ t("shell.common.delete") }}
                </DropdownMenuItem>
            </DropdownMenuContent>
        </DropdownMenu>
        <PopoverContent align="end" class="w-64 p-2" @close-auto-focus="tagsClosed">
            <ProjectTagsPicker :project-id="project.id" :on="project.tags ?? []" :tags="tags" @changed="emit('tagged', $event)" @created="emit('tagCreated')" />
        </PopoverContent>
    </Popover>
    <AlertDialog v-model:open="confirmDelete">
        <AlertDialogContent>
            <AlertDialogHeader>
                <AlertDialogTitle>{{ t("editor.projects.deleteTitle") }}</AlertDialogTitle>
                <AlertDialogDescription>{{ t("editor.projects.deleteText", { title: project.title }) }}</AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
                <AlertDialogCancel>{{ t("shell.common.cancel") }}</AlertDialogCancel>
                <AlertDialogAction class="bg-destructive text-white hover:bg-destructive/90" @click="emit('act', 'delete')">{{ t("shell.common.delete") }}</AlertDialogAction>
            </AlertDialogFooter>
        </AlertDialogContent>
    </AlertDialog>
</template>
