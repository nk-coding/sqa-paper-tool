<script setup lang="ts">
/**
 * Who else is in the project's open files right now (Yjs awareness), as initials. The circles overlap
 * to save room and spread apart on hover or keyboard focus (GitHub's avatar stacks), so each one is
 * whole and its name can be read from its hint.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { TooltipHint } from "@/components/ui/tooltip";
import { baseName } from "@/lib/writing/tree";
import { useSession } from "./inject";

const MAX = 5;
/** One circle: overlapping its left neighbour, apart from it while the stack is hovered or focused. */
const AVATAR = [
    "flex size-6 shrink-0 items-center justify-center rounded-full text-[10px] font-semibold ring-2 ring-desk outline-none",
    "focus-visible:ring-ring not-first:-ml-1.5 group-hover/presence:not-first:ml-0.5 group-focus-within/presence:not-first:ml-0.5",
    "transition-[margin] duration-(--motion-hint-in) ease-(--motion-arrive) motion-reduce:transition-none",
].join(" ");
const { t } = useI18n();
const session = useSession();
const users = computed(() => session.registry.presence.value);

function initials(name: string): string {
    const parts = name.trim().split(/\s+/);
    return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase() || "?";
}

function hint(u: { name: string; files: string[] }): string {
    const paths = u.files.map((id) => session.files.value.find((f) => f.id === id)?.path).filter((p): p is string => !!p);
    return paths.length ? t("editor.presence.in", { name: u.name, files: paths.map(baseName).join(", ") }) : u.name;
}
</script>

<template>
    <div v-if="users.length" class="group/presence flex items-center" :aria-label="t('editor.presence.label')" data-presence>
        <TooltipHint v-for="u in users.slice(0, MAX)" :key="u.name" :text="hint(u)" side="bottom">
            <span
                tabindex="0"
                :class="[AVATAR, 'text-white']"
                :style="{ backgroundColor: u.color }"
                data-presence-avatar
            >{{ initials(u.name) }}</span>
        </TooltipHint>
        <TooltipHint v-if="users.length > MAX" :text="users.slice(MAX).map((u) => u.name).join(', ')" side="bottom">
            <span tabindex="0" :class="[AVATAR, 'bg-muted']" data-presence-avatar>+{{ users.length - MAX }}</span>
        </TooltipHint>
    </div>
</template>
