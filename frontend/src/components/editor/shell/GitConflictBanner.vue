<script setup lang="ts">
/**
 * A git push collided with live edits (project event `git`, `warning: "conflicts"`): the pushed
 * version won in the named files. Shown until dismissed; a file name opens the file.
 */
import { useI18n } from "vue-i18n";
import { GitMerge, X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { useSession } from "./inject";

const { t } = useI18n();
const session = useSession();
</script>

<template>
    <Transition name="motion-hint">
        <div
            v-if="session.gitConflict.value"
            role="status"
            class="mx-2 mb-1.5 flex items-center gap-2 rounded-md bg-accent-amber/15 px-3 py-1.5 text-xs"
        >
            <GitMerge class="size-3.5 shrink-0 text-accent-amber" />
            <span class="min-w-0 flex-1">
                {{ t("editor.git.conflicts", session.gitConflict.value.paths.length) }}
                <template v-for="(path, i) in session.gitConflict.value.paths" :key="path">
                    <button type="button" class="font-mono underline-offset-2 hover:underline" @click="session.ctx.openPath(path)">{{ path }}</button><span v-if="i < session.gitConflict.value.paths.length - 1">, </span>
                </template>
            </span>
            <TooltipButton variant="ghost" size="icon-sm" align="end" :tooltip="t('shell.common.close')" @click="session.gitConflict.value = null">
                <X class="size-3.5" />
            </TooltipButton>
        </div>
    </Transition>
</template>
