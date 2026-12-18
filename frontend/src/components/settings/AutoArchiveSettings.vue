<script setup lang="ts">
/**
 * Project settings → Archive and delete: archive automatically after a number of days without
 * activity (docs/develop/data-model.md, "Automatic archiving"). Off by default; only the owner
 * switches it (180 days to start, 14–3650), everyone else in the section reads it. Shows when the
 * project will be archived unless there is activity, or that the worker archived it.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { NumberInput } from "@/components/ui/number-input";
import { Switch } from "@/components/ui/switch";
import { useProjectShell } from "@/components/layout/projectShell";
import { AUTO_ARCHIVE_DEFAULT_DAYS, AUTO_ARCHIVE_MAX_DAYS, AUTO_ARCHIVE_MIN_DAYS } from "@/lib/autoArchive";
import { formatDateTime, formatShortDate } from "@/lib/format";

const { t, locale } = useI18n();
const shell = useProjectShell()!;
const project = computed(() => shell.project.value);
const isOwner = computed(() => shell.role.value === "owner" && !shell.guest);
const on = computed(() => project.value?.auto_archive_days != null);
const days = ref<number | undefined>(AUTO_ARCHIVE_DEFAULT_DAYS);
watch(() => project.value?.auto_archive_days, (v) => (days.value = v ?? AUTO_ARCHIVE_DEFAULT_DAYS), { immediate: true });
const changed = computed(() => on.value && days.value !== undefined && days.value !== project.value?.auto_archive_days);

async function save(next: number | null) {
    await shell.session.value?.updateProject({ auto_archive_days: next });
}
const toggle = (value: boolean) => void save(value ? (days.value ?? AUTO_ARCHIVE_DEFAULT_DAYS) : null);

/** The line under the switch: what happens next, or what happened. */
const status = computed(() => {
    const p = project.value;
    if (!p) return "";
    if (p.archived && p.auto_archived_at)
        return t("editor.settings.autoArchive.archivedOn", { date: formatShortDate(p.auto_archived_at, locale.value), days: p.auto_archive_days ?? "" });
    if (p.auto_archive_at) return t("editor.settings.autoArchive.due", { date: formatDateTime(p.auto_archive_at, locale.value) });
    if (!isOwner.value) return t("editor.settings.autoArchive.ownerOnly");
    return "";
});
</script>

<template>
    <li v-if="project" class="space-y-2 px-3 py-2" data-testid="auto-archive">
        <div class="flex items-center gap-3">
            <label for="auto-archive" class="min-w-0 flex-1 text-xs">
                <span class="block font-medium">{{ t("editor.settings.autoArchive.label") }}</span>
                <span class="block text-muted-foreground">{{ t("editor.settings.autoArchive.hint") }}</span>
            </label>
            <Switch id="auto-archive" :model-value="on" :disabled="!isOwner" @update:model-value="toggle" />
        </div>
        <form v-if="on && isOwner" class="flex items-center gap-2" data-testid="auto-archive-days" @submit.prevent="save(days ?? AUTO_ARCHIVE_DEFAULT_DAYS)">
            <NumberInput v-model="days" :min="AUTO_ARCHIVE_MIN_DAYS" :max="AUTO_ARCHIVE_MAX_DAYS" size="sm" class="w-28" :aria-label="t('editor.settings.autoArchive.days')" />
            <span class="text-xs text-muted-foreground">{{ t("editor.settings.autoArchive.daysUnit") }}</span>
            <Button v-if="changed" type="submit" size="sm" variant="outline">{{ t("editor.settings.autoArchive.apply") }}</Button>
        </form>
        <p v-else-if="on" class="text-xs text-muted-foreground">{{ t("editor.settings.autoArchive.after", { days: project.auto_archive_days }) }}</p>
        <p v-if="status" class="text-xs text-muted-foreground" data-testid="auto-archive-status">{{ status }}</p>
    </li>
</template>
