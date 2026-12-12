<!--
  Break-Even Overview: No drill-down.
  
  Break-even analysis computes modelled thresholds and volumes based on cost
  structure and sales dynamics. These are projected figures, not GL snapshots,
  and drill-down to account detail would not resolve the break-even math.
-->
<template>
  <div class="space-y-6">
    <div v-if="!data" class="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-4">
      <KpiCard v-for="i in 7" :key="i" label="..." value="" :loading="true" />
    </div>

    <template v-else>
      <StatStrip :items="stripItems" :currency="currency" />

      <div v-if="curveChartConfig" class="rounded-lg border border-outline-gray-1 bg-card p-5">
        <SectionHeader variant="caption" title="Revenue and total cost by revenue level" :hint="`${currency}; the lines cross at break-even revenue`" :level="2" />
        <IntelligenceChart class="mt-3 h-64" :config="curveChartConfig" :value-format="formatCurrency" />
      </div>

      <div v-if="revenueChartConfig || roceChartConfig" class="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
        <div v-if="revenueChartConfig" class="rounded-lg border border-outline-gray-1 bg-card p-5">
          <SectionHeader variant="caption" title="Actual revenue against break-even revenue" :hint="`${currency}; AC actual, PL break-even`" :level="2" />
          <IntelligenceChart class="mt-3 h-64" :config="revenueChartConfig" :value-format="formatCurrency" />
        </div>
        <div v-if="roceChartConfig" class="rounded-lg border border-outline-gray-1 bg-card p-5">
          <SectionHeader variant="caption" title="Return on capital employed against target" hint="%, annualised; AC actual, PL target" :level="2" />
          <IntelligenceChart class="mt-3 h-64" :config="roceChartConfig" :value-format="(v) => fmtPct(v)" />
        </div>
      </div>

      <div v-if="cashData" class="rounded-lg border border-outline-gray-1 bg-card p-5">
        <SectionHeader variant="caption" title="Cash flow break-even" :hint="`Cash in and cash out over the forecast months, ${currency}`" :level="2" />
        <div class="mt-3 grid grid-cols-2 gap-4 md:grid-cols-4">
          <div>
            <p class="text-sm text-ink-gray-7">Break-even month</p>
            <p class="mt-0.5 text-base font-semibold text-ink-gray-9">
              {{ cashData.breakeven_month ? formatMonth(cashData.breakeven_month) : 'Not reached' }}
            </p>
          </div>
          <div>
            <p class="text-sm text-ink-gray-7">Total cash in</p>
            <p class="tnum mt-0.5 text-base font-semibold text-ink-gray-9">{{ formatCurrency(cashData.total_cash_in) }}</p>
          </div>
          <div>
            <p class="text-sm text-ink-gray-7">Total cash out</p>
            <p class="tnum mt-0.5 text-base font-semibold text-ink-gray-9">{{ formatCurrency(cashData.total_cash_out) }}</p>
          </div>
          <div>
            <p class="text-sm text-ink-gray-7">Cash coverage</p>
            <p class="tnum mt-0.5 text-base font-semibold" :class="belowOne(cashData.coverage) ? 'text-neg' : 'text-ink-gray-9'">
              {{ fraction(cashData.coverage) }}
            </p>
            <StatusDot :severity="ragSeverity(cashData.rag)" readiness class="mt-1 text-sm" />
          </div>
        </div>
      </div>

      <div v-if="departments.length" class="overflow-hidden rounded-lg border border-outline-gray-1 bg-card">
        <div class="border-b border-outline-gray-1 px-5 py-4">
          <SectionHeader variant="caption" title="Employee break-even by department" :hint="`Payroll cost in ${currency}; orders as counts`" :level="2" />
          <p v-if="noPayroll" class="mt-1 text-sm text-ink-gray-7">No Salary Slips are posted, so payroll cost, orders needed and coverage are not measured.</p>
        </div>
        <div class="grid grid-cols-1 gap-4 p-5 md:grid-cols-2 lg:grid-cols-4">
          <div
            v-for="dept in departments"
            :key="dept.department"
            class="min-w-0 rounded-lg border border-outline-gray-1 p-4"
          >
            <div class="mb-3 flex items-center justify-between gap-2">
              <h3 class="min-w-0 truncate text-sm font-semibold text-ink-gray-9">{{ dept.department }}</h3>
              <StatusDot v-if="!noPayroll" :severity="ragSeverity(dept.rag)" readiness class="shrink-0 text-sm" />
            </div>
            <div class="space-y-2">
              <div v-if="!noPayroll" class="flex justify-between gap-2 text-sm">
                <span class="text-ink-gray-7">Payroll cost</span>
                <span class="tnum font-medium text-ink-gray-9">{{ formatCurrency(dept.payroll_cost) }}</span>
              </div>
              <div v-if="!noPayroll" class="flex justify-between gap-2 text-sm">
                <span class="text-ink-gray-7">Orders needed</span>
                <span class="tnum font-medium text-ink-gray-9">{{ formatCount(dept.orders_needed) }}</span>
              </div>
              <div class="flex justify-between gap-2 text-sm">
                <span class="text-ink-gray-7">Actual orders</span>
                <span class="tnum font-medium text-ink-gray-9">{{ formatCount(dept.actual_orders) }}</span>
              </div>
              <div v-if="!noPayroll" class="flex justify-between gap-2 text-sm">
                <span class="text-ink-gray-7">Coverage</span>
                <span class="tnum font-medium" :class="belowOne(dept.coverage) ? 'text-neg' : 'text-ink-gray-9'">
                  {{ fraction(dept.coverage) }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div v-if="data.roce || data.irr" class="overflow-hidden rounded-lg border border-outline-gray-1 bg-card">
        <div class="border-b border-outline-gray-1 px-5 py-4">
          <SectionHeader variant="caption" title="Capital efficiency" :level="2" />
        </div>
        <div class="grid grid-cols-1 gap-4 p-5 md:grid-cols-3">
          <div class="rounded-lg border border-outline-gray-1 p-4">
            <p class="text-sm text-ink-gray-7">ROCE (annualised)</p>
            <p class="tnum mt-1 text-2xl font-bold text-ink-gray-9">{{ percent(data.roce?.roce) }}</p>
            <p class="tnum mt-1 text-sm text-ink-gray-7">Target: {{ percent(data.roce?.target) }}</p>
            <StatusDot :severity="ragSeverity(data.roce?.rag)" readiness class="mt-2 text-sm" />
          </div>
          <div class="rounded-lg border border-outline-gray-1 p-4">
            <p class="text-sm text-ink-gray-7">IRR</p>
            <p class="tnum mt-1 text-2xl font-bold text-ink-gray-9">{{ percent(data.irr?.irr) }}</p>
            <p class="mt-1 text-sm text-ink-gray-7">Monthly cash flows</p>
          </div>
          <div class="rounded-lg border border-outline-gray-1 p-4">
            <p class="text-sm text-ink-gray-7">Capital employed</p>
            <p class="tnum mt-1 text-2xl font-bold text-ink-gray-9">{{ formatCurrency(data.roce?.capital_employed) }}</p>
            <p class="tnum mt-1 text-sm text-ink-gray-7">EBIT: {{ formatCurrency(data.roce?.ebit) }}</p>
          </div>
        </div>
      </div>

      <TabSource
        :sources="['Sales Invoice', 'Salary Slip', 'Sales Order', 'Payment Entry', 'ERPNext General Ledger']"
        footnote="Break-even revenue is fixed costs over the contribution margin ratio; cost behaviour is set by the fixed and variable cost centers."
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useCurrency } from '../../composables/useCurrency'
import { ragSeverity } from '../../utils/status'
import KpiCard from '../KpiCard.vue'
import StatStrip, { type StatItem } from '../StatStrip.vue'
import SectionHeader from '../SectionHeader.vue'
import StatusDot from '../StatusDot.vue'
import IntelligenceChart from '../IntelligenceChart.vue'
import TabSource from '../financial/TabSource.vue'
import { themeColor } from '../../utils/chartTheme'
import { fmtPct, formatCount, formatMoney, formatMonth, NO_VALUE } from '../../utils/format'

defineOptions({ name: 'BreakEvenOverviewTab' })

interface CashFlowBreakeven {
  breakeven_month: string | null
  total_cash_in: number
  total_cash_out: number
  coverage: number
  rag: string
}

interface Department {
  department: string
  payroll_cost: number
  orders_needed: number
  actual_orders: number
  coverage: number
  rag: string
}

interface RoceData {
  roce: number
  target: number
  capital_employed: number
  ebit: number
  rag: string
}

interface IrrData {
  irr: number | null
}

interface BreakevenSummary {
  /** False when no fixed/variable cost centers are configured; BE figures are then null. */
  configured?: boolean
  fixed_costs: number
  variable_costs: number
  be_revenue: number | null
  be_qty: number
  actual_revenue: number
  coverage: number | null
  safety_margin: number | null
  rag: string | null
  /** Revenue against total cost from nil to 1.5x the larger of actual and break-even revenue; empty when not configured. */
  curve?: { revenue: number; total_cost: number }[]
  cash_flow_breakeven?: CashFlowBreakeven
  employee_breakeven?: { departments: Department[] }
  roce?: RoceData
  irr?: IrrData
}

const props = defineProps<{ data: BreakevenSummary | null }>()

const currency = useCurrency('')

const cashData = computed<CashFlowBreakeven | null>(() => props.data?.cash_flow_breakeven ?? null)
const departments = computed<Department[]>(() => props.data?.employee_breakeven?.departments ?? [])
// No department carries payroll (no Salary Slips): its cost and the orders it implies are unmeasured, not zero.
const noPayroll = computed(() => departments.value.every(d => !d.payroll_cost))

const stripItems = computed<StatItem[]>(() => {
  const d = props.data
  if (!d) return []
  const actual: StatItem = { label: 'Actual revenue', value: formatCurrency(d.actual_revenue), sublabel: 'Net invoiced sales' }
  // Unconfigured: the server withholds the break-even figures, so only the measured revenue is shown.
  if (d.configured === false) return [actual]
  const coverageRag = d.coverage == null ? 'none' : ragSeverity(d.rag)
  return [
    { label: 'Fixed costs', value: formatCurrency(d.fixed_costs) },
    { label: 'Variable costs', value: formatCurrency(d.variable_costs) },
    {
      label: 'Break-even revenue',
      value: formatCurrency(d.be_revenue),
      sublabel: `Break-even quantity ${formatCount(d.be_qty)}`,
    },
    actual,
    {
      label: 'Coverage',
      value: fraction(d.coverage),
      tone: coverageRag === 'critical' || coverageRag === 'high' ? 'neg' : coverageRag === 'medium' ? 'warn' : undefined,
    },
    { label: 'Safety margin', value: percent(d.safety_margin) },
  ]
})

const formatCurrency = (value: number | null | undefined): string =>
  formatMoney(value, currency.value, { compact: true })

// Revenue and total cost at each revenue level: they cross at break-even revenue (the rule), and the
// gap above it is profit. The server draws the curve from the same fixed/variable split as the break-even figure.
const curveChartConfig = computed(() => {
  const d = props.data
  const curve = d?.curve ?? []
  if (!d || d.configured === false || d.be_revenue == null || curve.length < 2) return null
  return {
    title: '',
    data: curve.map(p => ({ level: formatCurrency(p.revenue), Revenue: p.revenue, 'Total cost': p.total_cost })),
    xAxis: { key: 'level', type: 'category' as const, title: `Revenue level, ${currency.value}` },
    yAxis: { title: currency.value, yMin: 0 },
    series: [
      { name: 'Revenue', type: 'line' as const, color: themeColor('--app-accent') },
      { name: 'Total cost', type: 'line' as const, color: themeColor('--app-neg-fill') },
    ],
    reference: [{ value: d.be_revenue, label: `Break-even ${formatCurrency(d.be_revenue)}` }],
  }
})

// Actual revenue (AC) next to the break-even revenue it is judged against (PL), one scale, zero baseline.
const revenueChartConfig = computed(() => {
  const d = props.data
  if (!d || d.configured === false || d.be_revenue == null) return null
  return {
    title: '',
    data: [{ measure: 'Revenue', AC: d.actual_revenue, PL: d.be_revenue }],
    xAxis: { key: 'measure', type: 'category' as const },
    yAxis: { title: currency.value },
    series: [
      { name: 'AC', type: 'bar' as const, scenario: 'AC' as const },
      { name: 'PL', type: 'bar' as const, scenario: 'PL' as const },
    ],
  }
})

const roceChartConfig = computed(() => {
  const r = props.data?.roce
  if (!r || r.roce == null || r.target == null) return null
  return {
    title: '',
    data: [{ measure: 'ROCE', AC: r.roce, PL: r.target }],
    xAxis: { key: 'measure', type: 'category' as const },
    yAxis: { title: '%' },
    series: [
      { name: 'AC', type: 'bar' as const, scenario: 'AC' as const },
      { name: 'PL', type: 'bar' as const, scenario: 'PL' as const },
    ],
  }
})

/** A 0-1 ratio as a percent; null stays "-" rather than becoming 0.0%. */
const fraction = (value: number | null | undefined): string =>
  value == null ? NO_VALUE : fmtPct(value * 100)

const belowOne = (value: number | null | undefined): boolean => value != null && value < 1

/** A value the server already sends in percent units (ROCE 15.0 = 15%). */
const percent = (value: number | null | undefined): string => fmtPct(value)
</script>
