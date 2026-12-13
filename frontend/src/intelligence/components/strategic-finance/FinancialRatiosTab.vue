<!--
  Financial Ratios & Benchmarks: no drill-down.
  
  Every ratio on this tab is derived from two or more aggregates (e.g. Current
  Ratio = Current Assets / Current Liabilities). A ledger-account row list
  would not resolve the computation; the ratios themselves are the insights.
-->
<template>
  <div class="space-y-6">
    <p v-if="cardsLabel" class="text-sm text-ink-gray-7">{{ cardsLabel }}</p>

    <!-- Headline six; the benchmark section below lists any further ratios -->
    <StatStrip v-if="data" :items="stripItems" />

    <!-- Two stacks, not a grid: the groups differ in height and a grid row leaves the short ones half empty. -->
    <div class="grid grid-cols-1 items-start gap-6 md:grid-cols-2">
      <div v-for="(stack, i) in groupStacks" :key="i" class="space-y-6">
        <div
          v-for="group in stack"
          :key="group.title"
          class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6"
        >
          <SectionHeader variant="caption" :title="group.title" :level="2" />
          <div class="space-y-4 mt-4">
            <div
              v-for="ratio in group.rows"
              :key="ratio.name"
              class="flex justify-between items-center"
            >
              <div>
                <p class="text-sm font-medium text-ink-gray-7">{{ ratio.name }}</p>
                <p class="text-sm text-ink-gray-7">{{ ratio.description }}</p>
              </div>
              <div class="shrink-0 text-right">
                <p class="font-semibold text-ink-gray-9">{{ ratio.value }}</p>
                <p v-if="ratio.bench" class="text-sm" :class="ratio.bench.severity === 'none' ? 'text-ink-gray-6' : 'text-neg'">Benchmark {{ ratio.bench.text }}</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <SectionHeader variant="caption" title="Ratios by 90-day window" hint="Margins in %; each window ends on the date shown" :level="2" />
      <p class="text-sm text-ink-gray-7 mt-2">
        Each column covers the 90 days ending on the date shown; the last column is the latest 90 days.<template v-if="hasPriorYear"> The grey line is net margin a year earlier.</template> Red text marks a value below its benchmark.
      </p>
      <div v-if="quarterlyTrends.length" class="mt-4 grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <IntelligenceChart
          v-if="quarterlyTrends.length > 1"
          class="h-72 xl:h-full xl:min-h-72"
          :config="marginChartConfig"
          :value-format="(v) => fmtPct(v)"
        />
        <div ref="scroller" class="min-w-0 overflow-x-auto">
        <List
          :columns="trendColumns"
          class="list-row-px-3 w-full"
          :style="{ minWidth: `${10 + quarterlyTrends.length * 7}rem` }"
          aria-label="90-day ratio trends"
        >
          <ListHeader class="bg-surface-gray-1 text-ink-gray-6">
            <ListHeaderCell class="sticky left-0 bg-surface-gray-1">Metric</ListHeaderCell>
            <ListHeaderCell
              v-for="quarter in quarterlyTrends"
              :key="quarter.period"
              class="justify-end whitespace-nowrap"
            >
              {{ quarter.period }}
            </ListHeaderCell>
          </ListHeader>
          <ListRow v-for="row in trendRows" :key="row.key" class="min-h-10 py-1.5">
            <ListCell class="sticky left-0 bg-card text-sm font-medium text-ink-gray-9">
              {{ row.label }}
            </ListCell>
            <ListCell
              v-for="quarter in quarterlyTrends"
              :key="row.key + '-' + quarter.period"
              class="justify-end whitespace-nowrap text-sm tabular-nums"
              :class="row.ink(quarter)"
            >
              {{ row.text(quarter) }}
            </ListCell>
          </ListRow>
        </List>
        </div>
      </div>
      <div v-else class="text-center py-8 text-ink-gray-7 mt-4">
        No quarterly trend data available
      </div>
    </div>

    <div v-if="benchmarkComparison.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <SectionHeader variant="caption" title="More ratios against benchmarks" hint="One bar scale for percentages and one for multiples; the marker is the benchmark" :level="2" />
      <div class="space-y-4 mt-4">
        <div v-for="benchmark in benchmarkComparison" :key="benchmark.name">
          <div class="flex justify-between mb-1">
            <span class="text-sm font-medium text-ink-gray-7">{{ benchmark.name }}</span>
            <span class="text-sm text-ink-gray-7">
              {{ benchmark.actual }} / {{ benchmark.benchmark }} (benchmark)<template v-if="benchmark.delta"> · {{ benchmark.delta }}</template>
            </span>
          </div>
          <!-- Non-text fill bar with aria label -->
          <div
            class="h-3 bg-surface-gray-2 overflow-hidden relative"
            :aria-label="severityAria(benchmark.name, benchmark.severity, benchmark.actual)"
            role="img"
          >
            <div
              class="absolute top-0 bottom-0 w-0.5 bg-surface-gray-9 z-10"
              :style="{ left: `${benchmark.benchmarkPosition}%` }"
            ></div>
            <div
              class="h-full"
              :class="benchmark.fill"
              :style="{ width: `${benchmark.actualPosition}%` }"
            ></div>
          </div>
        </div>
      </div>
    </div>

    <TabSource
      :sources="['ERPNext General Ledger']"
      footnote="Ratios marked annualised scale a 90-day window to a year. Benchmarks come from Insights Settings. PY is the same 90-day window one year earlier."
    />

  </div>
</template>

<script setup lang="ts">
import { List, ListCell, ListHeader, ListHeaderCell, ListRow } from 'frappe-ui/list'
import { NO_VALUE, fmtPct, fmtSigned, formatCount, formatMoney, formatPeriodRange } from '../../utils/format'
import { formatDate } from '../financial/format'
import { computed, nextTick, ref, watch } from 'vue'
import { severityAria, type Severity } from '../../utils/status'
import { themeColor } from '../../utils/chartTheme'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import SectionHeader from '../SectionHeader.vue'
import IntelligenceChart from '../IntelligenceChart.vue'
import TabSource from '../financial/TabSource.vue'
import type { RatioCard, RatioTrendRow, FinancialRatiosData, WorkingCapitalData } from './types'

interface Props {
  data?: FinancialRatiosData
  workingCapital?: WorkingCapitalData | null
  currency?: string | null
}

const props = defineProps<Props>()

/** 'Gross Margin' -> 'Gross margin'; acronyms such as ROE and EBITDA keep their case. */
const sentence = (name: string): string => {
  const s = name.split(' ').map((w) => (w === w.toUpperCase() ? w : w.toLowerCase())).join(' ')
  return s.charAt(0).toUpperCase() + s.slice(1)
}

// Windows run oldest to newest and the table overflows: open on the latest, the column the page is about.
const scroller = ref<HTMLElement | null>(null)

/** What the six cards cover: the whole selected period, or the latest 90-day window. */
const cardsLabel = computed(() => {
  const p = props.data?.period
  if (!p) return ''
  if (!p.start) return `Cards cover the 90 days to ${formatDate(p.end)}, the last day with income or expense posted.`
  const range = formatPeriodRange(p)
  return Object.keys(props.data?.current_ratios ?? {}).length
    ? `Cards cover ${range}, up to the last day with income or expense posted. Trend columns below are 90-day windows ending ${formatDate(p.end)}.`
    : `No income or expense was posted in ${range}.`
})

const formatRatio = (value: number | null | undefined) => {
  if (value === null || value === undefined) return NO_VALUE
  return formatCount(value, { decimals: 2 })
}

/** Ratio with an 'x' multiple suffix (e.g. "2.4x"), omitted -- not appended
 * to the "-" placeholder -- when the server sent no meaningful value. `cap` is the
 * server's clamp for the ratio (analysis.py): a value at the clamp is "more than"
 * that, not the real figure, so it reads ">20.00x" rather than "20.00x". */
const formatMultiple = (value: number | null | undefined, cap = Infinity) => {
  if (value === null || value === undefined) return NO_VALUE
  if (Math.abs(value) >= cap) return `${value > 0 ? '>' : '<-'}${formatCount(cap, { decimals: 2 })}x`
  return `${formatCount(value, { decimals: 2 })}x`
}

const formatPercent = (value: number | null | undefined) => {
  if (value === null || value === undefined) return NO_VALUE
  return fmtPct(value)
}

// Map API status string to Severity. `unavailable` (value could not be
// computed) stays neutral: a verdict about a missing figure is a false verdict.
function ratioStatusSeverity(status: string | undefined): Severity {
  if (status === 'good' || status === 'unavailable') return 'none'
  if (status === 'warning') return 'medium'
  return 'high'
}

// Text ink class for a ratio value compared to a benchmark threshold.
// Below benchmark is bad (red); at or above is neutral.
function ratioTrendInk(value: number | null | undefined, benchmark: number): string {
  if (!value) return 'text-ink-gray-6'
  return value >= benchmark ? 'text-ink-gray-9 font-medium' : 'text-neg'
}

// Null when the ledger has no Equity-type balance to divide by (partner capital held under Liabilities).
const noEquity = 'No Equity-type balance in the ledger; partner capital may sit under Liabilities'
// The server sends no per-ratio trend, so none is shown; the quarterly table
// below carries the history.
const ratioGroups = computed(() => {
  if (!props.data) return []
  const c: Partial<RatioTrendRow> = props.data.current_ratios ?? {}
  return [
    {
      title: 'Profitability ratios',
      rows: [
        { name: 'Gross margin', value: formatPercent(c.gross_margin), description: 'Gross profit / revenue' },
        { name: 'Net profit margin', value: formatPercent(c.net_margin), description: 'Net income / revenue' },
        { name: 'ROE', value: formatPercent(c.roe), description: c.roe == null ? noEquity : 'Net income / shareholders equity (annualised)' },
        { name: 'ROA', value: formatPercent(c.roa), description: 'Net income / total assets (annualised)' },
        { name: 'ROCE', value: formatPercent(c.roce), description: 'EBIT / (total assets - current liabilities) (annualised)' },
        { name: 'EBIT', value: formatMoney(c.ebit, props.currency), description: 'Net income + interest expense' },
      ],
    },
    {
      title: 'Liquidity ratios',
      rows: [
        { name: 'Current ratio', value: formatMultiple(props.workingCapital?.current_ratio), description: 'Current assets / current liabilities' },
        { name: 'Quick ratio', value: formatMultiple(props.workingCapital?.quick_ratio), description: '(Current assets - inventory) / current liabilities' },
      ],
    },
    {
      title: 'Efficiency ratios',
      rows: [
        { name: 'Asset turnover', value: formatMultiple(c.asset_turnover), description: 'Revenue / total assets (annualised)' },
        {
          name: 'Working capital turnover',
          value: formatMultiple(c.working_capital_turnover, 20),
          description: 'Revenue / working capital (annualised)',
        },
      ],
    },
    {
      title: 'Debt and coverage ratios',
      rows: [
        { name: 'Debt to equity', value: formatRatio(c.debt_to_equity), description: c.debt_to_equity == null ? noEquity : 'Total debt / shareholders equity' },
        { name: 'Interest coverage', value: formatMultiple(c.interest_coverage, 20), description: c.interest_coverage == null ? 'No interest expense in this period' : 'EBIT / interest expense' },
        { name: 'DSCR', value: formatMultiple(c.dscr, 10), description: c.dscr == null ? 'No interest or loan repayment in this period' : 'EBITDA / (interest + principal repaid)' },
      ],
    },
  ]
})

// Two stacks of near-equal height: profitability and efficiency beside liquidity and debt. Each row
// carries the benchmark card for its target; rows without one (current, quick, EBIT) show none.
const benchCard: Record<string, string> = {
  'Gross margin': 'Gross Margin', 'Net profit margin': 'Net Margin', ROE: 'ROE', ROA: 'ROA', ROCE: 'ROCE',
  'Asset turnover': 'Asset Turnover', 'Working capital turnover': 'Working Capital Turnover',
  'Debt to equity': 'Debt/Equity', 'Interest coverage': 'Interest Coverage', DSCR: 'DSCR',
}
const groupStacks = computed(() =>
  [[0, 2], [1, 3]].map((idx) =>
    idx
      .map((i) => ratioGroups.value[i])
      .filter(Boolean)
      .map((g) => ({
        ...g,
        rows: g.rows.map((r) => {
          const card = ratioCards.value.find((c) => c.name === benchCard[r.name])
          return { ...r, bench: card ? { text: card.benchmark, severity: card.severity } : null }
        }),
      })),
  ),
)

const isPercentCard = (name: string) => name.includes('Margin') || name.includes('RO')
const yearlyRatios = new Set(['ROE', 'ROA', 'ROCE', 'Asset Turnover', 'Working Capital Turnover'])
const isMultipleCard = (name: string) =>
  name.includes('Turnover') || name.includes('Coverage') || name === 'DSCR'
const cardFormatter = (name: string) =>
  isPercentCard(name)
    ? formatPercent
    : isMultipleCard(name)
      ? (v: number | null | undefined) => formatMultiple(v, name === 'DSCR' ? 10 : name === 'Asset Turnover' ? Infinity : 20)
      : formatRatio

const ratioCards = computed(() => {
  if (!props.data?.ratio_cards) return []
  return props.data.ratio_cards.map((card: RatioCard) => {
    const fmt = cardFormatter(card.name)
    return {
      name: card.name,
      value: fmt(card.value),
      benchmark: fmt(card.benchmark),
      status: card.status,
      severity: ratioStatusSeverity(card.status),
    }
  })
})

// The strip shows the first six cards; the benchmark section lists the rest.
const headlineCards = computed(() => ratioCards.value.slice(0, 6))

const stripItems = computed<StatItem[]>(() =>
  headlineCards.value.map((card) => ({
    label: sentence(card.name),
    value: card.value,
    tone: card.severity === 'high' ? 'neg' : card.severity === 'medium' ? 'warn' : undefined,
    sublabel:
      card.status === 'unavailable'
        ? card.name === 'ROE' || card.name === 'Debt/Equity' ? 'No equity recorded' : 'No data in this period'
        : `Benchmark ${card.benchmark}${yearlyRatios.has(card.name) ? ', annualised' : ''}`,
  })),
)

const quarterlyTrends = computed(() => props.data?.trends || [])
watch(
  quarterlyTrends,
  () => nextTick(() => scroller.value && (scroller.value.scrollLeft = scroller.value.scrollWidth)),
  { immediate: true, flush: 'post' },
)

type TrendQuarter = (typeof quarterlyTrends.value)[number]
const trendColumns = computed(() => ['10rem', ...quarterlyTrends.value.map(() => 'minmax(7rem,1fr)')])
const negativeInk = () => 'text-ink-gray-9'
// One row per metric; ink encodes the verdict against its benchmark.
const trendRows = computed(() => [
  { key: 'gm', label: 'Gross margin', text: (q: TrendQuarter) => formatPercent(q.gross_margin), ink: (q: TrendQuarter) => ratioTrendInk(q.gross_margin, 35) },
  { key: 'nm', label: 'Net margin', text: (q: TrendQuarter) => formatPercent(q.net_margin), ink: (q: TrendQuarter) => ratioTrendInk(q.net_margin, 10) },
  ...(hasPriorYear.value
    ? [{ key: 'nm-py', label: 'Net margin, PY', text: (q: TrendQuarter) => formatPercent(priorYearByPeriod.value.get(q.period)?.net_margin), ink: () => 'text-ink-gray-7' }]
    : []),
  { key: 'roa', label: 'ROA', text: (q: TrendQuarter) => formatPercent(q.roa), ink: (q: TrendQuarter) => ratioTrendInk(q.roa, bm('roa', 8)) },
  { key: 'at', label: 'Asset turnover', text: (q: TrendQuarter) => formatMultiple(q.asset_turnover), ink: (q: TrendQuarter) => ratioTrendInk(q.asset_turnover, bm('asset_turnover', 1.2)) },
  { key: 'em', label: 'EBITDA margin', text: (q: TrendQuarter) => formatPercent(q.ebitda_margin), ink: (q: TrendQuarter) => ratioTrendInk(q.ebitda_margin, bm('ebitda_margin', 0)) },
  { key: 'wt', label: 'Working capital turnover', text: (q: TrendQuarter) => formatMultiple(q.working_capital_turnover, 20), ink: (q: TrendQuarter) => ratioTrendInk(q.working_capital_turnover, bm('working_capital_turnover', 0)) },
  { key: 'roce', label: 'ROCE', text: (q: TrendQuarter) => formatPercent(q.roce), ink: (q: TrendQuarter) => ratioTrendInk(q.roce, roceTarget.value) },
  { key: 'ebit', label: 'EBIT', text: (q: TrendQuarter) => formatMoney(q.ebit, props.currency), ink: negativeInk },
  { key: 'ebitda', label: 'EBITDA', text: (q: TrendQuarter) => formatMoney(q.ebitda, props.currency), ink: negativeInk },
  { key: 'ic', label: 'Interest coverage', text: (q: TrendQuarter) => formatMultiple(q.interest_coverage, 20), ink: (q: TrendQuarter) => ratioTrendInk(q.interest_coverage, bm('interest_coverage', 0)) },
])
/** A benchmark from the payload; the fallback keeps the old fixed target when the server sent none. */
const bm = (key: string, fallback: number): number => props.data?.benchmarks?.[key] ?? fallback
// Target comes from the payload (Insights Settings roce_target); 0 renders no verdict colour.
const roceTarget = computed(() => props.data?.benchmarks?.roce ?? 0)


// A variance against the benchmark: signed, in percentage points for percent ratios, in x for multiples.
const deltaText = (name: string, d: number): string =>
  isPercentCard(name)
    ? `${fmtSigned(d, { unit: 'pp' })} vs benchmark`
    : `${fmtSigned(d, { unit: '', digits: 2 })}x vs benchmark`

/** One scale per measure family, so a bar compares across the ratios of its family. */
const familyMax = computed(() => {
  const max = { pct: 0, x: 0 }
  for (const card of props.data?.ratio_cards?.slice(6) ?? []) {
    const k = isPercentCard(card.name) ? 'pct' : 'x'
    max[k] = Math.max(max[k], Math.abs(card.value ?? 0), card.benchmark || 1)
  }
  return max
})

// The same 90-day windows one year earlier, keyed by the label of the window they line up with.
const priorYearByPeriod = computed(() => new Map((props.data?.prior_year ?? []).map((q) => [q.period, q])))
const hasPriorYear = computed(() => quarterlyTrends.value.some((q) => priorYearByPeriod.value.get(q.period)?.net_margin != null))

// shortcut: only net margin is drawn as PY; a scenario is told apart by pattern, not hue, so three PY
// margin lines would be indistinguishable. Upgrade to a small-multiples layout if more are needed.
const marginChartConfig = computed(() => ({
  title: '',
  data: quarterlyTrends.value.map((q) => ({
    period: q.period,
    'Gross margin': q.gross_margin ?? undefined,
    'Net margin': q.net_margin ?? undefined,
    'Net margin PY': priorYearByPeriod.value.get(q.period)?.net_margin ?? undefined,
  })),
  xAxis: { key: 'period', type: 'category' as const },
  yAxis: { title: '%' },
  series: [
    { name: 'Gross margin', type: 'line' as const, color: themeColor('--app-pos-fill') },
    { name: 'Net margin', type: 'line' as const, color: themeColor('--app-accent') },
    ...(hasPriorYear.value ? [{ name: 'Net margin PY', type: 'line' as const, scenario: 'PY' as const }] : []),
  ],
}))

const benchmarkComparison = computed(() => {
  if (!props.data?.ratio_cards) return []
  return props.data.ratio_cards.slice(6).map((card: RatioCard) => {
    const fmt = cardFormatter(card.name)
    const available = card.value !== null && card.value !== undefined
    const actual = card.value ?? 0
    const benchmark = card.benchmark || 1
    const maxVal = (familyMax.value[isPercentCard(card.name) ? 'pct' : 'x'] || 1) * 1.1
    return {
      name: sentence(card.name),
      actual: available ? fmt(card.value) : 'No data',
      benchmark: fmt(benchmark),
      delta: available && card.benchmark != null ? deltaText(card.name, Number(card.value) - Number(card.benchmark)) : '',
      actualPosition: available ? (Math.abs(actual) / maxVal) * 100 : 0,
      benchmarkPosition: (benchmark / maxVal) * 100,
      severity: ratioStatusSeverity(card.status),
      fill: card.status === 'good' || !available ? 'bg-accent' : card.status === 'warning' ? 'bg-warn-fill' : 'bg-neg-fill',
    }
  })
})
</script>
