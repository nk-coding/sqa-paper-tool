<script setup lang="ts">
import type { HTMLAttributes } from "vue"
import { ChevronDown, ChevronUp } from "@lucide/vue"
import { computed } from "vue"
import { useI18n } from "vue-i18n"
import { NumberFieldDecrement, NumberFieldIncrement } from "reka-ui"
import { NumberField, NumberFieldInput } from "@/components/ui/number-field"
import { cn } from "@/lib/utils"

/**
 * The one number box (ported from note's NumberInput), over reka's NumberField. It replaces
 * `<input type="number">` / `<Input type="number">`, which had three faults:
 *
 *  - the wheel changed the value of a focused box while the page scrolled (`disable-wheel-change`;
 *    ↑/↓ still step, PageUp/PageDown step by ten, Home/End jump to min/max);
 *  - the browser drew its spinner only on hover, in its own colours; this stepper is always there;
 *  - `min`/`max` only bounded the arrows; reka clamps a typed value on commit.
 *
 * It looks like `Input` (NumberFieldInput carries the same classes), left-aligned, with the
 * stepper inside the border so the focus ring stays unbroken; a phone (ADR 7) types the number on its
 * keypad, without the stepper (two stacked 14 px arrows take no finger). An empty box is `undefined`.
 * `size` matches SelectTrigger's (default h-9, sm h-8, xs h-7); `class` sizes the outer box
 * (width), every other attribute (`id`, `aria-label`, `name`) goes on the input.
 */
defineOptions({ inheritAttrs: false })

const props = withDefaults(defineProps<{
  modelValue?: number
  min?: number
  max?: number
  step?: number
  disabled?: boolean
  placeholder?: string
  size?: "default" | "sm" | "xs"
  class?: HTMLAttributes["class"]
}>(), { modelValue: undefined, min: undefined, max: undefined, step: 1, placeholder: undefined, size: "default", class: "" })

const emit = defineEmits<{ "update:modelValue": [value: number | undefined] }>()
const { t } = useI18n()

/**
 * `null` for an empty box: reka decides once, at setup, whether the field is controlled
 * (`passive: modelValue === undefined`), so a box that starts empty would stop following the prop.
 */
const value = computed(() => props.modelValue ?? null)

const SIZE = {
  default: "h-9",
  sm: "h-8 text-xs md:text-xs",
  xs: "h-7 text-xs md:text-xs",
} as const

/** The stepper column: reka's bare buttons (out of the tab order; the keys live on the input). */
const STEPPER = "flex flex-1 items-center justify-center text-muted-foreground transition-colors hover:text-foreground disabled:pointer-events-none disabled:opacity-30"
</script>

<template>
  <NumberField
    :model-value="value"
    :min="min"
    :max="max"
    :step="step"
    :disabled="disabled"
    disable-wheel-change
    :class="cn('relative w-full min-w-0 gap-0', props.class)"
    @update:model-value="emit('update:modelValue', $event ?? undefined)"
  >
    <NumberFieldInput v-bind="$attrs" :placeholder="placeholder" :class="cn('pr-8 pl-3 text-left phone:pr-3', SIZE[size])" />
    <div v-if="!disabled" class="absolute inset-y-px right-px flex w-7 flex-col overflow-hidden rounded-r-md phone:hidden">
      <NumberFieldIncrement :class="STEPPER" :aria-label="t('shell.common.increase')"><ChevronUp class="size-3" /></NumberFieldIncrement>
      <NumberFieldDecrement :class="STEPPER" :aria-label="t('shell.common.decrease')"><ChevronDown class="size-3" /></NumberFieldDecrement>
    </div>
  </NumberField>
</template>
