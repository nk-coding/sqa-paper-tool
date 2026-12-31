<script setup lang="ts">
/**
 * The rail's Git & history panel (git): git sign-in setup for this computer, clone URL, named versions (editors name the
 * live state), commits with per-file diffs and restore. A project nobody wrote in yet shows how to push
 * an existing repository into it; owners also see what force pushes replaced. Follows `git` events. Older
 * commits load page by page.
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
import CopyBlock from "@/components/common/CopyBlock.vue";
import { connectCommands } from "@/lib/gitLogin";
import CommitRow from "./CommitRow.vue";
import GitSetupHint from "./GitSetupHint.vue";

const { t } = useI18n();
const session = useSession();
const git = ref<GitInfo | null>(null);
const commits = ref<Commit[]>([]);
const versions = ref<ProjectVersion[]>([]);
const error = ref<string | null>(null);
/** Whether git has commits older than the listed ones. */
const more = ref(false);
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

const PAGE = 50;
let run = 0;

/** The newest page; what an older page added is dropped, since a push may have replaced the history. */
async function load() {
    const mine = ++run;
    loading.value = true;
    error.value = null;
    try {
        const [info, newest, named] = await Promise.all([
            session.api.git(), session.api.history(PAGE), session.api.versions(),
        ]);
        if (mine !== run) return;
        [git.value, commits.value, versions.value] = [info, newest, named];
        more.value = newest.length === PAGE;
    } catch (err) {
        if (mine === run) error.value = errorText(err);
    } finally {
        if (mine === run) loading.value = false;
    }
}

async function loadOlder() {
    const mine = ++run;
    loading.value = true;
    error.value = null;
    try {
        const older = await session.api.history(PAGE, commits.value.length);
        if (mine !== run) return;
        const known = new Set(commits.value.map((c) => c.sha));
        commits.value = [...commits.value, ...older.filter((c) => !known.has(c.sha))];
        more.value = older.length === PAGE;
    } catch (err) {
        if (mine === run) error.value = errorText(err);
    } finally {
        if (mine === run) loading.value = false;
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
                <GitSetupHint />
                <p class="text-[11px] text-muted-foreground">
                    {{ t("editor.history.clone") }}
                    <span v-if="git.dirty">· {{ t("editor.history.dirty") }}</span>
                </p>
                <CopyField :value="`git clone ${git.clone_url}`" :label="t('editor.history.clone')" />
                <div v-if="git.first_push" class="space-y-1.5 rounded-md bg-muted px-3 py-2 text-[11px]" data-git-first-push>
                    <p>{{ t("editor.history.firstPush") }}</p>
                    <CopyBlock class="bg-background" :value="connectCommands(git.clone_url)" :label="t('editor.history.firstPush')" />
                </div>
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
            <div v-if="more" class="border-t border-border p-2">
                <Button variant="ghost" size="sm" class="h-8 w-full text-xs" :disabled="loading" data-history-older @click="loadOlder">
                    {{ t("editor.history.older") }}
                </Button>
            </div>
            <section v-if="git?.replaced?.length" class="border-t border-border" data-git-replaced>
                <h3 class="px-3 pt-3 text-xs font-semibold">{{ t("editor.history.replaced") }}</h3>
                <p class="px-3 pb-1 text-[11px] text-muted-foreground">{{ t("editor.history.replacedHint") }}</p>
                <ul class="divide-y divide-border">
                    <CommitRow v-for="c in git.replaced" :key="c.sha" :commit="c" @restored="load" />
                </ul>
            </section>
        </div>
    </div>
</template>
