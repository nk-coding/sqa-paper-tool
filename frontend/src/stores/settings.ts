import { defineStore } from "pinia";
import { computed, watch, watchEffect } from "vue";
import { usePreferredDark, useStorage } from "@vueuse/core";
import { i18n, DEFAULT_LOCALE, SUPPORTED_LOCALES, type AppLocale } from "@/i18n";
import { STORAGE_KEYS } from "@/lib/storageKeys";

/** The two themes there are. There is no third, system-following one. */
export type Theme = "light" | "dark";

/**
 * Persisted user settings (language, color theme), chosen in the settings dialog (Appearance).
 *
 * - Theme is binary: light or dark, persisted in localStorage and applied as the
 *   `dark` class on the document element. The system preference decides only
 *   what the first visit looks like — from the first explicit choice on, the
 *   theme is the user's.
 * - Language is persisted via `useStorage` and mirrored into the i18n instance.
 *   It is the UI language; a project's Gutachten language is `project.lang`.
 */
/** `--desk` of each theme as hex (oklch 0.967 / 0.07, index.css), for `<meta name="theme-color">`. */
export const DESK_COLOR: Record<Theme, string> = { light: "#f3f4f6", dark: "#000104" };

export const useSettingsStore = defineStore("settings", () => {
    const preferredDark = usePreferredDark();
    const theme = useStorage<Theme>(STORAGE_KEYS.theme, preferredDark.value ? "dark" : "light");
    if (theme.value !== "light" && theme.value !== "dark") {
        theme.value = preferredDark.value ? "dark" : "light";
    }

    watchEffect(() => {
        document.documentElement.classList.toggle("dark", theme.value === "dark");
        // The installed app's title bar takes the desk's colour (--desk, index.css).
        document.querySelector('meta[name="theme-color"]')?.setAttribute("content", DESK_COLOR[theme.value]);
    });

    const language = useStorage<AppLocale>(STORAGE_KEYS.language, DEFAULT_LOCALE);

    // Keep the i18n active locale (and <html lang>) in sync with the persisted language.
    watch(
        language,
        (value) => {
            const next = SUPPORTED_LOCALES.includes(value) ? value : DEFAULT_LOCALE;
            i18n.global.locale.value = next;
            document.documentElement.lang = next;
        },
        { immediate: true },
    );

    function setTheme(value: Theme) {
        theme.value = value;
    }

    function setLanguage(value: AppLocale) {
        language.value = value;
    }

    const isDark = computed(() => theme.value === "dark");

    return {
        theme,
        isDark,
        language,
        setTheme,
        setLanguage,
    };
});
