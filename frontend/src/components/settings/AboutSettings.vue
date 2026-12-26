<script setup lang="ts">
/**
 * Global settings, About: the running version, the app's own licence and the open-source parts it is made
 * of (lib/about.ts), with one filter over all of them. Share-link guests see it too, without the list of
 * the server's packages (signed-in users only).
 */
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Input } from "@/components/ui/input";
import { browserLicenses, PROGRAMS, runningVersion, serverLicenses, serverLicenseText, type LicensedPart } from "@/lib/about";
import { errorText } from "@/lib/api";
import { useAuthStore } from "@/stores/auth";
import LicenseList from "./LicenseList.vue";

const { t } = useI18n();
const auth = useAuthStore();
const version = ref<string | null>(null);
const browser = ref<LicensedPart[] | null>([]);
const server = ref<LicensedPart[]>([]);
const error = ref<string | null>(null);
const q = ref("");

function matching(parts: LicensedPart[] | null): LicensedPart[] {
    const needle = q.value.trim().toLowerCase();
    return (parts ?? []).filter((p) => !needle || [p.name, p.license].some((x) => x.toLowerCase().includes(needle)));
}
const shown = computed(() => ({ browser: matching(browser.value), server: matching(server.value), programs: matching(PROGRAMS) }));
const none = computed(() => !Object.values(shown.value).some((list) => list.length));

async function load(what: () => Promise<void>) {
    try {
        await what();
    } catch (err) {
        error.value = errorText(err);
    }
}
onMounted(() => {
    void load(async () => void (version.value = await runningVersion()));
    void load(async () => void (browser.value = await browserLicenses()));
    if (auth.me) void load(async () => void (server.value = await serverLicenses()));
});
</script>

<template>
    <section class="space-y-3" data-testid="about-settings">
        <h2 class="text-sm font-semibold">{{ t("settings.about.title") }}</h2>
        <dl class="grid grid-cols-[10rem_auto] justify-start gap-x-4 gap-y-2 text-xs">
            <dt class="text-muted-foreground">{{ t("settings.about.version") }}</dt>
            <dd class="font-mono select-text" data-about-version>{{ version ?? "…" }}</dd>
            <dt class="text-muted-foreground">{{ t("settings.about.license") }}</dt>
            <dd><a href="https://www.apache.org/licenses/LICENSE-2.0" target="_blank" rel="noopener noreferrer" class="text-accent-blue-ink hover:underline">Apache License 2.0</a></dd>
        </dl>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
    </section>
    <section class="space-y-4" data-testid="about-licenses">
        <div>
            <h2 class="text-sm font-semibold">{{ t("settings.about.openSource") }}</h2>
            <p class="text-xs text-muted-foreground">{{ t("settings.about.openSourceHint") }}</p>
        </div>
        <Input v-model="q" class="h-7 text-xs md:text-xs" :placeholder="t('settings.about.filter')" :aria-label="t('settings.about.filter')" />
        <p v-if="browser === null" class="text-xs text-muted-foreground" data-about-no-build>{{ t("settings.about.noBuild") }}</p>
        <LicenseList :title="t('settings.about.browser')" :parts="shown.browser" />
        <LicenseList :title="t('settings.about.server')" :parts="shown.server" :load-text="serverLicenseText" />
        <LicenseList :title="t('settings.about.programs')" :parts="shown.programs" />
        <p v-if="none" class="text-xs text-muted-foreground">{{ t("settings.about.noMatch") }}</p>
    </section>
</template>
