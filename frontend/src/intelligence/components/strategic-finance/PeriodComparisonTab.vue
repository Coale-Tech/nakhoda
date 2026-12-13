<!--
  Period Comparison: No drill-down.
  
  Every figure on this tab is period-over-period delta (change between two
  periods) rather than a snapshot of one period. A drill-down to a single
  account row list would belong to neither period and would not explain the
  change being measured.
-->
<template>
  <div class="space-y-6">

    <!-- Period Selector: frappe-ui Tabs replaces hand-rolled button group -->
    <Tabs v-model="selectedPeriodIndex" :tabs="periodTabs" />

    <!-- Partial period: the current month/quarter is still open, so changes are withheld -->
    <div v-if="currentPeriodData?.is_partial" class="flex items-center gap-2 text-sm text-ink-gray-7">
      <Badge label="Partial period" variant="subtle" theme="gray" size="sm" />
      <span>{{ currentPeriodData.current_label }} {{ currentPeriodData.current_revenue != null || currentPeriodData.current_expenses != null ? 'is still in progress' : 'has no postings yet' }}; changes vs {{ currentPeriodData.prior_label }} are not shown.</span>
    </div>

    <StatStrip v-if="data" :items="kpiStrip" :currency="currencyVal" />
    <SkeletonBlock v-else class="h-20 w-full rounded-lg" />

    <div v-if="data" class="grid grid-cols-1 gap-6" :class="{ 'lg:grid-cols-2': hasChange }">
      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader
          variant="caption"
          title="Revenue, expenses and net profit, current and prior period"
          :hint="`${currencyVal}; current period (AC) against ${priorName}`"
          :level="2"
        />
        <IntelligenceChart class="mt-4 h-72" :config="levelChartConfig" :value-format="(v) => formatMoney(v, currencyVal, { compact: true })" />
      </div>
      <div v-if="hasChange" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader
          variant="caption"
          :title="`Change in revenue, expenses and net profit against ${priorName}`"
          hint="%; a rise in expenses is not judged good or bad here"
          :level="2"
        />
        <IntelligenceChart class="mt-4 h-72" hide-legend :config="changeChartConfig" :value-format="(v) => fmtSigned(v)" />
      </div>
    </div>

    <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <SectionHeader variant="caption" :title="`Detailed ${selectedPeriodLabel} comparison`" :hint="currencyVal" :level="2" />
      <div class="overflow-x-auto mt-4">
        <List
          :columns="['minmax(0,1.5fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', '7rem']"
          class="list-row-px-3 w-full min-w-[40rem]"
          aria-label="Period comparison by metric"
        >
          <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
            <ListHeaderCell>Metric</ListHeaderCell>
            <ListHeaderCell class="justify-end">Current period (AC)</ListHeaderCell>
            <ListHeaderCell class="justify-end">{{ priorHead }}</ListHeaderCell>
            <ListHeaderCell class="justify-end">{{ deltaHead }}</ListHeaderCell>
            <ListHeaderCell class="justify-end">{{ deltaHead }} %</ListHeaderCell>
          </ListHeader>
          <ListRows :items="comparisonItems" row-key="label">
            <template #default="{ item, value }">
              <ListRow :value="value" class="min-h-10 py-1.5">
                <ListCell class="text-sm font-medium text-ink-gray-9">{{ item.label }}</ListCell>
                <ListCell class="justify-end text-sm tabular-nums text-ink-gray-9">
                  {{ formatCurrency(item.current) }}
                </ListCell>
                <ListCell class="justify-end text-sm tabular-nums text-ink-gray-7">
                  {{ formatCurrency(item.previous) }}
                </ListCell>
                <ListCell
                  class="justify-end text-sm font-medium tabular-nums"
                  :class="item.change == null ? 'text-ink-gray-7' : deltaInk(item.change, { higherIsBetter: !item.invertColors })"
                >
                  {{ signedMoney(item.change) }}
                </ListCell>
                <ListCell class="justify-end text-sm tabular-nums">
                  <span v-if="item.percentChange === null" class="text-ink-gray-7">{{ NO_VALUE }}</span>
                  <span v-else :class="deltaInk(item.percentChange, { higherIsBetter: !item.invertColors })">
                    {{ fmtSigned(item.percentChange) }}
                  </span>
                </ListCell>
              </ListRow>
            </template>
          </ListRows>
        </List>
      </div>
    </div>

    <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <SectionHeader variant="caption" title="Change in revenue, expenses and net income by comparison" hint="%; month and quarter against the period before, year over year against the same span a year earlier" :level="2" />
      <div v-if="summaryRows.length" class="overflow-x-auto mt-4">
        <List
          :columns="['minmax(0,1.5fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)']"
          class="list-row-px-3 w-full min-w-[34rem]"
          aria-label="Period comparison summary"
        >
          <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
            <ListHeaderCell>Comparison</ListHeaderCell>
            <ListHeaderCell class="justify-end">Revenue, %</ListHeaderCell>
            <ListHeaderCell class="justify-end">Expenses, %</ListHeaderCell>
            <ListHeaderCell class="justify-end">Net income, %</ListHeaderCell>
          </ListHeader>
          <ListRows :items="summaryRows" :row-key="(_, index) => index">
            <template #default="{ item, value }">
              <ListRow :value="value" class="min-h-10 py-1.5">
                <ListCell class="text-sm font-medium text-ink-gray-9">{{ item.comparison }}</ListCell>
                <ListCell class="justify-end text-sm tabular-nums">
                  <span :class="deltaInk(item.revenue_change)">
                    {{ fmtSigned(item.revenue_change) }}
                  </span>
                </ListCell>
                <ListCell class="justify-end text-sm tabular-nums">
                  <!-- Expenses: lower is better (higherIsBetter: false) -->
                  <span :class="deltaInk(item.expense_change, { higherIsBetter: false })">
                    {{ fmtSigned(item.expense_change) }}
                  </span>
                </ListCell>
                <ListCell class="justify-end text-sm tabular-nums">
                  <span :class="deltaInk(item.net_income_change)">
                    {{ fmtSigned(item.net_income_change) }}
                  </span>
                </ListCell>
              </ListRow>
            </template>
          </ListRows>
        </List>
      </div>
      <div v-else class="text-center py-8 text-ink-gray-7 mt-4">
        No comparison data available
      </div>
    </div>

    <div
      v-if="currentPeriodData?.insights?.length"
      class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6"
    >
      <SectionHeader variant="caption" title="Key insights" :level="2" />
      <div class="mt-4 divide-y divide-outline-gray-1">
        <div
          v-for="(insight, index) in currentPeriodData.insights"
          :key="index"
          class="py-3"
        >
          <div class="flex items-start gap-3">
            <component :is="getInsightIcon(insight.type)" class="h-5 w-5 text-ink-gray-5 flex-shrink-0 mt-0.5" />
            <div class="flex items-start gap-2">
              <Badge v-bind="insightBadge(insight.type)" :label="insightBadge(insight.type).label" size="sm" />
              <p class="text-ink-gray-7">{{ insight.message || insight.description }}</p>
            </div>
          </div>
        </div>
      </div>
    </div>

    <TabSource
      :sources="['ERPNext General Ledger (income and expense accounts)']"
      footnote="Month and quarter: against the month or quarter before. Year over year: year to date against the same span of the year before."
    />

  </div>
</template>

<script setup lang="ts">
import { ref, computed, markRaw, watch } from 'vue'
import { useCurrency } from '../../composables/useCurrency'
import {
  TrendingDown,
  CheckCircle2,
  AlertTriangle,
  Info,
} from 'lucide-vue-next'
import { Tabs, Badge } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import {
  deltaInk,
  severityBadge,
  type BadgeSpec,
  type Severity,
} from '../../utils/status'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import SkeletonBlock from '../SkeletonBlock.vue'
import SectionHeader from '../SectionHeader.vue'
import IntelligenceChart from '../IntelligenceChart.vue'
import TabSource from '../financial/TabSource.vue'
import type { PeriodComparisonData, PeriodComparison, PeriodMetrics } from './types'

interface InsightItem {
  type: string
  title?: string
  message?: string
  description?: string
}



interface Props {
  data?: PeriodComparisonData
}

const props = defineProps<Props>()

const currency = useCurrency('')
const getCurrency = () => currency.value
const currencyVal = computed(() => getCurrency())

// Tabs model: numeric index; computed string key used downstream
const periodTabs = [
  { label: 'Month-over-month', value: 0 },
  { label: 'Quarter-over-quarter', value: 1 },
  { label: 'Year-over-year', value: 2 },
]
const periodKeys = ['mom', 'qoq', 'yoy'] as const
const isPartialPeriod = (p?: PeriodComparison) => !!(p?.is_partial ?? p?.current?.is_partial)
const selectedPeriodIndex = ref(0)
// The data arrives after setup: open once on the first comparison that is not partial,
// so the default view never shows a current period of zero for a month with no activity yet.
let picked = false
watch(
  () => props.data,
  (d) => {
    if (!d || picked) return
    picked = true
    selectedPeriodIndex.value = Math.max(periodKeys.findIndex((k) => !isPartialPeriod(d[k])), 0)
  },
  { immediate: true },
)
const selectedPeriod = computed(() => periodKeys[selectedPeriodIndex.value])
const selectedPeriodLabel = computed(() => (periodTabs[selectedPeriodIndex.value]?.label || '').toLowerCase())

const currentPeriodData = computed(() => {
  if (!props.data) return null
  const periodData: PeriodComparison | undefined = props.data[selectedPeriod.value]
  if (!periodData) return null
  // `current` and `prior` are nested objects, verified against
  // insights/ml/strategic_finance/scenarios.py:277-282. Flattening them here
  // keeps the template bindings unchanged.
  const current = periodData.current ?? {}
  const prior = periodData.prior ?? {}
  const isPartial = !!(periodData.is_partial ?? current.is_partial)
  // Percent changes are withheld (null) for a partial period; never coerced to 0.
  const pct = (v: number | null | undefined) => (isPartial ? null : (v ?? null))
  // Margin is meaningless on zero revenue: show it as absent, not 0.0%.
  const margin = (m: PeriodMetrics) => (m.revenue ? (m.margin ?? null) : null)
  // bps come from the unrounded margin: the payload's `margin` is rounded to 0.1%, up to 10 bps off.
  const exactMargin = (m: PeriodMetrics) => ((m.net_income ?? 0) / (m.revenue || 1)) * 100
  const curMargin = margin(current)
  const priorMargin = margin(prior)
  return {
    is_partial: isPartial,
    current_revenue: current.revenue ?? null,
    previous_revenue: prior.revenue ?? null,
    current_expenses: current.expenses ?? null,
    previous_expenses: prior.expenses ?? null,
    current_profit: current.net_income ?? null,
    previous_profit: prior.net_income ?? null,
    current_margin: curMargin,
    previous_margin: priorMargin,
    revenue_change: pct(periodData.revenue_change),
    expense_change: pct(periodData.expense_change),
    profit_change: pct(periodData.net_income_change),
    margin_change: isPartial || curMargin === null || priorMargin === null ? null : exactMargin(current) - exactMargin(prior),
    current_label: current.label || 'Current',
    prior_label: prior.label || 'Prior',
    insights: periodData.insights,
  }
})

const summaryRows = computed(() => props.data?.summary ?? [])

const comparisonItems = computed(() => {
  const d = currentPeriodData.value
  if (!d) return []
  // A partial period is still open: its absolute and % change against a full
  // prior period would be a "decline" that is only the calendar.
  const diff = (cur: number | null, prev: number | null) =>
    d.is_partial || cur === null || prev === null ? null : cur - prev
  return [
    {
      label: 'Revenue',
      current: d.current_revenue,
      previous: d.previous_revenue,
      change: diff(d.current_revenue, d.previous_revenue),
      percentChange: d.revenue_change,
      invertColors: false,
    },
    {
      label: 'Total expenses',
      current: d.current_expenses,
      previous: d.previous_expenses,
      change: diff(d.current_expenses, d.previous_expenses),
      percentChange: d.expense_change,
      invertColors: true,
    },
    {
      label: 'Net profit',
      current: d.current_profit,
      previous: d.previous_profit,
      change: diff(d.current_profit, d.previous_profit),
      percentChange: d.profit_change,
      invertColors: false,
    },
  ]
})

// Headline figures only: the previous period and the change live in the detailed table below.
const kpiStrip = computed<StatItem[]>(() => {
  const d = currentPeriodData.value
  return [
    { label: 'Revenue', amount: d?.current_revenue ?? null },
    { label: 'Expenses', amount: d?.current_expenses ?? null },
    { label: 'Net profit', amount: d?.current_profit ?? null, tone: (d?.current_profit ?? 0) < 0 ? 'neg' : undefined },
    { label: 'Margin', percent: d?.current_margin ?? null, sublabel: formatBps(d?.margin_change) },
  ]
})

import { fmtSigned, formatCount, formatMoney, NO_VALUE } from '../../utils/format'

const formatCurrency = (value: number | null | undefined) => formatMoney(value, getCurrency())

/** A variance in money: the only figure that carries a `+`. */
const signedMoney = (value: number | null | undefined) =>
  value == null ? NO_VALUE : `${value > 0 ? '+' : ''}${formatCurrency(value)}`

const formatBps = (value: number | null | undefined) =>
  value == null ? undefined : `${fmtSigned(value * 100, { unit: '', digits: 0 })} bps`

// Month and quarter compare against the period before; only year over year is a prior-year (PY) comparison.
const priorName = computed(() => (selectedPeriod.value === 'yoy' ? 'PY' : 'previous period'))
const deltaHead = computed(() => (selectedPeriod.value === 'yoy' ? 'ΔPY' : 'Δ'))
const priorHead = computed(() => (selectedPeriod.value === 'yoy' ? 'Prior year (PY)' : 'Previous period'))

const levelChartConfig = computed(() => ({
  title: '',
  data: comparisonItems.value.map((i) => ({ metric: i.label, AC: i.current ?? undefined, [priorName.value]: i.previous ?? undefined })),
  xAxis: { key: 'metric', type: 'category' as const },
  yAxis: { title: currencyVal.value },
  series: [
    { name: 'AC', type: 'bar' as const, scenario: 'AC' as const },
    { name: priorName.value, type: 'bar' as const, scenario: 'PY' as const },
  ],
}))

const hasChange = computed(() => comparisonItems.value.some((i) => i.percentChange != null))

// Signed %, neutral colour: whether a rise is good depends on the line (expenses), which this chart does not judge.
const changeChartConfig = computed(() => ({
  title: '',
  data: comparisonItems.value.map((i) => ({ metric: i.label, 'Change %': i.percentChange ?? undefined })),
  xAxis: { key: 'metric', type: 'category' as const },
  yAxis: { title: '%' },
  series: [{ name: 'Change %', type: 'bar' as const, variance: 'neutral' as const }],
}))

/**
 * Insight type maps onto the shared severity vocabulary, then overrides only the
 * label. Constructing a BadgeSpec by hand duplicates the colour pairs and drifts
 * from status.ts, which is what the required `class` field now prevents.
 */
function insightBadge(type: string): BadgeSpec {
  const severity: Severity =
    type === 'negative' ? 'high' : type === 'warning' ? 'medium' : type === 'positive' ? 'low' : 'none'
  const label =
    type === 'negative' ? 'Attention' : type === 'warning' ? 'Watch' : type === 'positive' ? 'Positive' : 'Info'
  return { ...severityBadge(severity), label }
}

const getInsightIcon = (type: string) => {
  switch (type) {
    case 'positive': return markRaw(CheckCircle2)
    case 'warning': return markRaw(AlertTriangle)
    case 'negative': return markRaw(TrendingDown)
    default: return markRaw(Info)
  }
}
</script>
