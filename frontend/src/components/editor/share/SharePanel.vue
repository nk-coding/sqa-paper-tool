<script setup lang="ts">
/**
 * The rail's Share & members panel: members and their roles, share links (editors), and the git
 * clone URL for members. Not shown to share-link guests.
 */
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import type { GitInfo } from "@/lib/writing/types";
import { useSession } from "../shell/inject";
import PanelHeader from "../shell/PanelHeader.vue";
import CopyField from "./CopyField.vue";
import MembersList from "./MembersList.vue";
import ShareLinks from "./ShareLinks.vue";

const { t } = useI18n();
const session = useSession();
const git = ref<GitInfo | null>(null);
const canShare = computed(() => !session.ctx.shareToken && session.ctx.canEdit.value);

onMounted(async () => {
    if (session.manuscript.value) git.value = await session.api.git().catch(() => null);
});
</script>

<template>
    <div class="flex h-full min-h-0 flex-col">
        <PanelHeader :title="t('shell.project.share')" />
        <div class="min-h-0 flex-1 space-y-5 overflow-auto p-3">
            <MembersList />
            <ShareLinks v-if="canShare" :git="git" />
            <section v-if="git" class="space-y-1">
                <h3 class="text-xs font-semibold">{{ t("editor.share.cloneTitle") }}</h3>
                <p class="text-[11px] text-muted-foreground">{{ t("editor.share.cloneMembers") }}</p>
                <CopyField :value="`git clone ${git.clone_url}`" :label="t('editor.share.cloneMembers')" />
            </section>
        </div>
    </div>
</template>
