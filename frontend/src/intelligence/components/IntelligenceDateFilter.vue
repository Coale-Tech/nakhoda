<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { DatePicker, Select } from 'frappe-ui'
import {
	DEFAULT_DATE_RANGES,
	CUSTOM_RANGE_VALUE,
	isCustomRange,
	encodeCustomRange,
	decodeCustomRange,
	type DateRangeOption,
} from '../utils/dateRangePresets'

const props = withDefaults(
	defineProps<{
		modelValue: string
		options?: DateRangeOption[]
	}>(),
	{ options: () => DEFAULT_DATE_RANGES },
)

const emit = defineEmits<{
	(e: 'update:modelValue', value: string): void
}>()

// Local custom-range editing state, seeded from an already-encoded value.
// Selecting "Custom Range" from the dropdown enters this mode immediately,
// even before both dates are picked -- `modelValue` only updates once the
// range is complete (see the watcher below), so the dropdown's own
// v-model can't be the source of truth for whether the date inputs show.
const initialRange = decodeCustomRange(props.modelValue)
const customMode = ref(isCustomRange(props.modelValue))
const customStart = ref(initialRange?.start ?? '')
const customEnd = ref(initialRange?.end ?? '')

// Resync when a parent changes `modelValue` out from under us -- a filter
// reset back to a preset, or a different custom range set programmatically.
watch(
	() => props.modelValue,
	(value) => {
		const range = decodeCustomRange(value)
		customMode.value = !!range
		if (range) {
			customStart.value = range.start
			customEnd.value = range.end
		}
	},
)

// ISO dates compare lexicographically; an inverted range would otherwise reach
// the server, which silently falls back to the default 12 months.
watch([customStart, customEnd], ([start, end]) => {
	if (customMode.value && start && end && start <= end) {
		emit('update:modelValue', encodeCustomRange({ start, end }))
	}
})

const inverted = computed(() => !!(customStart.value && customEnd.value && customStart.value > customEnd.value))

const selectedValue = computed({
  get: () => (customMode.value ? CUSTOM_RANGE_VALUE : props.modelValue),
  set: (value: string | number | null) => {
    if (value === null) return
    customMode.value = value === CUSTOM_RANGE_VALUE
    if (!customMode.value) emit('update:modelValue', String(value))
  },
})

const selectOptions = computed(() => [
  ...props.options,
  { label: 'Custom range', value: CUSTOM_RANGE_VALUE },
])
</script>

<!--
  Period selector shared by the intelligence dashboards, plus an optional
  explicit "from / to" range (see `customMode` in the script above).

  `shrink-0` is load-bearing: this sits in a flex control cluster beside a title
  and a refresh button, and without it the select was measured collapsing to
  30px wide at 375px, showing none of its selected label. The wrapping div's own
  `flex-wrap` lets the two date pickers drop to a second line rather than force
  horizontal scroll once space runs out. `items-end` aligns the select with the
  pickers' inputs, since the pickers carry a label above the field.
-->
<template>
  <div class="flex flex-wrap items-end gap-2">
    <!-- `side` switches frappe-ui's Select from item-aligned (the menu is laid over the
         trigger, which put the first options above the viewport) to normal popper
         placement below it; reka flips or shifts it to stay on screen. -->
    <Select
      v-model="selectedValue"
      :options="selectOptions"
      size="md"
      side="bottom"
      align="start"
      aria-label="Reporting period"
      class="shrink-0"
    />
    <template v-if="customMode">
      <DatePicker
        v-model="customStart"
        label="From"
        placeholder="Start date"
        size="md"
        :max="customEnd || undefined"
        class="shrink-0"
      />
      <DatePicker
        v-model="customEnd"
        label="To"
        placeholder="End date"
        size="md"
        :min="customStart || undefined"
        class="shrink-0"
      />
      <p v-if="inverted" role="alert" class="w-full text-sm text-ink-red-7">
        End date must be on or after the start date.
      </p>
    </template>
  </div>
</template>
