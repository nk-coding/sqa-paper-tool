<script setup lang="ts">
/**
 * The account on a phone's project list (ADR 7; the rails' account button and gears on the desktop):
 * the initials open a sheet with who is signed in, the settings sections (dialogs over the page as
 * full-height sheets) and sign out. Admin pages stay on the desktop.
 */
import { TooltipHint } from "@/components/ui/tooltip";
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { CircleUser, KeyRound, LogOut, Palette } from "@lucide/vue";
import { Badge } from "@/components/ui/badge";
import { Sheet } from "@/components/ui/sheet";
import { initialsOf, useSignOut } from "@/components/layout/account";
import { SETTINGS_QUERY, SETTINGS_SECTIONS, useQueryDialog } from "@/components/settings/dialogQuery";
import { useAuthStore } from "@/stores/auth";
import SheetRows, { type SheetRow } from "./SheetRows.vue";

const { t } = useI18n();
const auth = useAuthStore();
const signOut = useSignOut();
const settings = useQueryDialog(SETTINGS_QUERY, () => SETTINGS_SECTIONS);
const open = ref(false);
const rows = computed<SheetRow[]>(() => [
    { id: "account", icon: CircleUser, label: t("mobile.more.account"), to: settings.link("account") },
    { id: "appearance", icon: Palette, label: t("mobile.more.settings"), to: settings.link("appearance") },
    { id: "tokens", icon: KeyRound, label: t("settings.sections.tokens"), to: settings.link("tokens") },
    { id: "logout", icon: LogOut, label: t("shell.menu.logout"), run: () => void signOut() },
]);
</script>

<template>
    <template v-if="auth.me">
        <TooltipHint :text="t('shell.menu.open')" side="bottom">
            <button type="button" class="flex size-11 shrink-0 items-center justify-center rounded-md" :aria-label="t('shell.menu.open')" data-mobile-account @click="open = true">
                <span class="flex size-7 items-center justify-center rounded-full bg-muted text-[11px] font-semibold tracking-wide text-muted-foreground">{{ initialsOf(auth.me) }}</span>
            </button>
        </TooltipHint>
        <Sheet v-model:open="open" :title="t('shell.menu.open')">
            <div class="px-4 pb-2">
                <p class="text-xs text-muted-foreground">{{ t("shell.menu.signedInAs") }}</p>
                <p class="truncate text-[15px] font-medium">{{ auth.me.display_name || auth.me.username }}</p>
                <Badge variant="secondary" class="mt-1">{{ t(`shell.role.${auth.me.role}`) }}</Badge>
            </div>
            <SheetRows :rows="rows" name="account" @chosen="open = false" />
        </Sheet>
    </template>
</template>
