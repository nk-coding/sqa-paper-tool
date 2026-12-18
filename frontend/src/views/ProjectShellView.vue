<script setup lang="ts">
/**
 * A project: `/p/:projectId/…` for members, `/s/:token/…` for guests of a share link (resolved via
 * GET /api/share/{token}; guests name themselves once and get the reduced rail). Opens the
 * project's editor session and hands it to the workbench (rail, side panel, main area) — on a phone
 * to the mobile shell instead (ADR 7, lib/viewport.ts; the session stays when the shell switches).
 * An unknown project (e.g. an old `/p/:paperId` reader link) leads back to the project list.
 */
import { computed, defineAsyncComponent, onBeforeUnmount, ref, shallowRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import GuestNameDialog from "@/components/editor/shell/GuestNameDialog.vue";
import ProjectWorkbench from "@/components/editor/shell/ProjectWorkbench.vue";
import { createEditorSession, type EditorSession } from "@/components/editor/shell/session";
import type { ProjectRole } from "@/components/editor/context";
import { errorText } from "@/lib/api";
import { projectsApi } from "@/lib/writing/api";
import { colorFor, loadGuestName } from "@/lib/writing/prefs";
import { useAuthStore } from "@/stores/auth";
import { useViewport } from "@/lib/viewport";

/** The phone's shell, loaded only on a phone. */
const MobileWorkbench = defineAsyncComponent(() => import("@/components/mobile/MobileWorkbench.vue"));

const props = defineProps<{ projectId?: string; shareToken?: string }>();
const { t } = useI18n();
const auth = useAuthStore();
const router = useRouter();
const { phone } = useViewport();

const session = shallowRef<EditorSession | null>(null);
const error = ref<string | null>(null);
const guestName = ref<string | null>(loadGuestName());
const shared = ref<{ project_id: string; title: string; role: ProjectRole } | null>(null);
const token = computed(() => props.shareToken ?? null);
/** A guest without a name yet (a signed-in user opening a share link uses their own). */
const needsName = computed(() => !!token.value && !auth.me && !guestName.value);

function displayName(): string {
    return auth.me?.display_name || auth.me?.username || guestName.value || t("editor.guest.anonymous");
}

function open(projectId: string, role?: ProjectRole) {
    session.value?.dispose();
    const name = displayName();
    const s = createEditorSession({
        projectId, shareToken: token.value, guestName, role, user: { name, color: colorFor(name) },
    });
    session.value = s;
    void s.start().then(() => {
        if (s.missing.value && !token.value) void router.replace({ name: "projects" });
    });
}

async function resolve() {
    session.value?.dispose();
    session.value = null;
    error.value = null;
    if (!token.value) {
        if (props.projectId) open(props.projectId);
        return;
    }
    try {
        shared.value = await projectsApi.resolveShare(token.value);
    } catch (err) {
        error.value = t("editor.guest.invalid", { detail: errorText(err) });
        return;
    }
    if (!needsName.value) open(shared.value.project_id, shared.value.role);
}

function named(name: string) {
    guestName.value = name;
    if (shared.value) open(shared.value.project_id, shared.value.role);
}

watch(() => [props.projectId, props.shareToken], resolve, { immediate: true });
onBeforeUnmount(() => session.value?.dispose());
</script>

<template>
    <div class="flex h-full min-h-0 w-full flex-col">
        <p v-if="error" class="m-auto max-w-md p-6 text-center text-sm text-muted-foreground">{{ error }}</p>
        <template v-else-if="session">
            <MobileWorkbench v-if="phone" :key="session.ctx.projectId" :session="session" :share-token="token" />
            <ProjectWorkbench v-else :key="session.ctx.projectId" :session="session" :share-token="token" />
        </template>
        <GuestNameDialog v-if="shared && needsName" :title="shared.title" @done="named" />
    </div>
</template>
