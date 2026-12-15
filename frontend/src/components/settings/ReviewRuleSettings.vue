<script setup lang="ts">
/**
 * Project settings, Review: the four-eyes rule of verification and sign-off (ADR 3 §5,
 * docs/develop/claim-verification.md#four-eyes). Everyone sees it; only the owner changes it
 * (`PUT /projects/{id}/review-rule`, refused to tokens and share links).
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { useProjectShell } from "@/components/layout/projectShell";
import { errorText } from "@/lib/api";
import { projectsApi } from "@/lib/writing/api";
import { REVIEW_RULES, type ReviewRule } from "@/lib/writing/types";

const { t } = useI18n();
const shell = useProjectShell()!;
const project = computed(() => shell.project.value);
const isOwner = computed(() => shell.role.value === "owner" && !shell.guest);
const busy = ref(false);
const error = ref("");

async function choose(value: unknown) {
    const rule = value as ReviewRule;
    if (!project.value || !REVIEW_RULES.includes(rule) || rule === project.value.review_rule) return;
    busy.value = true;
    error.value = "";
    try {
        await projectsApi.setReviewRule(project.value.id, rule);
        await shell.reload();
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}
</script>

<template>
    <section v-if="project" class="space-y-3" data-testid="review-rule-settings">
        <div>
            <h2 class="text-sm font-semibold">{{ t("editor.settings.reviewRule.title") }}</h2>
            <p class="text-xs text-muted-foreground">{{ t("editor.settings.reviewRule.hint") }}</p>
        </div>
        <RadioGroup
            :model-value="project.review_rule ?? 'relaxed'"
            :disabled="!isOwner || busy"
            class="max-w-lg gap-0 divide-y divide-border rounded-md border"
            :aria-label="t('editor.settings.reviewRule.title')"
            @update:model-value="choose"
        >
            <label
                v-for="rule in REVIEW_RULES"
                :key="rule"
                class="flex items-start gap-2.5 px-3 py-2"
                :class="[isOwner ? 'cursor-pointer hover:bg-accent/60' : '', project.review_rule === rule ? 'bg-accent/60' : '']"
                :data-rule="rule"
            >
                <RadioGroupItem :value="rule" class="mt-0.5" />
                <span class="min-w-0 flex-1">
                    <span class="block text-sm font-medium">{{ t(`editor.settings.reviewRule.${rule}`) }}</span>
                    <span class="block text-xs text-muted-foreground">{{ t(`editor.settings.reviewRule.${rule}Hint`) }}</span>
                </span>
            </label>
        </RadioGroup>
        <p v-if="!isOwner" class="text-xs text-muted-foreground">{{ t("editor.settings.reviewRule.ownerOnly") }}</p>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
    </section>
</template>
