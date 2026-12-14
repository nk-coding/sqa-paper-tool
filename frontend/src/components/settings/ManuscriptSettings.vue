<script setup lang="ts">
/**
 * Project settings, manuscript part: engine, main file, auto-compile, spell-check language and
 * "everyone tracks changes" (shared by all members; editors change them) — or, in a related-work-only project, adding a
 * manuscript from a template.
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { FilePlus2 } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { setSpellLanguage } from "@/components/editor/latex/spellLang";
import { setProjectTracking } from "@/lib/trackChanges/mode";
import TemplatePicker from "@/components/editor/shell/TemplatePicker.vue";
import { useProjectShell } from "@/components/layout/projectShell";
import { ENGINES, SPELL_LANGS, type Engine, type ProjectStart, type SpellLang } from "@/lib/writing/types";

const { t } = useI18n();
const router = useRouter();
const shell = useProjectShell()!;
const session = computed(() => shell.session.value!);
const project = computed(() => shell.project.value);
const disabled = computed(() => !shell.canEdit.value);
const texFiles = computed(() => session.value.files.value.filter((f) => f.kind === "text" && f.path.endsWith(".tex")));
const template = ref<ProjectStart>("article");
const busy = ref(false);

function setEngine(e: unknown) {
    if (typeof e === "string" && e !== project.value?.engine) void session.value.updateProject({ engine: e as Engine });
}
function setMain(path: unknown) {
    if (typeof path === "string" && path !== project.value?.main_path) void session.value.updateProject({ main_path: path });
}
function setSpell(lang: unknown) {
    if (typeof lang !== "string") return;
    setSpellLanguage(session.value.ctx, lang as SpellLang);
    void session.value.updateProject({ settings: { spell_lang: lang as SpellLang } });
}

function setTracking(on: boolean) {
    setProjectTracking(session.value.ctx, on);
    void session.value.updateProject({ settings: { track_changes: on } });
}

async function addManuscript() {
    if (template.value === "related") return;
    busy.value = true;
    try {
        await session.value.updateProject({ manuscript: true, template: template.value });
        if (shell.manuscript.value) await router.push(shell.to("files"));
    } finally {
        busy.value = false;
    }
}
</script>

<template>
    <section v-if="shell.manuscript.value && project" class="space-y-3" data-testid="manuscript-settings">
        <h2 class="text-sm font-semibold">{{ t("editor.settings.manuscript") }}</h2>
        <div class="grid grid-cols-[12rem_minmax(0,18rem)] items-center gap-x-4 gap-y-3 text-xs">
            <Label class="text-xs">{{ t("editor.build.engine") }}</Label>
            <Select :model-value="project.engine" :disabled="disabled" @update:model-value="setEngine">
                <SelectTrigger size="sm" class="h-8 text-xs" :aria-label="t('editor.build.engine')"><SelectValue /></SelectTrigger>
                <SelectContent>
                    <SelectItem v-for="e in ENGINES" :key="e" :value="e" class="font-mono text-xs">{{ e }}</SelectItem>
                </SelectContent>
            </Select>
            <Label class="text-xs">{{ t("editor.build.mainFile") }}</Label>
            <Select :model-value="project.main_path" :disabled="disabled || !texFiles.length" @update:model-value="setMain">
                <SelectTrigger size="sm" class="h-8 text-xs" :aria-label="t('editor.build.mainFile')"><SelectValue /></SelectTrigger>
                <SelectContent>
                    <SelectItem v-for="f in texFiles" :key="f.id" :value="f.path" class="font-mono text-xs">{{ f.path }}</SelectItem>
                </SelectContent>
            </Select>
            <Label class="text-xs" for="auto-compile">{{ t("editor.build.autoCompile") }}</Label>
            <Switch id="auto-compile" v-model="session.autoCompile.value" :disabled="disabled" />
            <Label class="text-xs">{{ t("editor.build.spellCheck") }}</Label>
            <Select :model-value="project.settings?.spell_lang ?? 'off'" :disabled="disabled" @update:model-value="setSpell">
                <SelectTrigger size="sm" class="h-8 text-xs" :aria-label="t('editor.build.spellCheck')"><SelectValue /></SelectTrigger>
                <SelectContent>
                    <SelectItem v-for="l in SPELL_LANGS" :key="l" :value="l" class="text-xs">{{ t(`editor.build.spellLang.${l}`) }}</SelectItem>
                </SelectContent>
            </Select>
            <Label class="text-xs" for="track-everyone">{{ t("trackChanges.settings.everyone") }}</Label>
            <div class="flex items-center gap-2">
                <Switch id="track-everyone" :model-value="project.settings?.track_changes === true" :disabled="disabled" @update:model-value="setTracking" />
                <span class="text-[11px] text-muted-foreground">{{ t("trackChanges.settings.everyoneHint") }}</span>
            </div>
        </div>
    </section>
    <section v-else-if="project" class="space-y-3" data-testid="manuscript-add">
        <div>
            <h2 class="text-sm font-semibold">{{ t("editor.settings.manuscript") }}</h2>
            <p class="text-xs text-muted-foreground">{{ t("editor.manuscript.none") }}</p>
        </div>
        <template v-if="!disabled">
            <div class="max-w-lg"><TemplatePicker v-model="template" /></div>
            <Button size="sm" :disabled="busy" @click="addManuscript"><FilePlus2 />{{ t("editor.manuscript.add") }}</Button>
        </template>
    </section>
</template>
