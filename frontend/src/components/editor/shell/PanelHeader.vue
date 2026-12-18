<script setup lang="ts">
/**
 * The band on top of a side panel of the project rail: its title, its actions, collapse. A fitting
 * bar (`components/layout/bar`): in a narrow panel the title truncates and the actions (`BarAction`,
 * `BarItem`) go into "…"; collapse stays. On a phone (ADR 7) the panel fills a screen under its own top
 * bar: no title and no collapse there, only the band of actions, and no band at all without any (a slot
 * whose items are all `v-if`ed away for the phone counts as none).
 */
import { Comment, Fragment, ref, useSlots, type VNode } from "vue";
import { useI18n } from "vue-i18n";
import { PanelLeftClose } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { BarItem, BarMore, useFittingBar } from "@/components/layout/bar";
import { useViewport } from "@/lib/viewport";
import { useSession } from "./inject";

defineProps<{ title: string }>();
const { t } = useI18n();
const session = useSession();
const bar = ref<HTMLElement | null>(null);
useFittingBar(bar);
const { phone } = useViewport();
const slots = useSlots();
/** Whether `nodes` render anything (not only the comments a false `v-if` leaves). */
const renders = (nodes: VNode[] | undefined): boolean =>
    !!nodes?.some((n) => n.type !== Comment && (n.type !== Fragment || renders(n.children as VNode[])));
</script>

<template>
    <div v-if="!phone || renders(slots.default?.())" ref="bar" class="flex h-10 shrink-0 items-center gap-0.5 bg-panel-header pr-1.5 pl-3 whitespace-nowrap phone:h-11 phone:pr-3" data-panel-header data-fitting-bar>
        <BarItem :priority="90" :flex="48" class="flex-1"><h2 v-if="!phone" class="min-w-0 truncate text-xs font-medium">{{ title }}</h2></BarItem>
        <slot />
        <BarMore />
        <BarItem v-if="!phone" :priority="100">
            <TooltipButton variant="ghost" size="icon-sm" side="bottom" align="end" :tooltip="t('editor.side.collapse')" @click="session.sidePanel.value = false">
                <PanelLeftClose class="size-4" />
            </TooltipButton>
        </BarItem>
    </div>
</template>
