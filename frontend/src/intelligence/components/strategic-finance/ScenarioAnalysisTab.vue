<!--
  Scenario Analysis: Sensitivity & Monte Carlo: no drill-down.
  
  Every figure here is a modelled or projected outcome (sensitivity matrix
  cells, Monte Carlo percentiles, scenario comparisons), not a ledger posting.
  No account-level data underlies these calculations.
-->
<template>
  <div class="space-y-6">
    <StatStrip :items="scenarioStrip" :currency="getCurrency()" />

    <!-- View Selector: Tabs replaces hand-rolled button group -->
    <Tabs v-model="selectedViewIndex" :tabs="viewTabs" />

    <div v-if="selectedView === 'sensitivity'" class="space-y-6">

      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Net profit before tax by change in revenue and expenses" :hint="`${currency}; changes in % of year-to-date actuals`" :level="2" />
        <p class="text-sm text-ink-gray-7 mt-2 mb-4">
          Shows how net profit changes with different revenue and expense variations.
          Each cell shows the net profit value; colour is a secondary guide.
        </p>

        <div v-if="data?.sensitivity?.scenarios" class="overflow-x-auto">
          <List
            :columns="['10rem', ...(data?.sensitivity?.expense_changes || expenseChanges).map(() => 'minmax(5.5rem,1fr)')]"
            class="list-row-px-3 w-full min-w-[40rem]"
            aria-label="Net profit sensitivity matrix. Rows show revenue change; columns show expense change. Positive values (profit) have a green background; negative values (loss) have a red background."
          >
            <ListHeader class="bg-surface-gray-1">
              <ListHeaderCell class="sticky left-0 bg-surface-gray-1">Revenue / Expenses</ListHeaderCell>
              <ListHeaderCell
                v-for="expenseChange in (data?.sensitivity?.expense_changes || expenseChanges)"
                :key="expenseChange"
                class="justify-center"
              >
                {{ formatChange(expenseChange) }}
              </ListHeaderCell>
            </ListHeader>
            <ListRow
              v-for="revenueChange in (data?.sensitivity?.revenue_changes || revenueChanges)"
              :key="revenueChange"
              class="min-h-10 py-1.5"
            >
              <ListCell class="sticky left-0 bg-surface-gray-1 text-sm font-medium text-ink-gray-9">
                {{ formatChange(revenueChange) }}
              </ListCell>
              <ListCell
                v-for="expenseChange in (data?.sensitivity?.expense_changes || expenseChanges)"
                :key="expenseChange"
                class="justify-center self-stretch text-sm font-medium tabular-nums text-ink-gray-9"
                :class="heatmapFill(getScenarioValue(revenueChange, expenseChange))"
              >
                {{ formatCurrency(getScenarioValue(revenueChange, expenseChange)) }}
              </ListCell>
            </ListRow>
          </List>
        </div>
        <div v-else class="text-center py-8 text-ink-gray-7">
          No sensitivity data available
        </div>

        <div class="mt-4 flex items-center gap-4 text-sm text-ink-gray-7" aria-hidden="true">
          <div class="flex items-center gap-2">
            <div class="w-4 h-4 rounded" :class="severityTint('low')"></div>
            <span>Positive (profit)</span>
          </div>
          <div class="flex items-center gap-2">
            <div class="w-4 h-4 rounded" :class="severityTint('high')"></div>
            <span>Negative (loss)</span>
          </div>
        </div>
      </div>

      <!-- Predefined Scenarios: neutral cards with text labels (identity not severity) -->
      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Net profit after tax: P95, actual and P5" :hint="currency" :level="2" />
        <div class="mt-4 grid grid-cols-1 items-start divide-y divide-outline-gray-1 md:grid-cols-3 md:divide-x md:divide-y-0">
          <div class="min-w-0 py-4 first:pt-0 last:pb-0 md:px-6 md:py-0 md:first:pl-0 md:last:pr-0">
            <div class="flex items-center gap-2 mb-3">
              <!-- icon dropped: the title carries the scenario -->
              <h3 class="font-semibold text-ink-gray-9">Best case (P95)</h3>
              <Badge label="Optimistic" variant="subtle" theme="gray" size="sm" />
            </div>
            <div class="space-y-2 text-sm">
              <div class="flex justify-between">
                <span class="text-ink-gray-7">Net after tax</span>
                <span class="font-bold text-ink-gray-9">
                  {{ formatCurrency(data?.monte_carlo?.percentiles?.p95 ?? null) }}
                </span>
              </div>
              <div class="flex justify-between">
                <span class="text-ink-gray-7">Probability</span>
                <span class="font-medium text-ink-gray-7">5% better than this</span>
              </div>
            </div>
          </div>

          <div class="min-w-0 py-4 first:pt-0 last:pb-0 md:px-6 md:py-0 md:first:pl-0 md:last:pr-0">
            <div class="flex items-center gap-2 mb-3">
              <!-- icon dropped: the title carries the scenario -->
              <h3 class="font-semibold text-ink-gray-9">Base case (actual)</h3>
              <Badge label="Baseline" variant="subtle" theme="gray" size="sm" />
            </div>
            <div class="space-y-2 text-sm">
              <div class="flex justify-between">
                <span class="text-ink-gray-7">Revenue</span>
                <span class="font-medium text-ink-gray-8">{{ formatCurrency(data?.baseline?.revenue) }}</span>
              </div>
              <div class="flex justify-between">
                <span class="text-ink-gray-7">Expenses</span>
                <span class="font-medium text-ink-gray-8">{{ formatCurrency(data?.baseline?.expenses) }}</span>
              </div>
              <div class="pt-2 border-t border-outline-gray-1">
                <div class="flex justify-between">
                  <span class="text-ink-gray-7">Net income</span>
                  <span class="font-bold text-ink-gray-9">
                    {{ formatCurrency(data?.baseline?.net_income) }}
                  </span>
                </div>
                <div class="flex justify-between mt-1">
                  <span class="text-ink-gray-7">Estimated tax</span>
                  <span class="font-medium text-ink-gray-7">
                    {{ formatCurrency(data?.baseline?.tax) }}
                  </span>
                </div>
                <div class="flex justify-between mt-1">
                  <span class="text-ink-gray-7">Net after tax</span>
                  <span class="font-bold text-ink-gray-9">
                    {{ formatCurrency(data?.baseline?.net_after_tax ?? null) }}
                  </span>
                </div>
              </div>
            </div>
          </div>

          <div class="min-w-0 py-4 first:pt-0 last:pb-0 md:px-6 md:py-0 md:first:pl-0 md:last:pr-0">
            <div class="flex items-center gap-2 mb-3">
              <!-- icon dropped: the title carries the scenario -->
              <h3 class="font-semibold text-ink-gray-9">Worst case (P5)</h3>
              <Badge label="Pessimistic" variant="outline" theme="gray" size="sm" />
            </div>
            <div class="space-y-2 text-sm">
              <div class="flex justify-between">
                <span class="text-ink-gray-7">Net after tax</span>
                <span class="font-bold text-ink-gray-9">
                  {{ formatCurrency(data?.monte_carlo?.percentiles?.p5 ?? null) }}
                </span>
              </div>
              <div class="flex justify-between">
                <span class="text-ink-gray-7">Probability</span>
                <span class="font-medium text-ink-gray-7">95% better than this</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Break-even revenue and contribution margin" :hint="currency" :level="2" />
        <StatStrip :items="breakEvenStrip" :currency="getCurrency()" class="mt-4" />
        <p
          v-if="data?.break_even?.fixed_cost_basis === 'assumed_40pct'"
          class="mt-4 text-sm text-ink-gray-7"
        >
          Assumes 40% of expenses are fixed - configure fixed cost centers in Insights Settings.
        </p>
      </div>
    </div>

    <div v-else-if="selectedView === 'montecarlo'" class="space-y-6">

      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Monte Carlo simulation of year-to-date net profit after tax" :hint="currency" :level="2" />
        <p class="text-sm text-ink-gray-7 mt-2 mb-4">
          Based on {{ data?.monte_carlo?.simulations ?? NO_VALUE }} simulations of the year-to-date result, with revenue and
          expenses varying together as they have month to month (monthly volatility: revenue
          {{ formatPercent(data?.monte_carlo?.revenue_volatility) }}, expenses
          {{ formatPercent(data?.monte_carlo?.expense_volatility) }}, from the last 12 complete months). Profit figures
          below are after tax; the sensitivity matrix and the Overview show profit before tax.
        </p>
        <StatStrip :items="monteCarloStrip" :currency="getCurrency()" />
      </div>

      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Net profit after tax by percentile of simulated outcomes" :hint="`${currency}; FC columns from zero, the AC actual marked`" :level="2" />
        <template v-if="percentiles.length">
          <IntelligenceChart class="mt-4 h-80" hide-legend :config="percentileChartConfig" :value-format="formatCurrency" />
          <table class="sr-only">
            <caption>Net profit after tax by percentile</caption>
            <tbody>
              <tr v-for="percentile in percentiles" :key="percentile.label">
                <th scope="row">{{ percentile.label }}</th>
                <td>{{ formatCurrency(percentile.value) }}</td>
              </tr>
            </tbody>
          </table>
        </template>
        <div v-else class="mt-4 text-center py-8 text-ink-gray-7">No simulation data available</div>
      </div>
    </div>

    <TabSource
      :sources="['ERPNext General Ledger (monthly income and expense)']"
      footnote="Modelled outcomes, not ledger postings. Percentile columns are simulated; the baseline is the year-to-date actual."
    />

  </div>
</template>

<script setup lang="ts">
import { NO_VALUE, fmtInt, formatMoney, formatPercent } from '../../utils/format'
import { ref, computed } from 'vue'
import { useCurrency } from '../../composables/useCurrency'
import { Tabs, Badge } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow } from 'frappe-ui/list'
import { scoreSeverity, severityTint } from '../../utils/status'
import SectionHeader from '../SectionHeader.vue'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import IntelligenceChart from '../IntelligenceChart.vue'
import TabSource from '../financial/TabSource.vue'

interface ScenarioEntry {
  revenue_change: number
  expense_change: number
  net_income: number
}

interface MonteCarloPercentiles {
  p5?: number
  p10?: number
  p25?: number
  p50?: number
  p75?: number
  p90?: number
  p95?: number
}

interface ScenarioData {
  sensitivity?: {
    scenarios?: ScenarioEntry[]
    expense_changes?: number[]
    revenue_changes?: number[]
  }
  monte_carlo?: {
    percentiles?: MonteCarloPercentiles
    probability_of_loss?: number
    probability_exceed_base?: number
    revenue_volatility?: number
    expense_volatility?: number
    simulations?: number
    mean?: number
    std?: number
  }
  baseline?: {
    revenue?: number
    expenses?: number
    net_income?: number
    tax?: number
    net_after_tax?: number
  }
  break_even?: {
    revenue?: number
    current_revenue?: number
    margin_of_safety?: number
    contribution_margin?: number
    /** `'assumed_40pct'` when no fixed cost centers are configured. */
    fixed_cost_basis?: string
  }
}

interface Props {
  data?: ScenarioData
}

const props = defineProps<Props>()

const currency = useCurrency('')
const getCurrency = () => currency.value

const scenarioStrip = computed<StatItem[]>(() => {
  const mc = props.data?.monte_carlo
  const be = props.data?.break_even
  const lossSeverity = scoreSeverity(mc?.probability_of_loss, { good: 10, warn: 25, higherIsBetter: false })
  return [
    {
      label: 'Loss probability',
      percent: mc?.probability_of_loss ?? null,
      sublabel: mc?.simulations == null ? undefined : `${fmtInt(mc.simulations)} simulations`,
      tone: lossSeverity === 'high' ? 'neg' : lossSeverity === 'medium' ? 'warn' : undefined,
    },
    { label: 'Safety margin', percent: be?.margin_of_safety ?? null, sublabel: 'Revenue above break-even' },
    { label: 'Break-even revenue', amount: be?.revenue ?? null },
    { label: 'Median net profit', amount: mc?.percentiles?.p50 ?? null, sublabel: 'Monte Carlo P50, after tax' },
  ]
})

// The headline strip above already carries break-even revenue, margin of safety,
// loss probability and the median, so these sections show only what it does not.
const breakEvenStrip = computed<StatItem[]>(() => [
  { label: 'Current revenue', amount: props.data?.break_even?.current_revenue ?? null },
  { label: 'Contribution margin', percent: props.data?.break_even?.contribution_margin ?? null },
])

const monteCarloStrip = computed<StatItem[]>(() => [
  { label: 'Mean net profit (after tax)', amount: props.data?.monte_carlo?.mean ?? null },
  { label: 'Standard deviation', amount: props.data?.monte_carlo?.std ?? null },
  { label: 'Chance of beating baseline', percent: props.data?.monte_carlo?.probability_exceed_base ?? null, sublabel: 'Net profit after tax above the baseline' },
])

// Tabs model: numeric index mapped to string key
const viewTabs = [
  { label: 'Sensitivity analysis', value: 0 },
  { label: 'Monte Carlo simulation', value: 1 },
]
const viewKeys = ['sensitivity', 'montecarlo']
const selectedViewIndex = ref(0)
const selectedView = computed(() => viewKeys[selectedViewIndex.value])

const revenueChanges = [-30, -20, -10, 0, 10, 20, 30]
const expenseChanges = [-20, -10, 0, 10, 20]

const formatCurrency = (value: number | null | undefined) => formatMoney(value, getCurrency(), { compact: true })

const formatChange = (value: number) => (value > 0 ? `+${value}%` : `${value}%`)

const getScenarioValue = (revenueChange: number, expenseChange: number): number | null => {
  const scenario = props.data?.sensitivity?.scenarios?.find(
    (s) => s.revenue_change === revenueChange && s.expense_change === expenseChange
  )
  return scenario?.net_income ?? null
}

// Cell backgrounds for the sensitivity grid. These cells CARRY the number, so
// they use `severityTint` (surface-*-2, 11.3:1 to 16.4:1 under text-ink-gray-9
// in both themes) and not `severityFill`, whose saturated fills measured
// 2.47:1 dark / 4.42:1 light with the same ink -- under SC 1.4.3 both ways.
// The legend swatches below still use severityFill: they carry no text.
const heatmapFill = (value: number | null): string => {
  if (value == null) return severityTint('none')
  if (value > 0) return severityTint('low')
  if (value < 0) return severityTint('high')
  return severityTint('none')
}

// Percentile columns start at zero on one scale; a missing percentile is skipped, never drawn as 0.
const percentiles = computed(() => {
  const p = props.data?.monte_carlo?.percentiles
  if (!p) return []
  return [
    { label: '5th', value: p.p5 },
    { label: '10th', value: p.p10 },
    { label: '25th', value: p.p25 },
    { label: '50th', value: p.p50 },
    { label: '75th', value: p.p75 },
    { label: '90th', value: p.p90 },
    { label: '95th', value: p.p95 },
  ].filter((row): row is { label: string; value: number } => row.value != null)
})

const percentileNotes = computed(() => {
  const note: Record<string, (v: string) => string> = {
    '5th': (v) => `5th percentile: 95% of simulated outcomes are better than ${v}`,
    '50th': (v) => `Median ${v}: half of the outcomes are above, half below`,
    '95th': (v) => `95th percentile: only 5% of simulated outcomes are better than ${v}`,
  }
  return percentiles.value
    .filter((row) => note[row.label])
    .map((row) => ({ x: row.label, text: note[row.label](formatCurrency(row.value)) }))
})

// FC columns (simulated outcomes); the year-to-date actual after tax is the reference line.
const percentileChartConfig = computed(() => {
  const base = props.data?.baseline?.net_after_tax
  return {
    title: '',
    data: percentiles.value.map((row) => ({ percentile: row.label, 'Net profit after tax': row.value })),
    xAxis: { key: 'percentile', type: 'category' as const },
    yAxis: { title: getCurrency() },
    series: [{ name: 'Net profit after tax', type: 'bar' as const, scenario: 'FC' as const }],
    // The reading guide that used to sit below the chart, as numbered notes on the columns it explains.
    annotations: percentileNotes.value,
    reference: base == null ? undefined : [{ value: base, label: 'AC actual' }],
  }
})
</script>
