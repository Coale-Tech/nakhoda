<!--
  The one layout every overview page uses, in one fixed order:

    1. verdict hero        what is the state of this area, in a sentence
    2. KPI strip           4 to 6 figures, each with a comparison
    3. hero chart          the one picture that explains the verdict
    4. exceptions          at most 3 lines; the rest behind "Show all"
    5. drill panels        evidence, two columns of equal height

  The order is not a prop: a page fills slots, it cannot rearrange them. The
  template also enforces three rules in code rather than by convention:

  - a KPI with neither a `delta` nor a `target` is not shown (a bare number
    cannot be judged; `muted` small-sample figures are the one exception),
    unless it has no figure at all: that one prints "-" with its basis, so a
    missing measurement is visible. The strip never exceeds six;
  - exceptions show three rows unless the reader expands them;
  - a `chart` slot is wrapped in a titled panel, so every overview has the same
    chart frame;
  - sources, a footnote and the retrieval date are printed at the bottom
    ("Source: a; b. Retrieved 2026-12-09."): a dashboard names where its
    numbers come from (IBCS SA 4.4, UN 2.5).

  When `empty` is set the page shows its hero and the `empty` slot only.

  Keep this comment outside <template> (see TabBrief.vue).
-->
<template>
  <div class="flex min-w-0 flex-col gap-6">
    <OverviewHero :brief="brief" :as-of="asOf" :max-details="maxDetails">
      <slot name="hero" />
      <template v-if="$slots.figure" #figure><slot name="figure" /></template>
    </OverviewHero>

    <slot v-if="empty" name="empty" />
    <template v-else>
      <StatStrip v-if="shownKpis.length" :items="shownKpis" :currency="currency" />

      <section v-if="$slots.chart" class="flex min-w-0 flex-col gap-4 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader :title="chartTitle ?? ''" :hint="chartHint" :level="3" variant="caption">
          <template v-if="$slots['chart-actions']" #actions><slot name="chart-actions" /></template>
        </SectionHeader>
        <slot name="chart" />
      </section>

      <section v-if="exceptions.length" class="flex min-w-0 flex-col">
        <AttentionList :items="visibleExceptions" :title="exceptionsTitle" :hint="exceptionsHint" :level="3" />
        <ShowAllToggle
          :total="exceptions.length"
          :limit="MAX_EXCEPTIONS"
          :expanded="showAll"
          class="rounded-b-lg"
          @toggle="showAll = !showAll"
        />
      </section>

      <div v-if="$slots.panels" class="grid min-w-0 grid-cols-1 items-stretch gap-6 lg:grid-cols-2 [&>*]:h-full [&>*]:min-w-0">
        <slot name="panels" />
      </div>
    </template>

    <footer v-if="sourceLine || footnote" class="flex flex-col gap-1 text-sm text-ink-gray-7">
      <p v-if="sourceLine" class="tnum">{{ sourceLine }}</p>
      <p v-if="footnote">{{ footnote }}</p>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import AttentionList, { type AttentionItem } from './AttentionList.vue'
import OverviewHero from './OverviewHero.vue'
import SectionHeader from './SectionHeader.vue'
import ShowAllToggle from './ShowAllToggle.vue'
import StatStrip, { type StatItem } from './StatStrip.vue'
import type { Brief } from './TabBrief.vue'
import { formatAsOf } from '../utils/format'
import { hasFigure } from '../utils/statItem'

const MAX_KPIS = 6
const MAX_EXCEPTIONS = 3

const props = withDefaults(
  defineProps<{
    brief?: Brief | null
    asOf?: string
    maxDetails?: number
    kpis?: StatItem[]
    currency?: string | null
    chartTitle?: string
    chartHint?: string
    exceptions?: AttentionItem[]
    exceptionsTitle?: string
    /** The rule behind the exceptions: threshold and unit. */
    exceptionsHint?: string
    /** Where the numbers come from, e.g. `['ERPNext General Ledger', 'Sales Invoice']`. */
    sources?: string[]
    /** Definitions and caveats, one sentence. */
    footnote?: string
    /** Date or timestamp the data was read; printed after the sources. */
    retrieved?: string
    /** Show the hero and the `empty` slot only. */
    empty?: boolean
  }>(),
  { kpis: () => [], exceptions: () => [], maxDetails: 1, exceptionsTitle: 'Exceptions' },
)

const showAll = ref(false)

/** A figure is judged against something or it is not shown; a muted small-sample figure is shown as is.
 * A figure that was not measured is kept and prints "-" with its basis, so the gap is visible; when the strip
 * is full the unmeasured ones give way first. */
const shownKpis = computed(() => {
  const judged = (k: StatItem) => k.muted || Number.isFinite(k.delta) || (k.target !== undefined && k.target !== null && k.target !== '')
  const kept = props.kpis.filter((k) => judged(k) || !hasFigure(k))
  for (let i = kept.length - 1; i >= 0 && kept.length > MAX_KPIS; i--) if (!judged(kept[i])) kept.splice(i, 1)
  return kept.slice(0, MAX_KPIS)
})
const sourceLine = computed(() => {
  const parts: string[] = []
  if (props.sources?.length) parts.push(`Source: ${props.sources.join('; ')}.`)
  const when = formatAsOf(props.retrieved)
  if (when) parts.push(`Retrieved ${when}.`)
  return parts.join(' ')
})
const visibleExceptions = computed(() => (showAll.value ? props.exceptions : props.exceptions.slice(0, MAX_EXCEPTIONS)))
</script>
