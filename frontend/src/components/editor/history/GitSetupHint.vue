<script setup lang="ts">
/**
 * "Set up this computer" above the clone command: the copyable git sign-in setup, until the person hides
 * it in this browser. Hidden, one link still leads to the same commands in the settings (Git access).
 */
import { useI18n } from "vue-i18n";
import { RouterLink, useRoute } from "vue-router";
import GitSetupCommands from "@/components/settings/GitSetupCommands.vue";
import { SETTINGS_QUERY, withDialog } from "@/components/settings/dialogQuery";
import { Button } from "@/components/ui/button";
import { useGitSetupHidden } from "@/lib/gitLogin";

const { t } = useI18n();
const route = useRoute();
const hidden = useGitSetupHidden();
</script>

<template>
    <div v-if="!hidden" class="space-y-1.5 rounded-md border border-border p-3" data-git-setup>
        <h3 class="text-xs font-semibold">{{ t("settings.git.setupTitle") }}</h3>
        <GitSetupCommands />
        <div class="flex flex-col items-start gap-1">
            <RouterLink
                :to="{ query: withDialog(route.query, SETTINGS_QUERY, 'git') }"
                class="rounded-md text-xs text-accent-blue-ink hover:underline"
            >{{ t("settings.git.noBrowser") }}</RouterLink>
            <Button variant="ghost" size="sm" class="-ml-2 h-7 px-2 text-xs text-muted-foreground" @click="hidden = true">
                {{ t("settings.git.dontShowAgain") }}
            </Button>
        </div>
    </div>
    <RouterLink
        v-else
        :to="{ query: withDialog(route.query, SETTINGS_QUERY, 'git') }"
        class="inline-block rounded-md text-[11px] text-accent-blue-ink hover:underline"
        data-git-setup-link
    >{{ t("settings.git.setupTitle") }}</RouterLink>
</template>
