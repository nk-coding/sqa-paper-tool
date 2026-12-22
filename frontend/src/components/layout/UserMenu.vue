<script setup lang="ts">
/**
 * The account button at the foot of both rails: who is signed in and sign out. Language and theme
 * live in the settings dialog (Appearance), which the gear above it opens.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { LogOut } from "@lucide/vue";
import { Badge } from "@/components/ui/badge";
import { TooltipButton } from "@/components/ui/button";
import {
    DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useAuthStore } from "@/stores/auth";
import { initialsOf, useSignOut } from "./account";
import { RAIL_BUTTON, RAIL_FOCUS } from "./nav";

const { t } = useI18n();
const auth = useAuthStore();
const initials = computed(() => initialsOf(auth.me));
const logout = useSignOut();
</script>

<template>
    <DropdownMenu v-if="auth.me">
        <DropdownMenuTrigger as-child>
            <TooltipButton variant="ghost" size="icon" side="right" :class="[RAIL_BUTTON, RAIL_FOCUS]" :tooltip="t('shell.menu.open')">
                <span class="flex size-6 items-center justify-center rounded-full bg-muted text-[10px] font-semibold tracking-wide text-muted-foreground">
                    {{ initials }}
                </span>
            </TooltipButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent side="right" align="end" :side-offset="8" class="w-60">
            <DropdownMenuLabel class="space-y-1 font-normal">
                <p class="text-[11px] text-muted-foreground">{{ t("shell.menu.signedInAs") }}</p>
                <p class="truncate text-sm font-medium">{{ auth.me.display_name || auth.me.username }}</p>
                <Badge variant="secondary" class="mt-1">{{ t(`shell.role.${auth.me.role}`) }}</Badge>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem @select="logout">
                <LogOut />
                {{ t("shell.menu.logout") }}
            </DropdownMenuItem>
        </DropdownMenuContent>
    </DropdownMenu>
</template>
