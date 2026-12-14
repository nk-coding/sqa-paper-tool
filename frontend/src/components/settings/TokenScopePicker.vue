<script setup lang="ts">
/**
 * The permissions of a new agent token (TokensPanel): a segmented switch of presets (Read only,
 * Read and edit, All permissions; "Custom" appears only while the choice matches none) above one
 * row per scope with its name, identifier and what it unlocks. Rules in lib/tokenScopes.ts.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Checkbox } from "@/components/ui/checkbox";
import Segmented from "@/components/editor/shell/Segmented.vue";
import type { SegmentedOption } from "@/components/editor/shell/segmented";
import { SCOPE_PRESETS, SCOPE_PRESET_IDS, TOKEN_SCOPES, presetOf, toggleScope, type ScopePreset } from "@/lib/tokenScopes";
import type { TokenScope } from "@/types";

const model = defineModel<TokenScope[]>({ required: true });
const { t } = useI18n();

const preset = computed<ScopePreset | "custom">({
    get: () => presetOf(model.value),
    set: (p) => {
        if (p !== "custom") model.value = [...SCOPE_PRESETS[p]];
    },
});
const options = computed<SegmentedOption<ScopePreset | "custom">[]>(() => [
    ...SCOPE_PRESET_IDS.map((p) => ({ value: p, label: t(`settings.tokens.preset.${p}`) })),
    ...(preset.value === "custom" ? [{ value: "custom" as const, label: t("settings.tokens.preset.custom") }] : []),
]);

function set(scope: TokenScope, on: boolean | "indeterminate") {
    model.value = toggleScope(model.value, scope, on === true);
}
</script>

<template>
    <fieldset class="space-y-2" data-testid="token-scopes">
        <legend class="mb-1 text-xs font-medium">{{ t("settings.tokens.scopes") }}</legend>
        <Segmented v-model="preset" class="w-fit" :options="options" :label="t('settings.tokens.scopes')" />
        <p class="text-xs text-muted-foreground">{{ t(`settings.tokens.presetHint.${preset}`) }}</p>
        <ul class="divide-y rounded-md border">
            <li v-for="s in TOKEN_SCOPES" :key="s">
                <label class="flex cursor-pointer items-start gap-2 px-2.5 py-1.5">
                    <Checkbox class="mt-0.5" :model-value="model.includes(s)" @update:model-value="(v) => set(s, v)" />
                    <span class="min-w-0">
                        <span class="text-xs font-medium">{{ t(`settings.tokens.scope.${s}`) }}</span>
                        <code class="ml-1.5 font-mono text-[10px] text-muted-foreground">{{ s }}</code>
                        <span class="block text-xs text-muted-foreground">{{ t(`settings.tokens.scopeHint.${s}`) }}</span>
                    </span>
                </label>
            </li>
        </ul>
    </fieldset>
</template>
