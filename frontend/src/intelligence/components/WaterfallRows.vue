<!--
  A labelled money bridge: how a headline figure is arrived at, one contributing
  line at a time (IBCS UN 4.4 / CH 3).

  Two modes, one renderer. Every row is a bar between a `from` and a `to` value on
  ONE shared scale that always includes zero, so length carries magnitude and a
  negative amount points left of the zero line instead of losing its sign.

  - Bridge mode: set `total` (the label of a closing total) and/or mark rows
    `kind: 'total'` (an opening or sub total). Totals are anchored bars from zero in
    the dark ink; every other row is a step that floats from the running total
    and is coloured by `direction` (positive = desirable, negative = undesirable,
    neutral = grey). A step's `direction: 'negative'` REDUCES the running total
    whatever the sign of `amount` (a server that sends a credit as a positive
    number still bridges correctly); `positive` adds; `neutral` follows the sign of
    `amount`. The closing total is computed from the steps, so the bridge always
    adds up.
  - In bridge mode each step also prints its sign and the running total after it (`+3.1 = 12.4`),
    and the closing total row is the last of those totals.
  - Plain mode (neither is set, the original use): the rows are independent
    components of an explanation. Each is an anchored bar from zero in the dark
    ink; colour never means good or bad there, because a magnitude is not a variance.

  `scaleMax` keeps its job: two bridges in adjacent panels share one scale.
  `pct` is still honoured as a plain-mode width override, but it breaks the common
  scale (CH 4.1), so do not pass it for new work.

  A `null` amount is a dash and no bar. Drawing a zero-width bar for an
  unmeasured line implies a measured zero.
-->
<template>
  <dl class="space-y-2.5">
    <div v-for="(item, i) in laid" :key="`${item.row.label}-${i}`" class="min-w-0">
      <div class="flex items-baseline justify-between gap-3">
        <dt class="min-w-0 truncate text-sm" :class="item.total ? 'font-medium text-ink-gray-9' : 'text-ink-gray-7'">
          {{ item.row.label }}
        </dt>
        <dd class="tnum shrink-0 text-sm font-semibold" :class="item.delta === null ? 'text-ink-gray-5' : 'text-ink-gray-9'">
          {{ figure(item) }}
          <span
            v-if="bridge && !item.total && item.run !== null && item.from"
            class="ml-2 font-normal text-ink-gray-6"
            title="Running total"
            >= {{ formatMoney(item.run, currency, { compact: true }) }}</span
          >
        </dd>
      </div>
      <!-- Absolute money bars are thick; relative shares are thin (IBCS UN 3.1). -->
      <div
        v-if="bar(item)"
        class="relative mt-1 h-4 w-full bg-surface-gray-2"
        role="img"
        :aria-label="`${item.row.label}: ${formatMoney(item.delta, currency)}`"
      >
        <div class="absolute inset-y-0" :class="fill(item)" :style="bar(item) ?? undefined" />
        <div v-if="zeroAt !== null" class="absolute inset-y-0 w-px bg-ink-gray-9" :style="{ left: `${zeroAt}%` }" />
      </div>
    </div>
    <p v-if="!rows.length" class="text-sm text-ink-gray-5">No breakdown available</p>
  </dl>
</template>

<script setup lang="ts">
defineOptions({ name: 'WaterfallRows' })

import { computed } from 'vue'
import { formatMoney } from '../utils/format'

interface WaterfallRow {
  label: string
  amount: number | null
  /** 0-100. Plain mode only: overrides the derived width and breaks the common scale. */
  pct?: number
  /** Step colour in bridge mode, and the sign it applies. See the header comment. */
  direction?: 'positive' | 'negative' | 'neutral'
  /** `total` anchors the bar at zero (an opening or sub total); a step floats. */
  kind?: 'step' | 'total'
}

interface Laid {
  row: WaterfallRow
  from: number | null
  to: number | null
  /** What the row contributes (steps) or is (totals); `null` when unmeasured. */
  delta: number | null
  /** The running total after this row (bridge mode shows it beside each step); `null` when unmeasured. */
  run: number | null
  total: boolean
}

const props = withDefaults(
  defineProps<{
    rows: WaterfallRow[]
    currency?: string | null
    /**
     * Largest absolute amount to scale bars against, when that scale is not
     * this instance's own. Two bridges sitting side by side each normalise
     * to their own largest row otherwise, so a 50k line renders exactly as
     * long as a 500k line one panel over and length stops carrying magnitude
     * across the pair. Callers rendering a single set leave it unset.
     */
    scaleMax?: number | null
    /** Label of the closing total, appended and computed from the steps. Turns on bridge mode. */
    total?: string | null
  }>(),
  { currency: null, scaleMax: null, total: null },
)

const bridge = computed(() => !!props.total || props.rows.some((r) => r.kind))

const laid = computed<Laid[]>(() => {
  let run = 0
  const out: Laid[] = props.rows.map((row) => {
    const amount = row.amount
    if (typeof amount !== 'number' || !Number.isFinite(amount)) return { row, from: null, to: null, delta: null, run: null, total: false }
    if (!bridge.value || row.kind === 'total') {
      run = amount
      return { row, from: 0, to: amount, delta: amount, run, total: bridge.value }
    }
    const delta = row.direction === 'negative' ? -Math.abs(amount) : row.direction === 'positive' ? Math.abs(amount) : amount
    const from = run
    run += delta
    return { row, from, to: run, delta, run, total: false }
  })
  if (props.total) out.push({ row: { label: props.total, amount: run, kind: 'total' }, from: 0, to: run, delta: run, run, total: true })
  return out
})

/** The scale: always includes zero; a shared `scaleMax` only widens the side that has data. */
const extent = computed(() => {
  const values = laid.value.flatMap((l) => (l.from === null || l.to === null ? [] : [l.from, l.to]))
  let lo = Math.min(0, ...values)
  let hi = Math.max(0, ...values)
  const shared = props.scaleMax
  if (typeof shared === 'number' && Number.isFinite(shared) && shared > 0) {
    if (hi > 0) hi = Math.max(hi, shared)
    if (lo < 0) lo = Math.min(lo, -shared)
  }
  return { lo, span: hi - lo }
})

/** Where the zero line sits, in percent, when anything runs below it. */
const zeroAt = computed(() => (extent.value.lo < 0 && extent.value.span > 0 ? (-extent.value.lo / extent.value.span) * 100 : null))

/** `null` means "draw no bar at all", which is distinct from a 0% bar. */
function bar(item: Laid): { left: string; width: string } | null {
  const { lo, span } = extent.value
  if (item.from === null || item.to === null) return null
  if (!bridge.value && Number.isFinite(item.row.pct)) {
    return { left: '0%', width: `${Math.min(100, Math.max(0, item.row.pct as number))}%` }
  }
  if (span === 0) return null
  const width = (Math.abs(item.to - item.from) / span) * 100
  return { left: `${((Math.min(item.from, item.to) - lo) / span) * 100}%`, width: `${width > 0 ? Math.max(width, 0.5) : 0}%` }
}

/** A step prints `+` when it adds; a negative keeps formatMoney's own sign so it reads like the running total beside it. */
function figure(item: Laid): string {
  const text = formatMoney(item.delta, props.currency, { compact: true })
  return item.delta !== null && item.delta > 0 && bridge.value && !item.total ? `+${text}` : text
}

/** Variance colours on steps only; a total, or a plain magnitude, is the dark neutral ink. */
function fill(item: Laid): string {
  if (!bridge.value || item.total) return 'bg-ink-gray-9'
  if (item.row.direction === 'positive') return 'bg-pos-fill'
  if (item.row.direction === 'negative') return 'bg-neg-fill'
  return 'bg-muted-fill'
}
</script>
