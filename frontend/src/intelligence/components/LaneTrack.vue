<!--
  One reconciliation lane: how much of a stream is matched, how much is
  awaiting action, and how much is a live discrepancy.

  The reason this is a component and not three divs at the call site is the
  `total === 0` branch. A stacked bar computed as `matched / total` renders
  an empty track at 0/0, and an empty track next to the word "matched" reads
  as "nothing is wrong". On a reconciliation surface the difference between
  "every row matched" and "there are no rows" is the difference between a
  clean period and an unfiled one. Every caller got this wrong at least once,
  so the honest branch lives here where it cannot be forgotten.

  Segment order is fixed matched -> pending -> issue, worst last, so the eye
  lands on the unresolved tail without needing the colour to carry it.

  The bar is thin because a lane is a share, not an absolute amount; each segment's name and count
  sit in a row directly under it, and the right-hand tick marks 100% of the stream.
-->
<template>
  <div class="min-w-0">
    <div class="flex items-baseline justify-between gap-3">
      <span class="min-w-0 truncate text-sm font-medium text-ink-gray-8">{{ label }}</span>
      <span v-if="hasRows" class="tnum shrink-0 text-sm font-semibold text-ink-gray-9">
        {{ formatPercent(matchedPct) }} matched
      </span>
      <span v-else-if="!measured" class="shrink-0 text-sm text-ink-gray-7">{{ NO_VALUE }}</span>
      <span v-else class="shrink-0 text-sm text-ink-gray-5">No rows</span>
    </div>

    <!--
      With no rows there is nothing to apportion, so the track stays flat and
      empty rather than being filled by a division that has no denominator.
    -->
    <!-- A lane is a share of its stream (relative), so the bar is thin; counts read in the row under it (IBCS UN 3.1). -->
    <div class="relative mt-2">
      <div class="flex h-2 w-full overflow-hidden bg-surface-gray-2" role="img" :aria-label="aria">
        <template v-if="hasRows">
          <div v-for="seg in segments" :key="seg.key" class="h-full" :class="severityFill(seg.severity)" :style="{ width: `${seg.pct}%` }" />
        </template>
      </div>
      <!-- The 100% reference: the track's full width is every row of the stream. -->
      <span v-if="hasRows" class="absolute -inset-y-1 right-0 w-px bg-ink-gray-9" aria-hidden="true" />
    </div>
    <div v-if="hasRows" class="mt-1.5 flex w-full text-sm font-medium text-ink-gray-8" aria-hidden="true">
      <span v-for="seg in segments" :key="seg.key" class="min-w-0 overflow-hidden whitespace-nowrap" :style="{ width: `${seg.pct}%` }">{{ seg.text }}</span>
    </div>
    <p v-if="hasRows" class="mt-1 text-right text-sm text-ink-gray-6">100% = {{ formatCount(total) }}</p>

    <p v-if="note" class="mt-1.5 text-sm text-ink-gray-5">{{ note }}</p>

    <dl v-if="hasRows" class="mt-2 flex flex-wrap gap-x-4 gap-y-1">
      <div v-for="seg in legend" :key="seg.key" class="flex items-center gap-1.5">
        <span
          class="h-2 w-2 shrink-0 rounded-full"
          :class="severityFill(seg.severity)"
          aria-hidden="true"
        />
        <dt class="text-sm text-ink-gray-6">{{ seg.label }}</dt>
        <dd class="tnum text-sm font-medium text-ink-gray-8">{{ formatCount(seg.count) }}</dd>
      </div>
    </dl>
  </div>
</template>

<script setup lang="ts">
defineOptions({ name: 'LaneTrack' })

import { computed } from 'vue'
import { formatCount, formatPercent, NO_VALUE } from '../utils/format'
import { severityFill, type Severity } from '../utils/status'

const props = withDefaults(
  defineProps<{
    label: string
    matched?: number
    pending?: number
    issue?: number
    /**
     * Denominator. Defaults to the three counts summed, which is right when
     * they partition the stream. Pass it explicitly when the stream has rows
     * in none of the three states, so the unclassified remainder shows as
     * unfilled track instead of inflating the matched percentage.
     */
    total?: number
    note?: string
  }>(),
  { pending: 0, issue: 0 },
)

const counts = computed(() => ({
  matched: safe(props.matched),
  pending: safe(props.pending),
  issue: safe(props.issue),
}))

const total = computed(() => {
  const explicit = props.total
  if (Number.isFinite(explicit)) return Math.max(0, explicit as number)
  const c = counts.value
  return c.matched + c.pending + c.issue
})

const hasRows = computed(() => total.value > 0)

/** A lane whose counts and total are all absent was not measured; that is not the same as a stream with no rows. */
const measured = computed(() => [props.matched, props.pending, props.issue, props.total].some((v) => Number.isFinite(v)))

const matchedPct = computed(() => (hasRows.value ? (counts.value.matched / total.value) * 100 : 0))

/** `low` reads as resolved, `medium` as awaiting action, `critical` as a live gap. */
const legend = computed(() => [
  { key: 'matched', label: 'Matched', count: counts.value.matched, severity: 'low' as Severity },
  { key: 'pending', label: 'Pending', count: counts.value.pending, severity: 'medium' as Severity },
  { key: 'issue', label: 'Issue', count: counts.value.issue, severity: 'critical' as Severity },
])

/** Wide enough for its name and count: both; a middling slice: the count; a sliver: nothing (the legend has it). */
const segments = computed(() =>
  legend.value
    .filter((seg) => seg.count > 0)
    .map((seg) => {
      const pct = (seg.count / total.value) * 100
      const text = pct >= 22 ? `${seg.label} ${formatCount(seg.count)}` : pct >= 8 ? formatCount(seg.count) : ''
      return { ...seg, pct, text }
    }),
)

const aria = computed(() => {
  if (!hasRows.value) return `${props.label}: ${measured.value ? 'no rows to reconcile' : 'not measured'}`
  const c = counts.value
  return (
    `${props.label}: ${formatPercent(matchedPct.value)} matched ` +
    `(${c.matched} matched, ${c.pending} pending, ${c.issue} issue of ${total.value})`
  )
})

function safe(value: number | undefined): number {
  return Number.isFinite(value) ? Math.max(0, value as number) : 0
}
</script>
