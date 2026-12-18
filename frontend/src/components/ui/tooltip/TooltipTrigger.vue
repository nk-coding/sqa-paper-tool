<script setup lang="ts">
/**
 * The trigger of every tooltip. On a phone (ADR 7 §2), where nothing hovers, a long press shows the
 * tooltip (lib/longPress.ts) and it hides a moment later or at the next touch; a tap still acts.
 * Hints never hang on a touch screen: only keyboard focus opens one (`ignoreNonKeyboardFocus` on the
 * provider, App.vue), so focus a closing sheet hands back to its trigger does not, and any touch
 * closes a hint that is open.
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
// A finger has no "leave": any touch puts an open hint away, however it opened.
useEventListener(document, "pointerdown", (e: PointerEvent) => {
  if (timer || (e.pointerType !== "mouse" && root.open.value)) hide()
}, { passive: true })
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
