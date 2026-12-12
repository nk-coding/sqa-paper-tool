<script setup lang="ts">
/** Who else is in the project's open files right now (Yjs awareness), as initials. */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { TooltipHint } from "@/components/ui/tooltip";
import { baseName } from "@/lib/writing/tree";
import { useSession } from "./inject";

const MAX = 5;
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
    <div v-if="users.length" class="flex items-center -space-x-1.5" :aria-label="t('editor.presence.label')">
        <TooltipHint v-for="u in users.slice(0, MAX)" :key="u.name" :text="hint(u)" side="bottom">
            <span
                class="flex size-6 items-center justify-center rounded-full text-[10px] font-semibold text-white ring-2 ring-desk"
                :style="{ backgroundColor: u.color }"
            >{{ initials(u.name) }}</span>
        </TooltipHint>
        <TooltipHint v-if="users.length > MAX" :text="users.slice(MAX).map((u) => u.name).join(', ')" side="bottom">
            <span class="flex size-6 items-center justify-center rounded-full bg-muted text-[10px] font-semibold ring-2 ring-desk">
                +{{ users.length - MAX }}
            </span>
        </TooltipHint>
    </div>
</template>
