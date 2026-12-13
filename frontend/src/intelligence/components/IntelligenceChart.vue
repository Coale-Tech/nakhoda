<!--
  One chart entry point for the intelligence dashboards.

  Renders through frappe-ui/charts (BarChart / LineChart / AreaChart)
  from the pre-1.0 `AxisChart` config shape the dashboards already build, so no
  caller changed when frappe-ui moved to flat chart props. `utils/chartConfig.ts`
  holds the translation.

  What this wrapper still owns:
  - reduced motion: frappe-ui animates the entry and never reads
    `prefers-reduced-motion`, so the animation keys go in through `echartOptions`.
  - tooltip money formatting (`valueFormat`), per series.
  - legend: frappe-ui draws its own legend with no prop to drop it. It is hidden when the
    caller asks (`hideLegend`), when line series name themselves at the line end, or when
    this wrapper draws a key with scenario swatches (outline, hatch) instead.
  - print: frappe-ui resizes on a debounced ResizeObserver, which has not fired
    by the time the browser lays out the print page.
  - annotations: `config.annotations` become numbered markers on the plot (IBCS SA 4.5) and an
    ordered list under it; an annotation with `x2` also shades the span from `x` to `x2`.

  The wrapper div is load-bearing. The chart root is `h-full`, so a caller's
  `class="lg:h-64"` on the chart itself would fight it; the wrapper receives the
  caller's height and the chart resolves `h-full` against it. The 300px floor is
  the old chart's minimum height, kept so every chart renders the same size.
-->
<template>
  <div
    class="ic-chart w-full"
    :class="{ 'ic-hide-legend': hideFrappeLegend }"
    role="group"
    :aria-label="label ?? summary"
  >
    <!-- The caller's height lands here, on the plot alone: a key or notes sized into it overflowed onto what follows.
         The chart's `h-full` chain needs a definite height or the plot collapses to 0, so a caller
         that passes no `h-*` class gets 300px (the floor). -->
    <div v-bind="$attrs" class="flex w-full min-h-[300px] flex-col" :class="{ 'h-[300px]': !hasHeight }">
      <component :is="component" ref="chart" v-bind="chartProps" :error="error" class="h-full min-h-[300px] flex-1" />
    </div>
    <!-- The plot is a picture to a screen reader: the same figures, as a table. -->
    <table v-if="table.rows.length" class="sr-only">
      <caption>{{ label ?? summary }}</caption>
      <thead>
        <tr>
          <th v-for="h in table.head" :key="h" scope="col">{{ h }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(row, i) in table.rows" :key="i">
          <th scope="row">{{ row[0] }}</th>
          <td v-for="(cell, j) in row.slice(1)" :key="j">{{ cell }}</td>
        </tr>
      </tbody>
    </table>
    <p v-if="table.total > table.rows.length" class="sr-only">Showing the first {{ table.rows.length }} of {{ table.total }} rows</p>
    <ul v-if="key" class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink-gray-7">
      <li v-for="item in key" :key="item.name" class="flex items-center gap-1.5">
        <span class="inline-block h-2.5 w-4 shrink-0" :style="swatch(item)" aria-hidden="true" />
        {{ item.name }}
      </li>
    </ul>
    <ol v-if="notes.length" class="mt-2 space-y-1 text-sm text-ink-gray-7">
      <li v-for="note in notes" :key="note.n" class="flex items-start gap-1.5">
        <span
          class="mt-px inline-flex size-5 shrink-0 items-center justify-center rounded-full bg-ink-gray-9 text-sm font-semibold tabular-nums text-ink-white"
          aria-hidden="true"
          >{{ note.n }}</span
        >
        <span><span class="sr-only">Note {{ note.n }}: </span>{{ note.text }}</span>
      </li>
    </ol>
  </div>
</template>

<script setup lang="ts">
defineOptions({ inheritAttrs: false })

import { use } from 'echarts/core'
import { MarkAreaComponent, MarkPointComponent } from 'echarts/components'
import { AreaChart, BarChart, DonutChart, LineChart } from 'frappe-ui/charts'
import { computed, onBeforeUnmount, onMounted, ref, useAttrs } from 'vue'
import { usePrefersReducedMotion } from '../composables/usePrefersReducedMotion'
import {
  annotationNotes,
  axisChartProps,
  axisMark,
  donutChartProps,
  seriesKey,
  usesDirectLabels,
  type AxisChartConfig,
  type DonutChartConfig,
  type SeriesKeyItem,
} from '../utils/chartConfig'

// Peak, low, latest and numbered annotations are ECharts mark points (a range is a mark area),
// which frappe-ui does not register.
use([MarkPointComponent, MarkAreaComponent])

const props = defineProps<{
  /** 'axis' for bar/line/area (default), 'donut' for share-of-total. */
  kind?: 'axis' | 'donut'
  config: AxisChartConfig | DonutChartConfig
  /** Drop the chart's own legend (the caller renders an accessible one). */
  hideLegend?: boolean
  /** Accessible name. Defaults to the series names and point count. */
  label?: string
  /**
   * Format for tooltip values. frappe-ui prints the raw number
   * ("-2,535,356.05"), so a money chart passes `formatMoney` to match its axis and tiles.
   * The series name is the second argument, for a chart that mixes units.
   */
  valueFormat?: (value: number, series: string) => string
}>()

const reduceMotion = usePrefersReducedMotion()

const attrs = useAttrs()
const hasHeight = computed(() => /(^|[\s,])([\w-]+:)*h-/.test(String(attrs.class ?? '')))

const marks = { bar: BarChart, line: LineChart, area: AreaChart }

/** Props for the chosen component, or the message to show when the config cannot be drawn. */
const resolved = computed(() => {
  const opts = { valueFormat: props.valueFormat, reduceMotion: reduceMotion.value }
  try {
    if (props.kind === 'donut') {
      return { component: DonutChart, chartProps: donutChartProps(props.config as DonutChartConfig, opts), error: '' }
    }
    const config = props.config as AxisChartConfig
    return { component: marks[axisMark(config.series)], chartProps: axisChartProps(config, opts), error: '' }
  } catch (e: unknown) {
    return {
      component: LineChart,
      chartProps: { data: [] },
      error: e instanceof Error ? e.message : 'Could not render this chart',
    }
  }
})
const component = computed(() => resolved.value.component)
const chartProps = computed(() => resolved.value.chartProps)
const error = computed(() => resolved.value.error)

// The plot is SVG with its own keyboard cursor, but name the group from the config too. The role
// already says "group"; the name leads with what is plotted, not with the word "chart" (IBCS SI 4.2).
const summary = computed(() => {
  const c = props.config as { data?: unknown[]; series?: { name?: string }[] }
  const names = (c.series ?? []).map((s) => s.name).filter(Boolean).join(', ')
  return `${names ? `${names}, ` : ''}${c.data?.length ?? 0} data points`
})

// Cap so a daily series does not become a thousand-row table; the caption says how many are read.
const TABLE_ROWS = 120
const table = computed(() => {
  const cell = (v: unknown, series: string): string => {
    if (v === null || v === undefined || v === '') return '-'
    if (typeof v === 'number') return Number.isFinite(v) ? (props.valueFormat ? props.valueFormat(v, series) : String(v)) : '-'
    return String(v)
  }
  const c = props.config
  const all = c.data ?? []
  const data = all.slice(0, TABLE_ROWS)
  const total = all.length
  if (props.kind === 'donut') {
    const d = c as DonutChartConfig
    return {
      head: [d.categoryColumn, d.valueColumn],
      total,
      rows: data.map((r) => [cell(r[d.categoryColumn], ''), cell(r[d.valueColumn], d.valueColumn)]),
    }
  }
  const a = c as AxisChartConfig
  return {
    head: [a.xAxis.key, ...a.series.map((s) => s.name)],
    total,
    rows: data.map((r) => [cell(r[a.xAxis.key], ''), ...a.series.map((s) => cell(r[s.name], s.name))]),
  }
})

// Swatches for a multi-series chart: a round legend dot cannot show an empty frame or a hatch.
const axis = computed(() => (props.kind === 'donut' ? null : (props.config as AxisChartConfig)))
const key = computed(() => (axis.value ? seriesKey(axis.value) : null))
// Numbered findings: markers are drawn on the plot, the text reads here in the same order.
const notes = computed(() => (axis.value ? annotationNotes(axis.value) : []))
// A line chart names its series at the line end and a keyed chart draws its own swatches.
const hideFrappeLegend = computed(
  () => props.hideLegend || key.value !== null || (axis.value !== null && usesDirectLabels(axis.value)),
)

function swatch(item: SeriesKeyItem): Record<string, string> {
  if (item.mark === 'line') {
    const dash = item.scenario === 'PL' ? 'dashed' : item.scenario === 'FC' ? 'dotted' : 'solid'
    return { height: '0', borderTop: `${item.scenario === 'AC' ? 3 : 2}px ${dash} ${item.color}` }
  }
  if (item.scenario === 'PL' || item.scenario === 'FC') {
    return {
      border: `1px solid ${item.color}`,
      ...(item.scenario === 'FC' && {
        backgroundImage: `repeating-linear-gradient(135deg, ${item.color} 0 1px, transparent 1px 4px)`,
      }),
    }
  }
  return { background: item.color }
}

// The chart component exposes its echarts instance as `chart`.
const chart = ref<{ chart?: { resize: (opts?: object) => void } }>()
function resizeForPrint() {
  chart.value?.chart?.resize({ animation: { duration: 0 } })
}
onMounted(() => {
  window.addEventListener('beforeprint', resizeForPrint)
  window.addEventListener('afterprint', resizeForPrint)
})
onBeforeUnmount(() => {
  window.removeEventListener('beforeprint', resizeForPrint)
  window.removeEventListener('afterprint', resizeForPrint)
})
</script>

<style scoped>
.ic-hide-legend :deep([data-slot='chart-legend']) {
  display: none;
}
</style>
