<script setup lang="ts">
/** The one-time commands that let git sign in through the browser on this computer (lib/gitLogin.ts). */
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import CopyBlock from "@/components/common/CopyBlock.vue";
import { errorText } from "@/lib/api";
import { gitLoginApi, gitSetupCommands, type GitSetup } from "@/lib/gitLogin";

const { t } = useI18n();
const setup = ref<GitSetup | null>(null);
const error = ref<string | null>(null);
const commands = computed(() => (setup.value ? gitSetupCommands(setup.value) : ""));

onMounted(async () => {
    try {
        setup.value = await gitLoginApi.setup();
    } catch (err) {
        error.value = errorText(err);
    }
});
</script>

<template>
    <div class="space-y-1.5" data-testid="git-setup-commands">
        <p class="text-xs text-muted-foreground">{{ t("settings.git.setupHint") }}</p>
        <CopyBlock v-if="commands" :value="commands" :label="t('settings.git.setupTitle')" />
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
        <p class="text-xs text-muted-foreground">{{ t("settings.git.setupHelpers") }}</p>
    </div>
</template>
