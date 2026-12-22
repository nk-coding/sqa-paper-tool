<script setup lang="ts">
/**
 * The head of Verify's middle column: where the queue stands with its two arrows, the sentence as
 * source or PDF, open in the editor, check again now, and "…" (delete the claim). A fitting bar
 * (`components/layout/bar`): in a narrow column the buttons go into "…", the switch shows icons and
 * then goes there too, "1 of 294" becomes "1/294"; it never wraps.
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Bot, ChevronLeft, ChevronRight, Code, FilePen, FileText, LoaderCircle, Trash2 } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu";
import { BarItem, BarMore, useFittingBar } from "@/components/layout/bar";
import Segmented from "@/components/editor/shell/Segmented.vue";

defineProps<{ position: number; total: number; canCheck: boolean; checking: boolean; canRemove: boolean; busy: boolean }>();
const emit = defineEmits<{ go: [step: 1 | -1]; editor: []; check: []; remove: [] }>();
const view = defineModel<"source" | "pdf">("view", { required: true });
const { t } = useI18n();
const bar = ref<HTMLElement | null>(null);
useFittingBar(bar);

const views = computed(() => [
    { value: "source" as const, label: t("annotations.verify.view.source"), icon: Code },
    { value: "pdf" as const, label: t("annotations.verify.view.pdf"), icon: FileText },
]);
/** With their words the segments need no icons. */
const segments = (icons: boolean) => views.value.map((v) => ({ ...v, icon: icons ? v.icon : undefined }));
</script>

<template>
    <div ref="bar" class="flex h-9 shrink-0 items-center gap-1 bg-panel-header px-2 whitespace-nowrap" data-verify-bar data-fitting-bar>
        <BarItem :priority="100"><TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.verify.prev') + ' (←)'" @click="emit('go', -1)"><ChevronLeft /></TooltipButton></BarItem>
        <BarItem v-slot="{ compact }" :priority="90" compact>
            <span class="text-xs tabular-nums" data-verify-position>{{ compact ? `${position}/${total}` : t("annotations.verify.position", { n: position, total }) }}</span>
        </BarItem>
        <BarItem :priority="100"><TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.verify.next') + ' (→)'" @click="emit('go', 1)"><ChevronRight /></TooltipButton></BarItem>
        <div class="ml-auto flex shrink-0 items-center gap-0.5" data-bar-group>
            <BarItem :priority="60" compact class="mr-1">
                <template #default="{ compact }">
                    <Segmented v-model="view" size="row" :options="segments(compact)" :icon-only="compact" :label="t('annotations.verify.view.label')" data-verify-view-switch />
                </template>
                <template #menu>
                    <DropdownMenuItem v-for="v in views" :key="v.value" :class="view === v.value && 'font-medium'" :aria-current="view === v.value || undefined" @select="view = v.value"><component :is="v.icon" />{{ v.label }}</DropdownMenuItem>
                </template>
            </BarItem>
            <BarItem :priority="50">
                <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.verify.openEditor') + ' (E)'" @click="emit('editor')"><FilePen /></TooltipButton>
                <template #menu><DropdownMenuItem @select="emit('editor')"><FilePen />{{ t("annotations.verify.openEditor") }}</DropdownMenuItem></template>
            </BarItem>
            <BarItem v-if="canCheck" :priority="40">
                <TooltipButton variant="ghost" size="icon-xs" :disabled="checking" :tooltip="t('annotations.claims.checkNow')" data-verify-check @click="emit('check')">
                    <LoaderCircle v-if="checking" class="animate-spin" /><Bot v-else />
                </TooltipButton>
                <template #menu><DropdownMenuItem :disabled="checking" @select="emit('check')"><Bot />{{ t("annotations.verification.checkNow") }}</DropdownMenuItem></template>
            </BarItem>
            <BarMore small :data-verify-more="canRemove || undefined">
                <template v-if="canRemove" #default>
                    <DropdownMenuItem variant="destructive" :disabled="busy" data-verify-action="delete" @select="emit('remove')"><Trash2 />{{ t("annotations.claims.remove") }}</DropdownMenuItem>
                </template>
            </BarMore>
        </div>
    </div>
</template>
