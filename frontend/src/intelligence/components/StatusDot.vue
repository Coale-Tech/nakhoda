<!--
  The one status mark for rows, lists and banners: a small dot plus a word.

  Status colour lives on the dot alone. The word stays ink, so it never depends
  on a text-colour token and is never the only carrier of the status: colour is
  the dot, meaning is the word. This replaces the per-row severity pills (a
  "Critical" chip repeated down a table) with something that scans as a column
  of dots and reads as plain text.

  `dotOnly` keeps the word for assistive tech (sr-only) and drops it visually,
  for rows whose own text already says what is wrong (AttentionList).

  `readiness` swaps the risk vocabulary (Critical / High / Medium / Low) for the
  readiness one (Off target / Below target / On target) for figures where higher
  is better, so a 100% coverage score never reads "Low".

  Keep this comment outside <template> (see TabBrief.vue).
-->
<template>
  <span class="inline-flex items-center gap-1.5 text-ink-gray-8">
    <span class="size-2 shrink-0 rounded-full" :class="severityFill(severity)" aria-hidden="true" />
    <span :class="dotOnly ? 'sr-only' : ''">{{ text }}</span>
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { readinessLabel, severityBadge, severityFill, type Severity } from '../utils/status'

const props = defineProps<{
  severity?: Severity | string | null
  /** Overrides the default word for the severity. */
  label?: string
  dotOnly?: boolean
  readiness?: boolean
}>()

const text = computed(
  () => props.label ?? (props.readiness ? readinessLabel(props.severity) : severityBadge(props.severity).label),
)
</script>
