<script setup lang="ts">
/**
 * Global settings, Agent tokens: the user's tokens across all projects, read-only. Tokens are
 * created and revoked in a project's settings (each row opens the project with its settings dialog
 * at the tokens); legacy user-wide tokens show as revoked.
 */
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import { errorText } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { projectsApi } from "@/lib/writing/api";
import type { ProjectToken } from "@/lib/writing/types";
import { projectSettingsLink } from "./dialogQuery";

const { t, locale } = useI18n();
const tokens = ref<ProjectToken[]>([]);
const error = ref<string | null>(null);
const loaded = ref(false);

onMounted(async () => {
    try {
        tokens.value = await projectsApi.allTokens();
    } catch (err) {
        error.value = errorText(err);
    } finally {
        loaded.value = true;
    }
});
</script>

<template>
    <section class="space-y-3" data-testid="tokens-overview">
        <div>
            <h2 class="text-sm font-semibold">{{ t("settings.tokens.title") }}</h2>
            <p class="text-xs text-muted-foreground">{{ t("settings.tokens.overviewHint") }}</p>
        </div>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
        <p v-else-if="loaded && !tokens.length" class="text-xs text-muted-foreground">{{ t("settings.tokens.none") }}</p>
        <ul v-if="tokens.length" class="divide-y rounded-lg border">
            <li v-for="tok in tokens" :key="tok.id" class="flex items-center gap-3 px-3 py-2">
                <div class="min-w-0 flex-1">
                    <p class="truncate text-sm font-medium" :class="tok.revoked_at && 'text-muted-foreground line-through'">{{ tok.name }}</p>
                    <p class="truncate text-xs text-muted-foreground">
                        <span class="font-mono">sqa_pat_{{ tok.prefix }}_…</span> ·
                        {{ tok.last_used_at ? t("settings.tokens.lastUsed", { when: formatDateTime(tok.last_used_at, locale) }) : t("settings.tokens.never") }}
                    </p>
                </div>
                <span v-if="tok.revoked_at" class="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{{ t("settings.tokens.revoked") }}</span>
                <RouterLink
                    v-if="tok.project_id"
                    :to="projectSettingsLink(tok.project_id, 'tokens')"
                    class="max-w-56 truncate rounded-md text-xs text-accent-blue-ink hover:underline"
                >{{ tok.project_title || t("settings.tokens.project") }}</RouterLink>
                <span v-else class="text-xs text-muted-foreground">{{ t("settings.tokens.legacy") }}</span>
            </li>
        </ul>
    </section>
</template>
