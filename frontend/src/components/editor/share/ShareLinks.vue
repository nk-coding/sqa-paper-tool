<script setup lang="ts">
/**
 * Share links of the project (Share & members panel, editors): create view/comment links (edit links:
 * owner only), each valid for at most SHARE_LINK_DAYS (the secret is shown once, with its URL and git
 * clone URL), list them with their creator, renew and revoke them (docs/develop/auth.md "Share links").
 */
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Link2 } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { errorText } from "@/lib/api";
import { SHARE_LINK_DAYS, SHARE_ROLES, type GitInfo, type ShareLink, type ShareRole } from "@/lib/writing/types";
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
/** Days the link stays valid; empty = SHARE_LINK_DAYS (every link expires). */
const expires = ref<number | undefined>();
const created = ref<ShareLink | null>(null);
const busy = ref(false);

/** Only the owner creates edit links (ADR 3 §4). */
const isOwner = computed(() => session.ctx.role.value === "owner");
const roles = computed(() =>
    SHARE_ROLES.filter((v) => v !== "editor" || isOwner.value).map((v) => ({ value: v, label: t(`editor.share.role.${v}`) })),
);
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
        created.value = await session.api.createShareLink(role.value, label.value.trim(), expires.value);
        label.value = "";
        await load();
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}

async function change(fn: () => Promise<unknown>) {
    error.value = null;
    try {
        await fn();
        await load();
    } catch (err) {
        error.value = errorText(err);
    }
}

const revoke = (link: ShareLink) => change(() => session.api.revokeShareLink(link.id));
const renew = (link: ShareLink) => change(() => session.api.renewShareLink(link.id));

onMounted(load);
</script>

<template>
    <section class="space-y-2">
        <h3 class="text-xs font-semibold">{{ t("editor.share.title") }}</h3>
        <p class="text-[11px] text-muted-foreground">{{ t("editor.share.intro") }}</p>
        <p v-if="!isOwner" class="text-[11px] text-muted-foreground">{{ t("editor.share.ownerOnlyEdit") }}</p>

        <form class="flex flex-wrap items-center gap-2" @submit.prevent="create">
            <Segmented v-model="role" :options="roles" :label="t('editor.share.roleLabel')" />
            <Input v-model="label" :placeholder="t('editor.share.label')" class="h-8 min-w-36 flex-1 text-xs md:text-xs" />
            <NumberInput v-model="expires" :min="1" :max="SHARE_LINK_DAYS" size="sm" class="w-32" :placeholder="String(SHARE_LINK_DAYS)" :aria-label="t('editor.share.expiresHint', { days: SHARE_LINK_DAYS })" />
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
            <ShareLinkRow v-for="l in links" :key="l.id" :link="l" @revoke="revoke(l)" @renew="renew(l)" />
        </ul>
    </section>
</template>
