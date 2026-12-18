<script setup lang="ts">
/**
 * The user's personal project tags (reached from the project list header): a new tag, and per tag
 * its colour, its name (saved on Enter or when the field is left) and delete (asks first when
 * projects carry it). Nobody else sees these tags. `changed` asks the list to reload.
 */
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Trash2 } from "@lucide/vue";
import {
    AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
    AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { TooltipButton } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { errorText } from "@/lib/api";
import type { ProjectTagUse, TagColour } from "@/lib/projectTags";
import { tagsApi } from "@/lib/writing/api";
import NewTagForm from "./NewTagForm.vue";
import TagColourPicker from "./TagColourPicker.vue";

const props = defineProps<{ tags: ProjectTagUse[] }>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const names = ref<Record<string, string>>({});
const deleting = ref<ProjectTagUse | null>(null);
const error = ref<string | null>(null);
watch(() => props.tags, (tags) => (names.value = Object.fromEntries(tags.map((tag) => [tag.id, tag.name]))), { immediate: true });

async function run(action: () => Promise<unknown>) {
    error.value = null;
    try {
        await action();
    } catch (err) {
        error.value = errorText(err);
    } finally {
        emit("changed");
    }
}

function rename(tag: ProjectTagUse) {
    const name = (names.value[tag.id] ?? "").trim();
    if (!name || name === tag.name) {
        names.value[tag.id] = tag.name;
        return;
    }
    void run(() => tagsApi.update(tag.id, { name }));
}

const recolour = (tag: ProjectTagUse, colour: TagColour) => colour !== tag.colour && run(() => tagsApi.update(tag.id, { colour }));

function askDelete(tag: ProjectTagUse) {
    if (tag.projects) deleting.value = tag;
    else void run(() => tagsApi.remove(tag.id));
}

function confirmDelete() {
    const tag = deleting.value;
    deleting.value = null;
    if (tag) void run(() => tagsApi.remove(tag.id));
}
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-h-[90vh] max-w-md overflow-auto" data-testid="manage-tags-dialog">
            <DialogHeader>
                <DialogTitle>{{ t("editor.projects.tags.manage") }}</DialogTitle>
                <DialogDescription class="text-xs">{{ t("editor.projects.tags.manageIntro") }}</DialogDescription>
            </DialogHeader>
            <NewTagForm :tags="tags" @created="emit('changed')" />
            <ul v-if="tags.length" class="divide-y rounded-md border">
                <li v-for="tag in tags" :key="tag.id" class="flex items-center gap-2 px-2 py-1.5" :data-tag="tag.name">
                    <TagColourPicker :model-value="tag.colour" @update:model-value="recolour(tag, $event)" />
                    <Input
                        v-model="names[tag.id]"
                        class="h-7 min-w-0 flex-1 text-xs md:text-xs"
                        maxlength="40"
                        :aria-label="t('editor.projects.tags.name')"
                        @keydown.enter.prevent="rename(tag)"
                        @blur="rename(tag)"
                    />
                    <span class="w-20 shrink-0 text-right text-[11px] text-muted-foreground tabular-nums">{{ t("editor.projects.tags.uses", tag.projects) }}</span>
                    <TooltipButton variant="ghost" size="icon-sm" class="size-7" :tooltip="t('shell.common.delete')" @click="askDelete(tag)">
                        <Trash2 class="size-3.5" />
                    </TooltipButton>
                </li>
            </ul>
            <p v-else class="text-xs text-muted-foreground">{{ t("editor.projects.tags.none") }}</p>
            <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
        </DialogContent>
    </Dialog>
    <AlertDialog :open="deleting !== null" @update:open="(v) => !v && (deleting = null)">
        <AlertDialogContent>
            <AlertDialogHeader>
                <AlertDialogTitle>{{ t("editor.projects.tags.deleteTitle") }}</AlertDialogTitle>
                <AlertDialogDescription>{{ t("editor.projects.tags.deleteText", { name: deleting?.name ?? "", n: deleting?.projects ?? 0 }, deleting?.projects ?? 0) }}</AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
                <AlertDialogCancel>{{ t("shell.common.cancel") }}</AlertDialogCancel>
                <AlertDialogAction class="bg-destructive text-white hover:bg-destructive/90" @click="confirmDelete">{{ t("shell.common.delete") }}</AlertDialogAction>
            </AlertDialogFooter>
        </AlertDialogContent>
    </AlertDialog>
</template>
