<script setup lang="ts">
import { Button } from "@/components/ui/button";
import { i18n } from "@/i18n";

/**
 * "A new version is available": a small card at the bottom right, never a dialog. Mounted as its
 * own little app by src/pwa (outside App.vue), so it uses the global i18n instance directly.
 */
defineProps<{ onReload: () => void; onDismiss: () => void }>();
const t = i18n.global.t;
</script>

<template>
    <Transition name="motion-hint" appear>
        <div
            role="status"
            class="fixed right-4 bottom-4 z-[100] flex items-center gap-3 rounded-md border bg-popover py-2 pr-2 pl-4 text-sm text-popover-foreground shadow-md"
        >
            <span>{{ t("shell.update.available") }}</span>
            <Button size="sm" variant="ghost" @click="onDismiss">{{ t("shell.update.dismiss") }}</Button>
            <Button size="sm" @click="onReload">{{ t("shell.update.reload") }}</Button>
        </div>
    </Transition>
</template>
