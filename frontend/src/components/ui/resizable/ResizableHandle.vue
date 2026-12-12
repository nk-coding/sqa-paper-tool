<script setup lang="ts">
import type { SplitterResizeHandleEmits, SplitterResizeHandleProps } from "reka-ui"
import type { HTMLAttributes } from "vue"
import { reactiveOmit } from "@vueuse/core"
import { SplitterResizeHandle, useForwardPropsEmits } from "reka-ui"
import { cn } from "@/lib/utils"

const props = defineProps<SplitterResizeHandleProps & { class?: HTMLAttributes["class"], withHandle?: boolean, gap?: boolean }>()
const emits = defineEmits<SplitterResizeHandleEmits>()

const delegatedProps = reactiveOmit(props, "class", "withHandle", "gap")

/**
 * `gap`: the handle IS the groove between two sheets (or two parts of one sheet), like VS Code's
 * sash: 4 px (the rail's gaps), nothing visible at rest; under the pointer (after 150 ms) and
 * while dragging the whole groove lights up in the focus blue. The light spans the sheets only:
 * a handle that is taller than them (the workbench's columns start with the top bar) sets
 * `--sash-top` / `--sash-bottom` to clip it. The hit target stays 8 px wide (the base `after:`).
 */
const GAP = [
  "z-10 w-1 bg-transparent data-[state=hover]:bg-transparent data-[state=drag]:bg-transparent focus-visible:ring-0 focus-visible:ring-offset-0",
  "before:absolute before:inset-x-0 before:top-(--sash-top,0px) before:bottom-(--sash-bottom,0px) before:transition-colors before:duration-75",
  "data-[state=hover]:before:bg-accent-blue data-[state=hover]:before:delay-150",
  "data-[state=drag]:before:bg-accent-blue data-[state=drag]:before:delay-0 focus-visible:before:bg-accent-blue",
  "data-[orientation=vertical]:h-1 data-[orientation=vertical]:before:inset-0",
].join(" ")
const forwarded = useForwardPropsEmits(delegatedProps, emits)
</script>

<template>
  <SplitterResizeHandle
    data-slot="resizable-handle"
    v-bind="forwarded"
    :class="cn('group bg-border focus-visible:ring-ring transition-colors data-[state=hover]:bg-ring/40 data-[state=drag]:bg-ring relative flex w-px items-center justify-center after:absolute after:inset-y-0 after:left-1/2 after:w-2 after:-translate-x-1/2 focus-visible:ring-1 focus-visible:ring-offset-1 focus-visible:outline-hidden data-[orientation=vertical]:h-px data-[orientation=vertical]:w-full data-[orientation=vertical]:after:left-0 data-[orientation=vertical]:after:h-2 data-[orientation=vertical]:after:w-full data-[orientation=vertical]:after:-translate-y-1/2 data-[orientation=vertical]:after:translate-x-0 [&[data-orientation=vertical]>div]:rotate-90', props.gap && GAP, props.class)"
  >
    <template v-if="props.withHandle">
      <!-- Grab cue: a slim capsule, visible AT REST and stronger under the
           pointer.

           It used to fade in on hover only. That reads well on a page whose
           divider you can already see — but inside the workbench the handle
           itself is transparent (the groove of desk between two sheets is the
           divider), so at rest there was nothing on screen at all. A column
           dragged shut then leaves a seam nobody can find again: the way to
           pull it back open is there, and invisible. A control you must
           discover by sweeping the pointer across the window is not quieter,
           it is missing. -->
      <div
        class="z-10 h-9 w-[3px] rounded-full bg-foreground/20 transition-colors duration-150
               group-data-[state=hover]:bg-foreground/45 group-data-[state=drag]:bg-foreground/60
               group-focus-visible:bg-foreground/60"
      />
    </template>
  </SplitterResizeHandle>
</template>
