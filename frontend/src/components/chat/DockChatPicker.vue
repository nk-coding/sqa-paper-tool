<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Check, ChevronDown, MessageSquarePlus } from "@lucide/vue";
import {
    DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { formatDateTime } from "@/lib/format";
import type { Chat } from "@/lib/chatTypes";

/** The dock's chat picker: the open chat's title; the menu starts a new chat or opens a recent one. */
const props = defineProps<{ chats: Chat[]; current: Chat | null }>();
const emit = defineEmits<{ pick: [id: string]; create: [] }>();
const { t, locale } = useI18n();

/** Recent chats shown in the menu (the full view lists them all). */
const RECENT = 12;
const recent = computed(() => props.chats.slice(0, RECENT));
</script>

<template>
    <DropdownMenu>
        <DropdownMenuTrigger
            class="flex min-w-0 flex-1 items-center gap-1 rounded-md px-1.5 py-1 text-left text-xs font-medium outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50"
            data-dock-picker
        >
            <span class="truncate">{{ current ? current.title || t("chat.list.untitled") : t("chat.new") }}</span>
            <ChevronDown class="size-3.5 shrink-0 text-muted-foreground" />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" :side-offset="4" class="w-72">
            <DropdownMenuItem @select="emit('create')">
                <MessageSquarePlus />{{ t("chat.new") }}
            </DropdownMenuItem>
            <template v-if="recent.length">
                <DropdownMenuSeparator />
                <DropdownMenuLabel class="text-[11px] font-normal text-muted-foreground">{{ t("chat.dock.recent") }}</DropdownMenuLabel>
                <DropdownMenuItem v-for="c in recent" :key="c.id" class="items-start" @select="emit('pick', c.id)">
                    <Check class="mt-0.5" :class="c.id === current?.id ? 'opacity-100' : 'opacity-0'" />
                    <span class="min-w-0 flex-1">
                        <span class="block truncate text-xs">{{ c.title || t("chat.list.untitled") }}</span>
                        <span class="block text-[11px] text-muted-foreground tabular-nums">{{ formatDateTime(c.updated_at, locale) }}</span>
                    </span>
                </DropdownMenuItem>
            </template>
        </DropdownMenuContent>
    </DropdownMenu>
</template>
