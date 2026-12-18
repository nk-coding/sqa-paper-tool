<script setup lang="ts">
/**
 * The project list's head on a phone (ADR 7 §3, "Projects"): the top bar (the mark, "Projects", new
 * project, the bell, the account), a search field, and a row of chips — the user's tags (TagFilterBar,
 * the desktop's) and "Archived".
 */
import { TooltipHint } from "@/components/ui/tooltip";
import { useI18n } from "vue-i18n";
import { Plus, Search } from "@lucide/vue";
import { Input } from "@/components/ui/input";
import AppLogo from "@/components/layout/AppLogo.vue";
import TagFilterBar from "@/components/projects/TagFilterBar.vue";
import type { ProjectTag } from "@/lib/projectTags";
import MobileAccount from "../MobileAccount.vue";
import MobileTopBar from "../MobileTopBar.vue";

defineProps<{ tags: ProjectTag[] }>();
const selected = defineModel<string[]>("selected", { required: true });
const grouped = defineModel<boolean>("grouped", { required: true });
const search = defineModel<string>("search", { required: true });
const archived = defineModel<boolean>("archived", { required: true });
const emit = defineEmits<{ create: []; manage: [] }>();
const { t } = useI18n();
</script>

<template>
    <div class="shrink-0" data-mobile-projects-header>
        <MobileTopBar :title="t('shell.nav.projects')">
            <template #lead>
                <span class="flex size-11 shrink-0 items-center justify-center"><AppLogo :size="26" /></span>
            </template>
            <template #action>
                <TooltipHint :text="t('editor.projects.create')" side="bottom">
                    <button type="button" class="flex size-11 shrink-0 items-center justify-center rounded-md" :aria-label="t('editor.projects.create')" data-mobile-create @click="emit('create')">
                        <Plus class="size-5" />
                    </button>
                </TooltipHint>
            </template>
            <template #trail><MobileAccount /></template>
        </MobileTopBar>
        <div class="space-y-1.5">
            <label class="relative block">
                <Search class="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input v-model="search" type="search" :placeholder="t('mobile.projects.search')" :aria-label="t('mobile.projects.search')" class="h-11 pl-9" data-mobile-project-search />
            </label>
            <div class="flex h-11 min-w-0 items-center gap-1">
                <TagFilterBar v-model:selected="selected" v-model:grouped="grouped" :tags="tags" @manage="emit('manage')" />
                <button
                    type="button"
                    class="h-7 shrink-0 rounded-full px-3 text-sm"
                    :class="archived ? 'bg-foreground text-background' : 'bg-muted text-muted-foreground'"
                    :aria-pressed="archived"
                    data-mobile-archived
                    @click="archived = !archived"
                >{{ t("editor.projects.showArchived") }}</button>
            </div>
        </div>
    </div>
</template>
