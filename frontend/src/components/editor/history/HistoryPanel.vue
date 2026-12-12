<script setup lang="ts">
/**
 * The rail's Git & history panel (git, stream D): clone URL, named versions (editors name the
 * live state), commits with per-file diffs and restore. Follows `git` events.
 */
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Tag } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorText } from "@/lib/api";
import { useRowListKeys } from "@/lib/rowList";
import type { Commit, GitInfo, ProjectVersion } from "@/lib/writing/types";
import CopyField from "../share/CopyField.vue";
import { useSession } from "../shell/inject";
import PanelHeader from "../shell/PanelHeader.vue";
import CommitRow from "./CommitRow.vue";

const { t } = useI18n();
const session = useSession();
const git = ref<GitInfo | null>(null);
const commits = ref<Commit[]>([]);
const versions = ref<ProjectVersion[]>([]);
const error = ref<string | null>(null);
const loading = ref(false);
const label = ref("");
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

/** Version labels by commit sha (a commit can carry several). */
const versionOf = computed(() => {
    const m = new Map<string, string>();
    for (const v of versions.value) m.set(v.commit_sha, m.has(v.commit_sha) ? `${m.get(v.commit_sha)}, ${v.label}` : v.label);
    return m;
});

async function load() {
    loading.value = true;
    error.value = null;
    try {
        [git.value, commits.value, versions.value] = await Promise.all([
            session.api.git(), session.api.history(50), session.api.versions(),
        ]);
    } catch (err) {
        error.value = errorText(err);
    } finally {
        loading.value = false;
    }
}

async function nameVersion() {
    if (!label.value.trim()) return;
    try {
        await session.api.createVersion(label.value.trim());
        label.value = "";
        await load();
    } catch (err) {
        error.value = errorText(err);
    }
}

let off: (() => void) | null = null;
onMounted(() => {
    void load();
    off = session.ctx.onEvent("git", () => void load());
});
onBeforeUnmount(() => off?.());
</script>

<template>
    <div class="flex h-full min-h-0 flex-col">
        <PanelHeader :title="t('shell.project.history')" />
        <div class="space-y-2 border-b border-border p-3">
            <template v-if="git">
                <p class="text-[11px] text-muted-foreground">
                    {{ t("editor.history.clone") }}
                    <span v-if="git.dirty">· {{ t("editor.history.dirty") }}</span>
                </p>
                <CopyField :value="`git clone ${git.clone_url}`" :label="t('editor.history.clone')" />
            </template>
            <form v-if="session.ctx.canEdit.value" class="flex flex-wrap items-center gap-1" @submit.prevent="nameVersion">
                <Input v-model="label" :placeholder="t('editor.history.versionLabel')" class="h-8 min-w-32 flex-1 text-xs md:text-xs" />
                <Button type="submit" size="sm" variant="outline" class="h-8 text-xs" :disabled="!label.trim()">
                    <Tag class="size-3.5" />{{ t("editor.history.nameVersion") }}
                </Button>
            </form>
        </div>
        <p v-if="error" class="px-3 py-2 text-xs text-destructive">{{ error }}</p>
        <div class="min-h-0 flex-1 overflow-auto">
            <p v-if="loading && !commits.length" class="p-3 text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
            <p v-else-if="!commits.length" class="p-3 text-xs text-muted-foreground">{{ t("editor.history.empty") }}</p>
            <ul ref="list" class="divide-y divide-border">
                <CommitRow v-for="c in commits" :key="c.sha" :commit="c" :version="versionOf.get(c.sha)" @restored="load" />
            </ul>
        </div>
    </div>
</template>
