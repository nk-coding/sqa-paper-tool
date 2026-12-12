<script setup lang="ts" generic="S extends string">
/**
 * The frame both settings dialogs share (SettingsDialog, ProjectSettingsDialog): a reka dialog with
 * the sections as vertical tabs on the desk at the left and the current section on a sheet at the
 * right. Each section is a named slot. Open state and section come from the caller (query-bound).
 */
import { TabsContent, TabsList, TabsRoot, TabsTrigger } from "reka-ui";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import type { FrameSection } from "./dialogQuery";

defineProps<{ title: string; description: string; sections: FrameSection<S>[]; testid: string }>();
const open = defineModel<boolean>("open", { required: true });
const section = defineModel<S>("section", { required: true });
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent
            class="flex h-[min(42rem,calc(100vh-4rem))] gap-0 overflow-hidden bg-desk p-0 sm:max-w-4xl"
            :data-testid="testid"
        >
            <TabsRoot v-model="section" orientation="vertical" class="flex min-h-0 min-w-0 flex-1">
                <div class="flex w-56 shrink-0 flex-col gap-3 px-3 py-4">
                    <div class="px-2">
                        <DialogTitle class="text-sm font-semibold">{{ title }}</DialogTitle>
                        <DialogDescription class="sr-only">{{ description }}</DialogDescription>
                    </div>
                    <TabsList class="flex flex-col gap-0.5" :aria-label="title">
                        <TabsTrigger
                            v-for="s in sections"
                            :key="s.id"
                            :value="s.id"
                            :data-settings-section="s.id"
                            class="flex h-8 items-center gap-2 rounded-md px-2 text-left text-sm text-muted-foreground outline-none row-focus hover:bg-sidebar-accent/60 hover:text-foreground data-[state=active]:bg-sidebar-accent data-[state=active]:text-foreground"
                        >
                            <component :is="s.icon" class="size-4 shrink-0" :stroke-width="1.75" />
                            <span class="truncate">{{ s.label }}</span>
                        </TabsTrigger>
                    </TabsList>
                </div>
                <div class="sheet my-1.5 mr-1.5 flex min-h-0 min-w-0 flex-1 flex-col">
                    <div class="min-h-0 flex-1 overflow-auto">
                        <TabsContent v-for="s in sections" :key="s.id" :value="s.id" class="space-y-8 p-6 pr-12 outline-none">
                            <slot :name="s.id" />
                        </TabsContent>
                    </div>
                </div>
            </TabsRoot>
        </DialogContent>
    </Dialog>
</template>
