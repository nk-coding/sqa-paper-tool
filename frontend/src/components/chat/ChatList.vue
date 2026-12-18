<script setup lang="ts">
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import { Trash2 } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { formatDateTime } from "@/lib/format";
import { useRowListKeys } from "@/lib/rowList";
import type { Chat } from "@/lib/chatTypes";
import { useRelated } from "@/components/related/context";

/** The user's chats in this project, newest first (chats are private to their owner). */
defineProps<{ chats: Chat[]; activeId?: string | null }>();
const emit = defineEmits<{ remove: [id: string] }>();
const { t, locale } = useI18n();
const { to } = useRelated();
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);
</script>

<template>
    <div class="min-h-0 flex-1 overflow-y-auto">
        <p v-if="!chats.length" class="p-4 text-xs text-muted-foreground">{{ t("chat.list.empty") }}</p>
        <ul ref="list" class="divide-y divide-border">
            <li v-for="c in chats" :key="c.id" class="group row-focus flex items-center phone:min-h-11" :class="c.id === activeId && 'bg-accent'" data-row>
                <RouterLink
                    :to="to('chat', { chatId: c.id })"
                    class="min-w-0 flex-1 px-3 py-1.5 hover:bg-accent"
                    :aria-current="c.id === activeId ? 'page' : undefined"
                    data-row-main
                >
                    <p class="truncate text-xs font-medium">{{ c.title || t("chat.list.untitled") }}</p>
                    <p class="text-[11px] text-muted-foreground tabular-nums">{{ formatDateTime(c.updated_at, locale) }}</p>
                </RouterLink>
                <TooltipButton
                    variant="ghost"
                    size="icon-sm"
                    class="mr-1 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 phone:mr-3 phone:opacity-100"
                    :tooltip="t('chat.list.delete')"
                    @click="emit('remove', c.id)"
                >
                    <Trash2 class="size-3.5" />
                </TooltipButton>
            </li>
        </ul>
    </div>
</template>
