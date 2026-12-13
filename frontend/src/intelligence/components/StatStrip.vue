<!--
  Inline stat strip: one row of labelled figures. Replaces a grid of identical
  KPI cards. Money is always compact (`mKES 316.9`, max three integer digits);
  the exact figure is the tooltip and what assistive tech reads. A missing
  figure is a dash, never a confident zero.

  The figure is the largest thing in the cell (20px at most, the text-2xl size) and the label the
  smallest. A figure that carries a comparison shows it directly under the
  number: `delta` is a percentage change printed as coloured text, never
  a chip (`↑ 5.2% vs prior year`; the arrow carries direction, colour carries good or bad),
  and `target` is the benchmark the figure is judged against. A bare number
  cannot be judged, so the overview template only admits items that have one or
  the other, or are `muted` (a small-sample figure shown without a verdict).

  Keep this comment outside <template> (see TabBrief.vue).
-->
<template>
  <dl
    class="grid min-w-0 grid-cols-2 gap-4"
    :class="items.length === 6 ? 'sm:grid-cols-3 wide:grid-cols-6' : items.length === 5 ? 'sm:grid-cols-3 lg:grid-cols-5' : items.length === 3 ? 'sm:grid-cols-3' : items.length === 2 ? 'sm:grid-cols-2' : 'sm:grid-cols-4'"
  >
    <div v-for="item in items" :key="item.label" class="flex min-w-0 flex-col gap-2 rounded-lg border border-outline-gray-1 bg-card p-4">
      <dt class="flex items-start justify-between gap-2 text-sm font-medium text-ink-gray-7" :class="items.length === 6 ? 'min-h-10' : ''">
        <span>{{ item.label }}<span v-if="item.tone" class="sr-only"> ({{ TONE_TEXT[item.tone] }})</span></span>
        <span v-if="item.tone" class="mt-1.5 size-2 shrink-0 rounded-full" :class="DOT[item.tone]" aria-hidden="true" />
      </dt>
      <dd class="fit-box tnum leading-tight" :class="item.muted ? 'text-ink-gray-6' : 'text-ink-gray-9'" :title="exact(item)">
        <span class="fit-text" :style="{ fontSize: figureSize(display(item)) }" aria-hidden="true">{{ display(item) }}</span>
        <span class="sr-only">{{ exact(item) }}</span>
      </dd>
      <dd v-if="hasDelta(item) || item.target != null || (!hasFigure(item) && basisText(item))" class="flex min-w-0 flex-wrap items-baseline gap-x-2 text-sm">
        <span
          v-if="hasDelta(item)"
          class="tnum shrink-0 font-medium"
          :class="item.neutral ? 'text-accent-strong' : deltaInk(item.delta, { higherIsBetter: item.higherIsBetter ?? true })"
          :title="item.deltaBasis ? item.deltaLabel : undefined"
        >{{ fmtChange(item.delta, { unit: item.deltaUnit }) }}</span>
        <span v-if="(hasDelta(item) || !hasFigure(item)) && basisText(item)" class="min-w-0 text-ink-gray-6">{{ basisText(item) }}</span>
        <span v-if="item.target != null" class="tnum min-w-0 text-ink-gray-6" title="Target">Target {{ target(item) }}</span>
      </dd>
      <dd v-if="item.sublabel" class="break-words text-sm text-ink-gray-6">{{ item.sublabel }}</dd>
    </div>
  </dl>
</template>

<script setup lang="ts">
import { DELTA_BASIS_TEXT, NO_VALUE, fmtChange, fmtMoney, fmtPct } from '../utils/format'
import { hasFigure } from '../utils/statItem'
import { deltaInk } from '../utils/status'

export interface StatItem {
  label: string
  amount?: number | null
  percent?: number | null
  value?: string | number | null
  unit?: string
  sublabel?: string
  tone?: 'neg' | 'warn' | 'pos'
  /** Signed change against the comparison basis, in `deltaUnit` (percent by default). `null` means nothing to compare. */
  delta?: number | null
  /** Scenario the change is against, printed as `vs prior year`. Replaces `deltaLabel` on screen; the label stays as the tooltip. */
  deltaBasis?: 'PY' | 'PL' | 'FC'
  /** Free-text basis, e.g. "vs prior 12 months". Shown only when no `deltaBasis` is given. */
  deltaLabel?: string
  /** Unit of `delta`: `'%'` (default) or `'pp'` for percentage points. */
  deltaUnit?: '%' | 'pp'
  /** False for metrics where a bigger number is worse (churn, DSO, risk). */
  higherIsBetter?: boolean
  /** Variance with no stated desirability: drawn in the neutral accent instead of green or red. */
  neutral?: boolean
  /** Small-sample figure: grey ink, no verdict, and kept by the overview template without a delta or target. */
  muted?: boolean
  /** Benchmark the figure is judged against. A number is formatted like the figure. */
  target?: number | string | null
}

const props = defineProps<{ items: StatItem[]; currency?: string | null }>()

const DOT = { neg: 'bg-neg-fill', warn: 'bg-warn-fill', pos: 'bg-pos-fill' } as const
const TONE_TEXT = { neg: 'needs attention', warn: 'watch', pos: 'healthy' } as const

function render(item: StatItem, compact: boolean): string {
  if ('amount' in item) return fmtMoney(item.amount, props.currency, { compact })
  if ('percent' in item) return fmtPct(item.percent)
  return item.value == null ? NO_VALUE : `${item.value}${item.unit ?? ''}`
}
const exact = (item: StatItem) => render(item, false)
const display = exact // the full figure in the currency's standard format; `figureSize` shrinks it to the cell

// A muted figure is shown without a verdict, so its delta is never drawn.
const hasDelta = (item: StatItem) => !item.muted && Number.isFinite(item.delta)
/** What the change is measured against; also printed under a figure that was not measured, so the dash says what is missing. */
const basisText = (item: StatItem) => (item.deltaBasis ? DELTA_BASIS_TEXT[item.deltaBasis] : item.deltaLabel)

/** Shorter figures grow to the 20px ceiling; a long one shrinks to its cell (about 0.6em per character). */
const figureSize = (text: string) => `clamp(1.125rem, ${(100 / (Math.max(text.length, 4) * 0.6)).toFixed(1)}cqi, 1.25rem)`

function target(item: StatItem): string {
  if ('amount' in item && typeof item.target === 'number') {
    return fmtMoney(item.target, props.currency)
  }
  return String(item.target)
}
</script>
