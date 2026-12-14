<script setup lang="ts">
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ArrowDown, ArrowUp, Plus, Trash2 } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { errorText } from "@/lib/api";
import { stepPosition } from "@/lib/annotations/groups";
import type { ValidationGroup } from "@/lib/annotations/types";
import ProgressPill from "./ProgressPill.vue";
import SignoffPill from "./SignoffPill.vue";
import type { useValidationGroups } from "./useValidationGroups";

/**
 * "Groups…" (ADR 2 §11): the project's validation groups as rows in their order. Rename (the name
 * across the row) and describe (a two-line field below it) in place, saved on Enter (Ctrl/⌘+Enter in the
 * description) or when the field is left; move up/down, delete (a second click confirms; the claims
 * become ungrouped), and create a new one at the end. Editors only. Opening puts the cursor into
 * "New group name" (never selects an existing name).
 */
const props = defineProps<{ vg: ReturnType<typeof useValidationGroups> }>();
const open = defineModel<boolean>("open", { required: true });
const { t } = useI18n();
const names = ref<Record<string, string>>({});
const descriptions = ref<Record<string, string>>({});
const fresh = ref("");
const confirming = ref<string | null>(null);
const error = ref<string | null>(null);
const busy = ref(false);
const freshField = ref<InstanceType<typeof Input> | null>(null);

/** Instead of the dialog's first field (an existing name, all selected): the new group's name. */
function focusNew(e: Event) {
    e.preventDefault();
    freshField.value?.el?.focus();
}

function sync(list: readonly ValidationGroup[]) {
    names.value = Object.fromEntries(list.map((g) => [g.id, g.name]));
    descriptions.value = Object.fromEntries(list.map((g) => [g.id, g.description]));
}
watch(() => props.vg.store.groups, sync, { immediate: true });
watch(open, (o) => o && ((confirming.value = null), (error.value = null), (fresh.value = "")));

async function guarded(fn: () => Promise<unknown>) {
    busy.value = true;
    error.value = null;
    try {
        await props.vg.store.change(() => fn() as Promise<unknown>);
    } catch (err) {
        error.value = errorText(err);
        sync(props.vg.store.groups);
    } finally {
        busy.value = false;
    }
}

const api = () => props.vg.store.api();

function save(g: ValidationGroup) {
    const name = (names.value[g.id] ?? "").trim();
    const description = descriptions.value[g.id] ?? "";
    if (!name) return sync(props.vg.store.groups);
    if (name === g.name && description === g.description) return;
    void guarded(() => api().update(g.id, { name, description }));
}

function move(g: ValidationGroup, step: -1 | 1) {
    const position = stepPosition(props.vg.store.groups, g.id, step);
    if (position !== null) void guarded(() => api().update(g.id, { position }));
}

function remove(g: ValidationGroup) {
    if (confirming.value !== g.id) return void (confirming.value = g.id);
    confirming.value = null;
    void guarded(() => api().remove(g.id));
}

function create() {
    const name = fresh.value.trim();
    if (!name) return;
    fresh.value = "";
    void guarded(() => api().create(name));
}
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="sm:max-w-3xl" data-groups-dialog @open-auto-focus="focusNew">
            <DialogHeader>
                <DialogTitle>{{ t("annotations.groups.title") }}</DialogTitle>
                <DialogDescription>{{ t("annotations.groups.manageIntro") }}</DialogDescription>
            </DialogHeader>
            <p v-if="!vg.store.groups.length" class="text-xs text-muted-foreground">{{ t("annotations.groups.none") }}</p>
            <ul class="max-h-[55vh] divide-y divide-border overflow-auto rounded-md border border-border">
                <li v-for="(g, n) in vg.store.groups" :key="g.id" class="space-y-1.5 px-2 py-2" :data-group-row="g.id">
                    <div class="flex min-w-0 items-center gap-2">
                        <Input v-model="names[g.id]" class="h-8 min-w-0 flex-1 text-sm font-medium" maxlength="200" :aria-label="t('annotations.groups.rename')" :disabled="busy" data-group-name @keydown.enter.prevent="save(g)" @blur="save(g)" />
                        <ProgressPill :progress="g.progress" />
                        <SignoffPill :status="g.signoff.status" compact />
                        <span class="flex shrink-0">
                            <TooltipButton variant="ghost" size="icon-xs" :disabled="busy || n === 0" :tooltip="t('annotations.groups.moveUp')" @click="move(g, -1)"><ArrowUp /></TooltipButton>
                            <TooltipButton variant="ghost" size="icon-xs" :disabled="busy || n === vg.store.groups.length - 1" :tooltip="t('annotations.groups.moveDown')" @click="move(g, 1)"><ArrowDown /></TooltipButton>
                            <TooltipButton
                                :variant="confirming === g.id ? 'destructive' : 'ghost'"
                                size="icon-xs"
                                :disabled="busy"
                                :tooltip="confirming === g.id ? t('annotations.groups.removeConfirm', { name: g.name }) : t('annotations.groups.remove')"
                                data-group-delete
                                @click="remove(g)"
                            ><Trash2 /></TooltipButton>
                        </span>
                    </div>
                    <Textarea
                        v-model="descriptions[g.id]"
                        rows="2"
                        class="resize-none text-xs md:text-xs"
                        maxlength="5000"
                        :placeholder="t('annotations.groups.description')"
                        :aria-label="t('annotations.groups.description')"
                        :disabled="busy"
                        data-group-description
                        @keydown.enter.ctrl.prevent="save(g)"
                        @keydown.enter.meta.prevent="save(g)"
                        @blur="save(g)"
                    />
                </li>
            </ul>
            <form class="flex items-center gap-2" @submit.prevent="create">
                <Input ref="freshField" v-model="fresh" class="h-8 text-sm" maxlength="200" :placeholder="t('annotations.groups.newName')" :aria-label="t('annotations.groups.newName')" data-group-new />
                <Button type="submit" size="sm" :disabled="busy || !fresh.trim()"><Plus />{{ t("annotations.groups.create") }}</Button>
            </form>
            <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
        </DialogContent>
    </Dialog>
</template>
