<template>
  <div class="w-full h-full">
    <div v-if="hasData" class="space-y-4">
      <!-- Two charts on one week axis: weekly flows (AC solid, FC hatched) and the closing balance with its threshold -->
      <IntelligenceChart class="h-40 sm:h-48" :config="flowsConfig" :value-format="formatCompact" />
      <IntelligenceChart class="h-40 sm:h-48" :config="balanceConfig" :value-format="formatCompact" hide-legend />

      <!-- Accessible text equivalent for screen readers (canvas is invisible to AT) -->
      <table class="sr-only">
        <caption>13-week cash flow forecast: inflows, outflows, and closing balance by week</caption>
        <thead>
          <tr>
            <th scope="col">Week</th>
            <th scope="col">Inflows</th>
            <th scope="col">Outflows</th>
            <th scope="col">Closing balance</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="week in chartData" :key="week.week_label">
            <th scope="row">{{ week.week_label }}</th>
            <td>{{ formatCurrency(week.inflows?.total ?? null) }}</td>
            <td>{{ formatCurrency(week.outflows?.total ?? null) }}</td>
            <td>
              {{ formatCurrency(week.closing_balance) }}{{ week.below_threshold ? ' (below threshold)' : '' }}
            </td>
          </tr>
        </tbody>
      </table>

      <p class="text-sm text-ink-gray-7">
        Average forecast week:
        <span class="tnum font-medium text-ink-gray-9">{{ formatCompact(avgInflow) }}</span> in,
        <span class="tnum font-medium text-ink-gray-9">{{ formatCompact(avgOutflow) }}</span> out
      </p>
    </div>

    <div v-else class="flex items-center justify-center h-full text-ink-gray-6">
      No forecast data available
    </div>
  </div>
</template>

<script setup lang="ts">
import { formatMoney } from '../../utils/format'
import IntelligenceChart from '../IntelligenceChart.vue'

import { computed } from 'vue'
import { useCurrency } from '../../composables/useCurrency'

interface WeekData {
  week_number: number
  week_label: string
  week_start: string
  is_actual: boolean
  is_forecast: boolean
  is_current: boolean
  opening_balance: number
  inflows: {
    ar_collections: number
    other_receipts: number
    total: number
  }
  outflows: {
    ap_payments: number
    payroll: number
    operating_expenses: number
    taxes: number
    total: number
  }
  net_flow: number
  closing_balance: number
  below_threshold: boolean
}

interface Props {
  data: {
    weeks: WeekData[]
    threshold: number
  } | null
  threshold?: number
}

const props = defineProps<Props>()

const currency = useCurrency('')

const hasData = computed(() => {
  return props.data?.weeks && props.data.weeks.length > 0
})

const chartData = computed(() => {
  return props.data?.weeks || []
})

const threshold = computed(() => {
  return props.threshold || props.data?.threshold || 0
})

const avgInflow = computed(() => {
  const weeks = chartData.value.filter((w) => w.is_forecast)
  if (!weeks.length) return null
  return weeks.reduce((sum, w) => sum + (w.inflows?.total || 0), 0) / weeks.length
})

const avgOutflow = computed(() => {
  const weeks = chartData.value.filter((w) => w.is_forecast)
  if (!weeks.length) return null
  return weeks.reduce((sum, w) => sum + (w.outflows?.total || 0), 0) / weeks.length
})

type Row = Record<string, string | number | null>

/** Keep only the series that have at least one value, so an all-forecast window draws no empty AC series. */
const used = (rows: Row[], names: string[]) => names.filter((n) => rows.some((r) => r[n] != null))

/**
 * Weekly flows: actual weeks are AC, projected weeks FC (the weeks carry is_actual).
 * Inflows and outflows stack in their own sign so AC and FC share one slot per week.
 */
const flowsConfig = computed(() => {
  const rows: Row[] = chartData.value.map((w) => ({
    week: w.week_label,
    'Inflows AC': w.is_actual ? (w.inflows?.total ?? null) : null,
    'Inflows FC': w.is_actual ? null : (w.inflows?.total ?? null),
    'Outflows AC': w.is_actual && w.outflows?.total != null ? -w.outflows.total : null,
    'Outflows FC': !w.is_actual && w.outflows?.total != null ? -w.outflows.total : null,
  }))
  const names = used(rows, ['Inflows AC', 'Inflows FC', 'Outflows AC', 'Outflows FC'])
  return {
    data: rows,
    title: '',
    xAxis: { key: 'week', type: 'category' as const },
    yAxis: { title: `Weekly flow, ${currency.value}` },
    stacked: true,
    series: names.map((name) => ({
      name,
      type: 'bar' as const,
      scenario: name.endsWith('AC') ? ('AC' as const) : ('FC' as const),
      stackName: name.startsWith('Inflows') ? 'inflows' : 'outflows',
    })),
  }
})

/**
 * Closing balance on its own axis (it is a running total, an order of magnitude above the weekly
 * flows). The axis stays unbounded below: a negative projected balance is the signal. The cash
 * threshold is a reference line on the same axis. The FC line starts at the last actual week so
 * the two segments join.
 */
const balanceConfig = computed(() => {
  const weeks = chartData.value
  const rows: Row[] = weeks.map((w, i) => ({
    week: w.week_label,
    'Balance AC': w.is_actual ? w.closing_balance : null,
    'Balance FC': !w.is_actual || (weeks[i + 1] && !weeks[i + 1].is_actual) ? w.closing_balance : null,
  }))
  const thr = threshold.value
  return {
    data: rows,
    title: '',
    xAxis: { key: 'week', type: 'category' as const },
    yAxis: { title: `Closing balance, ${currency.value}` },
    series: used(rows, ['Balance AC', 'Balance FC']).map((name) => ({
      name,
      type: 'line' as const,
      scenario: name.endsWith('AC') ? ('AC' as const) : ('FC' as const),
      showDataPoints: true,
    })),
    reference: thr > 0 ? [{ value: thr, label: 'Threshold' }] : undefined,
  }
})

const formatCompact = (value: number | null | undefined) => formatMoney(value, currency.value, { compact: true })

const formatCurrency = (value: number | null | undefined) => formatMoney(value, currency.value)
</script>
