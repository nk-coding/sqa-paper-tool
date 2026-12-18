<script setup lang="ts">
/**
 * The trigger of every tooltip. On a phone (ADR 7 §2), where nothing hovers, a long press shows the
 * tooltip (lib/longPress.ts) and it hides a moment later or at the next touch; a tap still acts.
 */
import { computed, onBeforeUnmount } from "vue"
import { useEventListener } from "@vueuse/core"
import type { TooltipTriggerProps } from "reka-ui"
import { injectTooltipRootContext, TooltipTrigger } from "reka-ui"
import { useLongPress } from "@/lib/longPress"
import { useViewport } from "@/lib/viewport"

const props = defineProps<TooltipTriggerProps>()
/** How long a long-pressed hint stays (ms). */
const SHOWN_MS = 1500

const root = injectTooltipRootContext()
const { phone } = useViewport()
let timer: ReturnType<typeof setTimeout> | null = null
function hide() {
  if (timer) clearTimeout(timer)
  timer = null
  root.onClose()
}
useLongPress(computed(() => (phone.value ? root.trigger.value : null)), () => {
  root.onOpen()
  if (timer) clearTimeout(timer)
  timer = setTimeout(hide, SHOWN_MS)
})
useEventListener(document, "pointerdown", () => timer && hide(), { passive: true })
onBeforeUnmount(() => timer && clearTimeout(timer))
</script>

<template>
  <TooltipTrigger
    data-slot="tooltip-trigger"
    v-bind="props"
  >
    <slot />
  </TooltipTrigger>
</template>
