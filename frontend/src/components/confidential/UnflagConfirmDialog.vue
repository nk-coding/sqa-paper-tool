<script setup lang="ts">
/** Asks before a confidential paper or source becomes open and names who then reads it whole (ADR 3 §3, ADR 10). */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import {
    AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
    AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { EXPOSED, answerUnflag, unflagRequest } from "@/lib/confidentialConfirm";

const { t } = useI18n();
/** Closing (Escape, Cancel, outside) answers "no" — after the click of the action, which answers first. */
const open = computed({
    get: () => unflagRequest.value !== null,
    set: (v) => {
        if (!v) setTimeout(() => answerUnflag(false));
    },
});
</script>

<template>
    <AlertDialog v-model:open="open">
        <AlertDialogContent data-testid="unflag-confirm">
            <AlertDialogHeader>
                <AlertDialogTitle>{{ t("library.unflag.title", { name: unflagRequest?.name ?? "" }) }}</AlertDialogTitle>
                <AlertDialogDescription>{{ t(unflagRequest?.kind === "source" ? "library.unflag.source" : "library.unflag.paper") }}</AlertDialogDescription>
            </AlertDialogHeader>
            <ul class="list-disc space-y-0.5 pl-5 text-sm">
                <li v-for="key in EXPOSED[unflagRequest?.kind ?? 'paper']" :key="key">{{ t(`library.unflag.exposed.${key}`) }}</li>
            </ul>
            <p class="text-xs text-muted-foreground">{{ t("library.unflag.recorded") }}</p>
            <AlertDialogFooter>
                <AlertDialogCancel>{{ t("shell.common.cancel") }}</AlertDialogCancel>
                <AlertDialogAction data-testid="unflag-confirm-action" @click="answerUnflag(true)">{{ t("library.unflag.confirm") }}</AlertDialogAction>
            </AlertDialogFooter>
        </AlertDialogContent>
    </AlertDialog>
</template>
