<script setup lang="ts">
/**
 * Global settings, Appearance: light or dark theme and the UI language (decision 2026-12-11: both
 * live here, not in the rail). Stored in the browser (stores/settings), so guests of a share link
 * get this section too.
 */
import { useI18n } from "vue-i18n";
import { Moon, Sun } from "@lucide/vue";
import { Label } from "@/components/ui/label";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { SUPPORTED_LOCALES, type AppLocale } from "@/i18n";
import { useSettingsStore, type Theme } from "@/stores/settings";

const { t } = useI18n();
const settings = useSettingsStore();
const THEMES: { id: Theme; icon: typeof Sun }[] = [{ id: "light", icon: Sun }, { id: "dark", icon: Moon }];
/** Each language is named in itself, so it can be found whichever language is active. */
const LANGUAGE_NAMES: Record<AppLocale, string> = { de: "Deutsch", en: "English" };

function setTheme(v: unknown) {
    if (v === "light" || v === "dark") settings.setTheme(v);
}
function setLanguage(v: unknown) {
    if (SUPPORTED_LOCALES.includes(v as AppLocale)) settings.setLanguage(v as AppLocale);
}
</script>

<template>
    <section class="space-y-4" data-testid="appearance-settings">
        <h2 class="text-sm font-semibold">{{ t("settings.appearance.title") }}</h2>
        <div class="grid grid-cols-[10rem_auto] items-center justify-start gap-x-4 gap-y-4 text-xs">
            <Label id="theme-label" class="text-xs">{{ t("settings.appearance.theme") }}</Label>
            <ToggleGroup type="single" variant="outline" size="sm" :model-value="settings.theme" aria-labelledby="theme-label" @update:model-value="setTheme">
                <ToggleGroupItem v-for="th in THEMES" :key="th.id" :value="th.id" class="text-xs">
                    <component :is="th.icon" class="size-3.5" />{{ t(`settings.appearance.${th.id}`) }}
                </ToggleGroupItem>
            </ToggleGroup>
            <Label id="language-label" class="text-xs">{{ t("settings.appearance.language") }}</Label>
            <ToggleGroup type="single" variant="outline" size="sm" :model-value="settings.language" aria-labelledby="language-label" @update:model-value="setLanguage">
                <ToggleGroupItem v-for="l in SUPPORTED_LOCALES" :key="l" :value="l" :lang="l" class="text-xs">{{ LANGUAGE_NAMES[l] }}</ToggleGroupItem>
            </ToggleGroup>
        </div>
    </section>
</template>
