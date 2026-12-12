<script setup lang="ts">
/**
 * Share links of the project (Share & members panel, editors): create view/edit links (the secret
 * is shown once, with its URL and git clone URL), list and revoke them.
 */
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Link2 } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorText } from "@/lib/api";
import type { GitInfo, ShareLink, ShareRole } from "@/lib/writing/types";
import Segmented from "../shell/Segmented.vue";
import { useSession } from "../shell/inject";
import CopyField from "./CopyField.vue";
import ShareLinkRow from "./ShareLinkRow.vue";

const props = defineProps<{ git: GitInfo | null }>();
const { t } = useI18n();
const session = useSession();

const links = ref<ShareLink[]>([]);
const error = ref<string | null>(null);
const role = ref<ShareRole>("viewer");
const label = ref("");
const expires = ref<string | number>("");
const created = ref<ShareLink | null>(null);
const busy = ref(false);

const roles = computed(() => (["viewer", "editor"] as ShareRole[]).map((v) => ({ value: v, label: t(`editor.share.role.${v}`) })));
const shareClone = computed(() => {
    const hint = props.git?.clone_url_share_hint;
    return hint && created.value?.token ? hint.replace("<share-token>", created.value.token) : null;
});

async function load() {
    try {
        links.value = await session.api.shareLinks();
    } catch (err) {
        error.value = errorText(err);
    }
}

async function create() {
    busy.value = true;
    error.value = null;
    try {
        const days = Number(expires.value);
        created.value = await session.api.createShareLink(role.value, label.value.trim(), days > 0 ? days : null);
        label.value = "";
        await load();
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}

async function revoke(link: ShareLink) {
    try {
        await session.api.revokeShareLink(link.id);
        await load();
    } catch (err) {
        error.value = errorText(err);
    }
}

onMounted(load);
</script>

<template>
    <section class="space-y-2">
        <h3 class="text-xs font-semibold">{{ t("editor.share.title") }}</h3>
        <p class="text-[11px] text-muted-foreground">{{ t("editor.share.intro") }}</p>

        <form class="flex flex-wrap items-center gap-2" @submit.prevent="create">
            <Segmented v-model="role" :options="roles" :label="t('editor.share.roleLabel')" />
            <Input v-model="label" :placeholder="t('editor.share.label')" class="h-8 min-w-36 flex-1 text-xs md:text-xs" />
            <Input v-model="expires" type="number" min="1" :placeholder="t('editor.share.expires')" class="h-8 w-28 text-xs md:text-xs" />
            <Button type="submit" size="sm" :disabled="busy"><Link2 class="size-3.5" />{{ t("editor.share.create") }}</Button>
        </form>

        <div v-if="created?.url" class="space-y-1.5 rounded-md bg-muted/50 p-2">
            <p class="text-xs font-medium">{{ t("editor.share.createdOnce") }}</p>
            <CopyField :value="created.url" :label="t('editor.share.url')" />
            <template v-if="shareClone">
                <p class="pt-1 text-xs text-muted-foreground">{{ t("editor.share.cloneShare") }}</p>
                <CopyField :value="`git clone ${shareClone}`" :label="t('editor.share.cloneShare')" />
            </template>
        </div>

        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
        <p v-if="!links.length" class="py-1 text-xs text-muted-foreground">{{ t("editor.share.noLinks") }}</p>
        <ul class="divide-y divide-border">
            <ShareLinkRow v-for="l in links" :key="l.id" :link="l" @revoke="revoke(l)" />
        </ul>
    </section>
</template>
