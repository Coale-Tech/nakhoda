<!--
  13-Week Rolling Cash Flow Forecast: No drill-down.
  
  The forecast is a model output for future weeks (week-by-week projected
  inflows and outflows), not a historical GL snapshot. Account drill-down
  would not resolve the forecast's underlying logic.
-->
<template>
  <div class="space-y-6">
    <div v-if="!data" class="flex flex-col items-center justify-center py-12 text-ink-gray-6">
      <CalendarDays class="h-12 w-12 mb-4 text-ink-gray-5" />
      <p class="text-lg font-medium text-ink-gray-8">No 13-week forecast data</p>
      <p class="text-sm text-ink-gray-6">No forecast was returned for this company and period.</p>
    </div>

    <template v-else>
      <div class="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <SectionHeader variant="caption" title="13-week rolling cash flow forecast" :level="2"
            hint="Current week plus the next 12 weeks: projected inflows and outflows by week" />
        </div>
        <div class="flex items-center gap-4">
          <FormControl
            label="Minimum cash threshold"
            type="number"
            :model-value="threshold"
            placeholder="0"
            @update:model-value="(v) => { threshold = Number(v) || 0; saveThreshold() }"
          />
        </div>
      </div>

      <StatStrip :items="stripItems" :currency="currency" />

      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Weekly flows and closing balance" :hint="`${currency}; AC actual weeks, FC projected weeks`" :level="2" />
        <div v-if="chartData" class="mt-4">
          <ThirteenWeekChart :data="chartData" :threshold="threshold" />
        </div>
        <div v-else class="h-80 flex items-center justify-center text-ink-gray-6">
          No data available for chart
        </div>
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
          <CashFlowScenarioPanel :scenarios="scenariosProp" />
        </div>
        <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
          <CashFlowVariancePanel :variance="varianceProp" />
        </div>
      </div>

      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <div>
          <SectionHeader variant="caption" title="Weekly cash flow detail" :hint="`${currency}, compact; outflows are negative`" :level="2" />
          <div class="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-ink-gray-7">
            <span class="font-medium">Column shading</span>
            <span class="flex items-center gap-2"><span class="h-4 w-4 rounded border border-outline-gray-2 bg-surface-gray-1" aria-hidden="true"></span>Actual</span>
            <span class="flex items-center gap-2"><span class="h-4 w-4 rounded border border-outline-gray-2 bg-surface-gray-2" aria-hidden="true"></span>Current week</span>
            <span class="flex items-center gap-2"><span class="h-4 w-4 rounded border border-outline-gray-2 bg-card" aria-hidden="true"></span>Forecast</span>
            <span class="flex items-center gap-2 text-neg"><span class="h-4 w-4 rounded-sm bg-surface-red-5" aria-hidden="true"></span>Closing balance below threshold</span>
          </div>
        </div>
        <ScrollX class="mt-4" label="Weekly cash flow detail">
          <List
            :columns="weekColumns"
            class="list-row-px-3 w-full"
            :style="{ minWidth: `${12 + displayWeeks.length * 7}rem` }"
            aria-label="Weekly cash flow detail"
          >
            <ListHeader class="!h-auto min-h-12 bg-surface-gray-1">
              <ListHeaderCell class="sticky left-0 z-10 self-stretch bg-surface-gray-1">Category</ListHeaderCell>
              <ListHeaderCell
                v-for="week in displayWeeks"
                :key="'h-' + week.week_number"
                :class="['flex-col justify-center self-stretch text-center', getWeekHeaderClass(week)]"
              >
                <div>{{ week.week_label }}</div>
                <div class="font-normal text-ink-gray-7">{{ formatDateShort(week.week_start) }}</div>
              </ListHeaderCell>
            </ListHeader>

            <ListRow class="min-h-10 bg-surface-gray-1">
              <ListCell class="sticky left-0 self-stretch bg-surface-gray-1 py-2 text-sm font-medium text-ink-gray-9">
                Opening balance
              </ListCell>
              <ListCell
                v-for="week in displayWeeks"
                :key="'ob-' + week.week_number"
                :class="['justify-end self-stretch py-2 text-sm font-medium tabular-nums text-ink-gray-9', getWeekCellClass(week)]"
              >
                {{ fmtCompact(week.opening_balance) }}
              </ListCell>
            </ListRow>

            <ListRow
              class="min-h-11"
              :aria-expanded="expandedSections.inflows"
              @click="toggleSection('inflows')"
            >
              <ListCell class="sticky left-0 self-stretch bg-card py-2 text-sm font-semibold text-ink-gray-8">
                <div class="flex items-center gap-2">
                  <ChevronDown
                    :class="[
                      'h-4 w-4 text-ink-gray-5 transition-transform motion-reduce:transition-none',
                      expandedSections.inflows ? '' : '-rotate-90',
                    ]"
                  />
                  <!-- icon dropped -->
                  Total inflows
                </div>
              </ListCell>
              <ListCell
                v-for="week in displayWeeks"
                :key="'ti-' + week.week_number"
                :class="['justify-end self-stretch py-2 text-sm font-semibold tabular-nums text-ink-gray-8', getWeekCellClass(week)]"
              >
                {{ fmtCompact(week.inflows?.total ?? null) }}
              </ListCell>
            </ListRow>
            <template v-if="expandedSections.inflows">
              <ListRow class="min-h-8 bg-surface-gray-1">
                <ListCell class="sticky left-0 self-stretch bg-surface-gray-1 py-1.5 pl-6 text-sm text-ink-gray-7">
                  Receivable collections
                </ListCell>
                <ListCell
                  v-for="week in displayWeeks"
                  :key="'ar-' + week.week_number"
                  class="justify-end py-1.5 text-sm tabular-nums text-ink-gray-7"
                >
                  {{ fmtCompact(week.inflows?.ar_collections ?? null) }}
                </ListCell>
              </ListRow>
              <ListRow class="min-h-8 bg-surface-gray-1">
                <ListCell class="sticky left-0 self-stretch bg-surface-gray-1 py-1.5 pl-6 text-sm text-ink-gray-7">
                  Other receipts
                </ListCell>
                <ListCell
                  v-for="week in displayWeeks"
                  :key="'or-' + week.week_number"
                  class="justify-end py-1.5 text-sm tabular-nums text-ink-gray-7"
                >
                  {{ fmtCompact(week.inflows?.other_receipts ?? null) }}
                </ListCell>
              </ListRow>
            </template>

            <ListRow
              class="min-h-11"
              :aria-expanded="expandedSections.outflows"
              @click="toggleSection('outflows')"
            >
              <ListCell class="sticky left-0 self-stretch bg-card py-2 text-sm font-semibold text-ink-gray-8">
                <div class="flex items-center gap-2">
                  <ChevronDown
                    :class="[
                      'h-4 w-4 text-ink-gray-5 transition-transform motion-reduce:transition-none',
                      expandedSections.outflows ? '' : '-rotate-90',
                    ]"
                  />
                  <!-- icon dropped -->
                  Total outflows
                </div>
              </ListCell>
              <ListCell
                v-for="week in displayWeeks"
                :key="'to-' + week.week_number"
                :class="['justify-end self-stretch py-2 text-sm font-semibold tabular-nums text-ink-gray-8', getWeekCellClass(week)]"
              >
                {{ fmtCompact(negate(week.outflows?.total)) }}
              </ListCell>
            </ListRow>
            <template v-if="expandedSections.outflows">
              <ListRow class="min-h-8 bg-surface-gray-1">
                <ListCell class="sticky left-0 self-stretch bg-surface-gray-1 py-1.5 pl-6 text-sm text-ink-gray-7">
                  Payable payments
                </ListCell>
                <ListCell
                  v-for="week in displayWeeks"
                  :key="'ap-' + week.week_number"
                  class="justify-end py-1.5 text-sm tabular-nums text-ink-gray-7"
                >
                  {{ fmtCompact(negate(week.outflows?.ap_payments)) }}
                </ListCell>
              </ListRow>
              <ListRow class="min-h-8 bg-surface-gray-1">
                <ListCell class="sticky left-0 self-stretch bg-surface-gray-1 py-1.5 pl-6 text-sm text-ink-gray-7">
                  Payroll
                </ListCell>
                <ListCell
                  v-for="week in displayWeeks"
                  :key="'pr-' + week.week_number"
                  class="justify-end py-1.5 text-sm tabular-nums text-ink-gray-7"
                >
                  {{ fmtCompact(negate(week.outflows?.payroll)) }}
                </ListCell>
              </ListRow>
              <ListRow class="min-h-8 bg-surface-gray-1">
                <ListCell class="sticky left-0 self-stretch bg-surface-gray-1 py-1.5 pl-6 text-sm text-ink-gray-7">
                  Operating expenses
                </ListCell>
                <ListCell
                  v-for="week in displayWeeks"
                  :key="'oe-' + week.week_number"
                  class="justify-end py-1.5 text-sm tabular-nums text-ink-gray-7"
                >
                  {{ fmtCompact(negate(week.outflows?.operating_expenses)) }}
                </ListCell>
              </ListRow>
              <ListRow class="min-h-8 bg-surface-gray-1">
                <ListCell class="sticky left-0 self-stretch bg-surface-gray-1 py-1.5 pl-6 text-sm text-ink-gray-7">
                  Taxes
                </ListCell>
                <ListCell
                  v-for="week in displayWeeks"
                  :key="'tx-' + week.week_number"
                  class="justify-end py-1.5 text-sm tabular-nums text-ink-gray-7"
                >
                  {{ fmtCompact(negate(week.outflows?.taxes)) }}
                </ListCell>
              </ListRow>
            </template>

            <ListRow class="min-h-10 border-t-2 border-outline-gray-2">
              <ListCell class="sticky left-0 self-stretch bg-card py-2 text-sm font-semibold text-ink-gray-9">
                Net cash flow
              </ListCell>
              <ListCell
                v-for="week in displayWeeks"
                :key="'nf-' + week.week_number"
                class="justify-end self-stretch py-2 text-sm font-semibold tabular-nums text-ink-gray-9"
                :class="getWeekCellClass(week)"
              >
                {{ fmtCompact(week.net_flow) }}
              </ListCell>
            </ListRow>

            <ListRow class="min-h-12 bg-surface-gray-2">
              <ListCell class="sticky left-0 self-stretch bg-surface-gray-2 py-3 text-sm font-bold text-ink-gray-9">
                Closing balance
              </ListCell>
              <ListCell
                v-for="week in displayWeeks"
                :key="'cb-' + week.week_number"
                :class="[
                  'flex-col items-end justify-center self-stretch py-3 text-sm font-bold tabular-nums',
                  week.below_threshold ? 'text-neg' : 'text-ink-gray-9',
                  getWeekCellClass(week, true),
                ]"
              >
                {{ fmtCompact(week.closing_balance) }}
                <StatusDot v-if="week.below_threshold" severity="high" label="Low" class="mt-1" />
              </ListCell>
            </ListRow>

            <!-- Variance Row (for actual weeks) -->
            <ListRow v-if="hasVariance" class="min-h-10 bg-surface-gray-1">
              <ListCell class="sticky left-0 self-stretch bg-surface-gray-1 py-2 text-sm font-medium text-ink-gray-8">
                ΔFC (actual less forecast)
              </ListCell>
              <ListCell
                v-for="week in displayWeeks"
                :key="'var-' + week.week_number"
                class="justify-end py-2 text-sm tabular-nums"
              >
                <template v-if="week.variance">
                  <span :class="deltaInk(week.variance.net)">
                    {{ week.variance.net >= 0 ? '+' : '' }}{{ fmtCompact(week.variance.net) }}
                  </span>
                </template>
                <span v-else class="text-ink-gray-7">-</span>
              </ListCell>
            </ListRow>
          </List>
        </ScrollX>
      </div>

      <div
        v-if="data?.payroll_detection?.detected"
        class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6"
      >
        <h3 class="flex items-center gap-2 mb-2 text-sm font-semibold text-ink-gray-9">
          <!-- icon dropped -->
          Auto-detected payroll schedule
        </h3>
        <div class="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
          <div>
            <span class="text-ink-gray-7">Frequency:</span>
            <span class="ml-2 font-medium text-ink-gray-9 capitalize">{{ data.payroll_detection.frequency }}</span>
          </div>
          <div>
            <span class="text-ink-gray-7">Typical amount:</span>
            <span class="ml-2 font-medium text-ink-gray-9">{{ formatCurrency(data.payroll_detection.typical_amount) }}</span>
          </div>
          <div>
            <span class="text-ink-gray-7">Next payroll:</span>
            <span class="ml-2 font-medium text-ink-gray-9">{{ formatDate(data.payroll_detection.next_date) }}</span>
          </div>
          <div>
            <span class="text-ink-gray-7">Confidence:</span>
            <span class="ml-2 font-medium text-ink-gray-9">{{ data.payroll_detection.confidence == null ? NO_VALUE : `${Math.round(data.payroll_detection.confidence * 100)}%` }}</span>
          </div>
        </div>
      </div>

      <TabSource
        :sources="['Bank and cash accounts (ERPNext General Ledger)', 'Sales Invoice', 'Purchase Invoice', 'Payment Entry', 'Salary Slip']"
        footnote="AC: weeks already closed. FC: projection from open receivables and payables, detected payroll and average operating expenses."
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useCurrency } from '../../composables/useCurrency'
import { FormControl } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow } from 'frappe-ui/list'
import { CalendarDays, ChevronDown } from 'lucide-vue-next'
import { deltaInk } from '../../utils/status'
import { fmtCompact, formatDate, formatDateShort, formatMoney, NO_VALUE } from '../../utils/format'
import ThirteenWeekChart from './ThirteenWeekChart.vue'
import CashFlowScenarioPanel from './CashFlowScenarioPanel.vue'
import CashFlowVariancePanel from './CashFlowVariancePanel.vue'
import ScrollX from '../financial/ScrollX.vue'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import StatusDot from '../StatusDot.vue'
import SectionHeader from '../SectionHeader.vue'
import TabSource from '../financial/TabSource.vue'
import { ThirteenWeekData, ThirteenWeekRow } from './types'

/** Chart week with inflows/outflows required; ThirteenWeekRow has them optional (shell skips sub-fields). */
interface ChartWeekData extends ThirteenWeekRow {
  inflows: NonNullable<ThirteenWeekRow['inflows']>
  outflows: NonNullable<ThirteenWeekRow['outflows']>
}

/** Mirror of CashFlowScenarioPanel's expected scenarios prop shape. */
interface ScenarioPanelData {
  base_ending_balance: number
  base_min_balance: number
  threshold: number
  scenarios: { id: string; name: string; description: string; type: string; icon: string; impact: number; ending_balance: number; min_balance: number; risk_level: string; weeks_below_threshold: number }[]
  quick_actions: { action: string; description: string; priority: string; potential_impact: number }[]
}

/** Mirror of CashFlowVariancePanel's expected variance prop shape. */
interface VariancePanelData {
  has_variance_data: boolean
  weeks_analyzed: number
  summary?: { inflow_forecast_accuracy: number; outflow_forecast_accuracy: number; total_net_variance: number; total_inflow_variance: number; total_outflow_variance: number }
  insights?: { type: string; title: string; category: string; description: string; recommendation: string }[]
  weekly_details?: { week_number: number; week_label: string; inflow_variance: number; inflow_variance_pct: number; outflow_variance: number; outflow_variance_pct: number; net_variance: number }[]
}

interface Props {
  data: ThirteenWeekData | null
}

const props = defineProps<Props>()

const currency = useCurrency('')

const threshold = ref(0)
const expandedSections = ref({ inflows: false, outflows: false })

onMounted(() => {
  const savedThreshold = localStorage.getItem('cashflow_threshold')
  if (savedThreshold) {
    threshold.value = parseFloat(savedThreshold)
  } else if (props.data?.min_cash_threshold) {
    threshold.value = props.data.min_cash_threshold
  }
})

watch(
  () => props.data?.min_cash_threshold,
  (newVal) => {
    if (newVal && !localStorage.getItem('cashflow_threshold')) {
      threshold.value = newVal
    }
  },
)

// The server flags weeks against the threshold it was computed with; the input
// above changes it, so the flags are re-derived here to follow what is typed.
const displayWeeks = computed(() => {
  if (!props.data?.weeks) return []
  return props.data.weeks
    .filter((w) => w.week_number >= 0)
    .map((w) => ({ ...w, below_threshold: w.closing_balance < threshold.value }))
})

const hasVariance = computed(() => props.data?.weeks?.some((w) => w.variance))
const weeksBelowThreshold = computed(() => displayWeeks.value.filter((w) => w.below_threshold).length)

// Category label column, then one equal track per displayed week.
const weekColumns = computed(() => ['11rem', ...displayWeeks.value.map(() => 'minmax(6.5rem,1fr)')])
const hasThresholdWarning = computed(() => weeksBelowThreshold.value > 0)
const isMinBalanceCritical = computed(() => {
  const minBalance = props.data?.summary?.minimum_balance
  return minBalance != null && minBalance < threshold.value
})

const stripItems = computed<StatItem[]>(() => {
  const s = props.data?.summary
  const minWeek = s?.minimum_balance_week
  return [
    { label: 'Opening balance', amount: props.data?.opening_balance, sublabel: props.data?.current_cash_basis },
    { label: 'Total inflows', amount: s?.total_inflows },
    { label: 'Total outflows', amount: s?.total_outflows },
    { label: 'Ending cash', amount: s?.ending_cash },
    {
      label: 'Minimum balance',
      amount: s?.minimum_balance,
      sublabel: minWeek != null ? `Week ${minWeek}` : undefined,
      tone: isMinBalanceCritical.value ? 'neg' : undefined,
    },
    { label: 'Weeks below threshold', value: weeksBelowThreshold.value, tone: hasThresholdWarning.value ? 'neg' : undefined },
  ]
})

const chartData = computed(() => {
  if (!props.data?.weeks) return null
  // ThirteenWeekRow types inflows/outflows optional; ThirteenWeekChart requires them.
  // All API rows carry both; cast once at this chart boundary.
  return { weeks: displayWeeks.value as unknown as ChartWeekData[], threshold: threshold.value }
})

// scenarios boundary: unknown in shared type, passed through from shell.
const scenariosProp = computed(() => props.data?.scenarios as unknown as ScenarioPanelData | null | undefined)
// variance_analysis boundary: same pass-through pattern.
const varianceProp = computed(() => props.data?.variance_analysis as unknown as VariancePanelData | null | undefined)

const toggleSection = (section: 'inflows' | 'outflows') => {
  expandedSections.value[section] = !expandedSections.value[section]
}

const saveThreshold = () => {
  localStorage.setItem('cashflow_threshold', threshold.value.toString())
}

const getWeekHeaderClass = (week: { is_current: boolean; is_actual: boolean }) => {
  if (week.is_current) return 'text-ink-gray-9 font-bold bg-surface-gray-2'
  if (week.is_actual) return 'text-ink-gray-8 bg-surface-gray-1'
  return 'text-ink-gray-6'
}

const getWeekCellClass = (week: { is_current: boolean; is_actual: boolean; below_threshold: boolean }, isClosing = false) => {
  const classes: string[] = []
  if (week.is_current) {
    classes.push('bg-surface-gray-2')
  } else if (week.is_actual) {
    classes.push('bg-surface-gray-1')
  }
  // Below-threshold closing cells get a subtle surface tint; text already handles severity
  if (isClosing && week.below_threshold) {
    classes.push('bg-surface-gray-2')
  }
  return classes.join(' ')
}

const formatCurrency = (value: number | null | undefined) => formatMoney(value, currency.value)

// Flows print as negatives; a missing flow stays missing instead of becoming 0.
const negate = (v: number | null | undefined) => (v == null ? null : v === 0 ? 0 : -v)
</script>
