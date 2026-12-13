<template>
  <div class="space-y-6">
    <p v-if="data?.period" class="text-sm text-ink-gray-7">
      Balances as at {{ formatDate(data.period.end) }}. Days are measured over {{ windowLabel }}.
    </p>

    <!--
      The cycle is a bridge in days: collecting (DSO) and selling (DIO) add to it,
      paying suppliers (DPO) takes away from it, and what is left is the cycle.
      Every bar sits on one shared scale that includes zero.
    -->
    <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <SectionHeader
        variant="caption"
        title="Cash conversion cycle"
        :hint="`Days; DSO plus DIO less DPO, measured over ${windowLabel}`"
        :level="2"
      />
      <div v-if="data" class="mt-4 grid gap-6 lg:grid-cols-[minmax(0,15rem)_minmax(0,1fr)]">
        <div class="min-w-0 space-y-2">
          <p class="tnum text-2xl font-semibold text-ink-gray-9">{{ cycleBridge.headline }}</p>
          <p class="text-sm text-ink-gray-8">{{ cycleBridge.verdict }}</p>
          <p v-if="cycleBridge.longest" class="text-sm text-ink-gray-6">{{ cycleBridge.longest }}</p>
        </div>
        <dl class="min-w-0 space-y-3">
          <div
            v-for="row in cycleBridge.rows"
            :key="row.key"
            class="grid grid-cols-[minmax(0,9rem)_minmax(0,1fr)_5.5rem] items-center gap-3 text-sm sm:grid-cols-[minmax(0,13rem)_minmax(0,1fr)_5.5rem]"
          >
            <dt class="min-w-0">
              <span class="block truncate" :class="row.total ? 'font-semibold text-ink-gray-9' : 'text-ink-gray-8'">{{ row.label }}</span>
              <span v-if="row.hint" class="block truncate text-sm text-ink-gray-6">{{ row.hint }}</span>
            </dt>
            <div
              class="relative h-4 bg-surface-gray-2"
              role="img"
              :aria-label="`${row.label}: ${row.text}`"
            >
              <div v-if="row.width !== null" class="absolute inset-y-0" :class="row.fill" :style="{ left: `${row.left}%`, width: `${row.width}%` }" />
              <div v-if="cycleBridge.zero > 0" class="absolute inset-y-0 w-px bg-ink-gray-9" :style="{ left: `${cycleBridge.zero}%` }" />
            </div>
            <dd class="tnum text-right font-medium text-ink-gray-9">{{ row.text }}</dd>
          </div>
        </dl>
      </div>
      <div v-else class="mt-4 h-24 rounded bg-surface-gray-2" />
    </div>

    <div>
      <SectionHeader variant="caption" title="Liquidity" :level="2" />
      <StatStrip class="mt-3" :items="liquidityItems" :currency="currency" />
    </div>

    <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <SectionHeader variant="caption" title="Current assets" :level="2">
        <template #actions>
          <button
            type="button"
            class="rounded text-sm font-medium text-accent-strong underline underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4"
            @click="drillDown.open(finEndpoint, 'Working capital accounts', { metric: 'working_capital_components' })"
          >View accounts</button>
        </template>
      </SectionHeader>
      <dl class="mt-4 divide-y divide-outline-gray-1 text-sm">
        <div v-for="row in assetRows" :key="row.label" class="flex items-baseline justify-between gap-4 py-2">
          <dt :class="row.total ? 'font-semibold text-ink-gray-9' : 'text-ink-gray-7'">{{ row.label }}</dt>
          <dd :class="['tnum text-right', row.total ? 'font-semibold' : 'font-medium', 'text-ink-gray-9']">{{ formatCurrency(row.value) }}</dd>
        </div>
      </dl>
    </div>

    <div v-if="allMonths.length" class="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Working capital by month" :hint="`${currency}; trailing 12 months`" :level="2" />
        <IntelligenceChart class="mt-4 h-80" hide-legend :config="wcChartConfig" :value-format="formatCurrency" />
        <p v-if="wcSummary" class="mt-3 text-sm text-ink-gray-7">{{ wcSummary }}</p>
      </div>
      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Current ratio by month" hint="x; trailing 12 months, 1.0 marked" :level="2" />
        <IntelligenceChart class="mt-4 h-80" hide-legend :config="ratioChartConfig" />
        <p v-if="ratioSummary" class="mt-3 text-sm text-ink-gray-7">{{ ratioSummary }}</p>
      </div>
    </div>

    <TabSource :sources="['ERPNext General Ledger (current asset and liability accounts)', 'Sales Invoice', 'Purchase Invoice']" footnote="Days measures are over the window stated above." />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { fmtDays, formatCount, formatMoney, formatPeriodRange, NO_VALUE } from '../../utils/format'
import { formatDate, formatPeriod as isoMonth } from '../financial/format'
import TabSource from '../financial/TabSource.vue'
import { useCurrency } from '../../composables/useCurrency'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import SectionHeader from '../SectionHeader.vue'
import IntelligenceChart from '../IntelligenceChart.vue'
import { themeColor } from '../../utils/chartTheme'
import type { useDrillDown } from '../../composables/useDrillDown'
import { WorkingCapitalData, WorkingCapitalTrendRow } from './types'

/** API trend rows also carry display fields the shell contract does not need. */
interface TrendRow extends WorkingCapitalTrendRow {
  period?: string
  current_assets?: number
  current_liabilities?: number
}
interface Props {
  data?: WorkingCapitalData
  finEndpoint: string
  drillDown: ReturnType<typeof useDrillDown>
}

const props = defineProps<Props>()

const currency = useCurrency('')

const num = (v: number | null | undefined): number | null =>
  v == null || !Number.isFinite(Number(v)) ? null : Number(v)

/**
 * The cycle as a bridge in days: collect + sell - pay = cycle. Each bar floats from
 * the running total on one scale that includes zero; a term with no figure has no bar.
 */
const cycleBridge = computed(() => {
  const d = props.data
  const dso = num(d?.dso)
  const dio = num(d?.dio)
  const dpo = num(d?.dpo)
  const ccc = num(d?.cash_conversion_cycle)
  const afterSales = dso ?? 0
  const afterStock = afterSales + (dio ?? 0)
  const steps = [
    { key: 'dso', label: 'Days sales outstanding', hint: 'Collect from customers', value: dso, sign: '+', from: 0, to: afterSales, fill: 'bg-surface-gray-5', total: false },
    { key: 'dio', label: 'Days inventory outstanding', hint: 'Sell the stock', value: dio, sign: '+', from: afterSales, to: afterStock, fill: 'bg-surface-gray-5', total: false },
    { key: 'dpo', label: 'Days payables outstanding', hint: 'Pay suppliers', value: dpo, sign: '\u2212', from: afterStock, to: afterStock - (dpo ?? 0), fill: 'bg-pos-fill', total: false },
    { key: 'ccc', label: 'Cash conversion cycle', hint: '', value: ccc, sign: '', from: 0, to: ccc ?? 0, fill: 'bg-accent', total: true },
  ]
  const points = [0, ...steps.flatMap((s) => [s.from, s.to])]
  const lo = Math.min(...points)
  const span = Math.max(...points) - lo || 1
  const rows = steps.map((s) => ({
    ...s,
    text: s.value == null ? NO_VALUE : `${s.sign}${fmtDays(s.value, 1)}`,
    left: ((Math.min(s.from, s.to) - lo) / span) * 100,
    width: s.value == null ? null : Math.max((Math.abs(s.to - s.from) / span) * 100, 0.8),
  }))

  const terms = [
    { value: dso, text: (n: string) => `Customers take ${n} to pay, the longest of the three terms.` },
    { value: dio, text: (n: string) => `Stock takes ${n} to sell, the longest of the three terms.` },
    { value: dpo, text: (n: string) => `Suppliers are paid after ${n}, the longest of the three terms.` },
  ].filter((t) => t.value != null)
  const top = terms.length === 3 ? terms.reduce((a, b) => ((b.value ?? 0) > (a.value ?? 0) ? b : a)) : null

  const verdict =
    ccc == null
      ? 'One of the three terms has no figure in this window, so the cycle is not computed.'
      : ccc > 0
        ? 'Cash is tied up for this long between paying suppliers and collecting from customers.'
        : 'Customers pay before suppliers are due, so suppliers fund the cycle.'
  return {
    rows,
    zero: ((0 - lo) / span) * 100,
    headline: ccc == null ? NO_VALUE : fmtDays(ccc, 1),
    verdict,
    longest: top ? top.text(fmtDays(top.value, 1)) : '',
  }
})

const ratio = (value: number | null | undefined): string => formatCount(value, { decimals: 2 })

const liquidityItems = computed<StatItem[]>(() => {
  const d = props.data
  const wc = num(d?.working_capital)
  const cr = num(d?.current_ratio)
  return [
    { label: 'Net working capital', amount: d?.working_capital, tone: wc != null && wc < 0 ? 'neg' : undefined, sublabel: 'Current assets less current liabilities' },
    { label: 'Current ratio', value: ratio(d?.current_ratio), tone: cr != null && cr < 1 ? 'neg' : undefined, sublabel: 'Below 1 means short-term debts exceed short-term assets' },
    { label: 'Quick ratio', value: ratio(d?.quick_ratio), sublabel: 'Current ratio without inventory' },
    { label: 'Current assets', amount: d?.total_current_assets },
    { label: 'Current liabilities', amount: d?.total_current_liabilities },
  ]
})

const assetRows = computed(() => [
  { label: 'Cash and bank', value: props.data?.cash, total: false },
  { label: 'Receivables', value: props.data?.receivables, total: false },
  { label: 'Inventory', value: props.data?.inventory, total: false },
  { label: 'Total current assets', value: props.data?.total_current_assets, total: true },
])

// API trend rows include display fields (period, current_assets, current_liabilities) beyond the
// shared minimal contract; cast once at this computed boundary.
const allMonths = computed(() => (props.data?.trends as unknown as TrendRow[] | undefined) ?? [])

const wcChartConfig = computed(() => ({
  title: '',
  data: allMonths.value.map((m) => ({ period: formatPeriod(m.period), 'Working capital': m.working_capital == null ? undefined : Number(m.working_capital) })),
  xAxis: { key: 'period', type: 'category' as const },
  yAxis: { title: currency.value },
  // Working capital is an absolute amount: AC column, neutral. A negative month extends below zero.
  series: [{ name: 'Working capital', type: 'bar' as const, scenario: 'AC' as const }],
}))

// A ratio is a relative measure: thin line, with the 1.0 mark (short-term debts equal short-term assets) as reference.
const ratioChartConfig = computed(() => ({
  title: '',
  data: allMonths.value.map((m) => ({ period: formatPeriod(m.period), 'Current ratio': m.current_ratio == null ? undefined : Number(m.current_ratio) })),
  xAxis: { key: 'period', type: 'category' as const },
  yAxis: { title: 'x', yMin: 0 },
  series: [{ name: 'Current ratio', type: 'line' as const, color: themeColor('--app-accent') }],
  reference: [{ value: 1, label: '1.0' }],
}))

/** Trough, peak and latest straight from the monthly rows. */
const wcSummary = computed(() => {
  const rows = allMonths.value.filter((m) => Number.isFinite(Number(m.working_capital)))
  if (rows.length < 2) return ''
  const lo = rows.reduce((a, b) => (Number(b.working_capital) < Number(a.working_capital) ? b : a))
  const hi = rows.reduce((a, b) => (Number(b.working_capital) > Number(a.working_capital) ? b : a))
  const last = rows[rows.length - 1]
  return `Lowest ${formatMoney(Number(lo.working_capital), currency.value)} (${formatPeriod(lo.period)}), highest ${formatMoney(Number(hi.working_capital), currency.value)} (${formatPeriod(hi.period)}), latest ${formatMoney(Number(last.working_capital), currency.value)}.`
})

const ratioSummary = computed(() => {
  const rows = allMonths.value.filter((m) => m.current_ratio != null && Number.isFinite(Number(m.current_ratio)))
  if (rows.length < 2) return ''
  const lo = rows.reduce((a, b) => (Number(b.current_ratio) < Number(a.current_ratio) ? b : a))
  const last = rows[rows.length - 1]
  return `Lowest ${formatCount(Number(lo.current_ratio), { decimals: 2 })}x (${formatPeriod(lo.period)}), latest ${formatCount(Number(last.current_ratio), { decimals: 2 })}x (${formatPeriod(last.period)}).`
})

const formatPeriod = (period: string | undefined): string => isoMonth(period ?? '')

const formatCurrency = (value: number | null | undefined): string => formatMoney(value, currency.value)

/** The window the cycle days are measured over, as a date range. */
const windowLabel = computed(
  () => formatPeriodRange(props.data?.period) || 'the 90 days to the last posting',
)
</script>
