<!--
  Cash Forecasting: Projected Cash Position: no drill-down.
  
  The forecast figure is a model output (regression, trend extrapolation, or
  explicit projection), not historical GL data. Drilling to accounts would
  not explain the forecast logic.
-->
<template>
  <div class="space-y-6">
    <div v-if="!data" class="grid grid-cols-1 md:grid-cols-4 gap-4">
      <KpiCard v-for="i in 4" :key="i" label="..." value="" :loading="true" />
    </div>

    <template v-else>
      <p v-if="staleNote" role="status" class="text-sm font-medium text-neg">{{ staleNote }}</p>
      <StatStrip :items="stripItems" :currency="currency" />

      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Projected cash balance over the next 90 days, by scenario" :hint="`Weekly balance in ${currency}; FC`" :level="2" />
        <div v-if="data.base_forecast?.length" class="mt-4">
          <CashForecastChart
            :base="chartForecasts.base"
            :optimistic="chartForecasts.optimistic"
            :pessimistic="chartForecasts.pessimistic"
            :currency="currency"
          />
        </div>
        <div v-else class="h-80 flex items-center justify-center text-ink-gray-6">
          Insufficient data for forecasting
        </div>
      </div>

      <!-- One row per scenario: the three used to be three cards repeating the same two labels. -->
      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Scenarios" hint="Optimistic and pessimistic move the base net daily flow by 20%" :level="2" />
        <ScrollX class="mt-4" label="Forecast scenarios">
          <table class="w-full min-w-[30rem] text-sm">
            <thead>
              <tr class="border-b border-outline-gray-1 text-left text-ink-gray-7">
                <th scope="col" class="py-2 pr-4 font-medium">Scenario</th>
                <th scope="col" class="px-4 py-2 text-right font-medium">End position</th>
                <th scope="col" class="px-4 py-2 text-right font-medium">Cash runway</th>
                <th scope="col" class="py-2 pl-4 font-medium">Assumption</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-outline-gray-1">
              <tr v-for="row in scenarioRows" :key="row.name">
                <th scope="row" class="py-3 pr-4 text-left font-medium text-ink-gray-9">{{ row.name }}</th>
                <td class="tnum px-4 py-3 text-right font-medium text-ink-gray-9">{{ formatCurrency(row.end) }}</td>
                <td class="tnum px-4 py-3 text-right font-medium" :class="row.warn ? 'text-neg' : 'text-ink-gray-9'">{{ runwayLabel(row.runway) }}</td>
                <td class="py-3 pl-4 text-ink-gray-7">{{ row.note }}</td>
              </tr>
            </tbody>
          </table>
        </ScrollX>
      </div>

      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Projected cash balance by week and scenario" :hint="`Closing balance in ${currency}, compact`" :level="2" />
        <!-- Weeks down the side: thirteen week columns ran off the card and hid the last six. -->
        <List
          v-if="data.weekly_summary?.length"
          :columns="['6rem', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)']"
          class="list-row-px-3 mt-4 w-full"
          aria-label="Weekly cash summary by scenario"
        >
          <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
            <ListHeaderCell>Week</ListHeaderCell>
            <ListHeaderCell class="justify-end">Base</ListHeaderCell>
            <ListHeaderCell class="justify-end">Optimistic</ListHeaderCell>
            <ListHeaderCell class="justify-end">Pessimistic</ListHeaderCell>
          </ListHeader>
          <ListRow v-for="week in data.weekly_summary" :key="week.week" class="min-h-9 py-1">
            <ListCell class="text-sm text-ink-gray-8">W{{ week.week }}</ListCell>
            <ListCell class="justify-end text-sm font-medium tabular-nums text-ink-gray-9">{{ formatCompact(week.base_balance) }}</ListCell>
            <ListCell class="justify-end text-sm tabular-nums text-ink-gray-9">{{ formatCompact(week.optimistic_balance) }}</ListCell>
            <ListCell class="justify-end text-sm tabular-nums text-ink-gray-9">{{ formatCompact(week.pessimistic_balance) }}</ListCell>
          </ListRow>
        </List>
        <div v-else class="text-center py-8 text-ink-gray-7">
          No weekly summary available
        </div>
      </div>

      <TabSource
        :sources="['Bank and cash accounts (ERPNext General Ledger)', 'Sales Invoice', 'Purchase Invoice']"
        footnote="FC: projection from the historical average daily flow and open receivables and payables."
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { List, ListCell, ListHeader, ListHeaderCell, ListRow } from 'frappe-ui/list'
import { NO_VALUE, fmtDays, formatCount, formatMoney } from '../../utils/format'
import { computed } from 'vue'
import { useCurrency } from '../../composables/useCurrency'
import CashForecastChart from '../charts/CashForecastChart.vue'
import ScrollX from '../financial/ScrollX.vue'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import KpiCard from '../KpiCard.vue'
import SectionHeader from '../SectionHeader.vue'
import TabSource from '../financial/TabSource.vue'
import { CashForecastData } from './types'
import { staleForecastNote } from './forecastStale'

/** Row shape consumed by CashForecastChart; matches the chart's internal ForecastPoint exactly. */
interface ForecastPoint {
  date: string
  day: number
  balance: number
}

interface Props {
  data: CashForecastData | null
}

const props = defineProps<Props>()

// base/optimistic/pessimistic_forecast are unknown[] in the shared type; the shell never reads
// row fields. CashForecastChart needs ForecastPoint[]. Narrow once here at the chart boundary.
const chartForecasts = computed(() => ({
  base: (props.data?.base_forecast ?? []) as unknown as ForecastPoint[],
  optimistic: (props.data?.optimistic_forecast ?? []) as unknown as ForecastPoint[],
  pessimistic: (props.data?.pessimistic_forecast ?? []) as unknown as ForecastPoint[],
}))

// Reactive: `base_currency` arrives with the API response, after setup.
const currency = useCurrency('')

const formatCurrency = (value: number | null | undefined) => formatMoney(value, currency.value, { compact: true })

const formatCompact = (value: number | null | undefined) => formatCount(value, { compact: true })


const stripItems = computed<StatItem[]>(() => {
  const d = props.data
  return [
    { label: 'Current liquid cash', amount: d?.current_cash, sublabel: currentCashBasis.value },
    { label: 'Expected receivable inflows', amount: d?.expected_ar_inflows },
    { label: 'Expected payable outflows', amount: d?.expected_ap_outflows },
    {
      label: 'Net expected',
      amount: d?.net_expected,
      sublabel: 'Receivable inflows less payable outflows',
    },
  ]
})

const scenarioRows = computed(() => {
  const d = props.data
  return [
    { name: 'Optimistic', end: d?.end_of_period?.optimistic, runway: d?.optimistic_runway_days, warn: false, note: 'Net daily flow 20% better than base' },
    {
      name: 'Base case',
      end: d?.end_of_period?.base,
      runway: d?.base_runway_days,
      warn: false,
      note: `Historical averages and receivables and payables${d?.avg_daily_flow != null ? `; average daily flow ${formatCurrency(d.avg_daily_flow)}` : ''}`,
    },
    { name: 'Pessimistic', end: d?.end_of_period?.pessimistic, runway: d?.pessimistic_runway_days, warn: d?.pessimistic_runway_days != null && d.pessimistic_runway_days < 30, note: 'Net daily flow 20% worse than base' },
  ]
})

// null = the balance stays positive for the whole 90-day forecast; 0 = already at or below zero.
const runwayLabel = (days: number | null | undefined) => {
  if (days === null || days === undefined) return '90 days or more'
  return days === 0 ? 'Already at or below zero' : fmtDays(days)
}

// The Overview's Cash figure includes fixed deposits; this one does not, so say which it is.
const currentCashBasis = computed(
  () => `${props.data?.current_cash_basis ?? 'Bank and cash book, fixed deposits excluded'}. Post-dated cheques included.`,
)

const staleNote = computed(() => staleForecastNote(props.data?.base_forecast as { date?: string }[] | undefined, new Date().toLocaleDateString('en-CA')))
</script>
