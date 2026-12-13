<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <IntelligenceDashboardShell
      :title="dashboardTitle(route.name)"
      :unit="unitLine"
      :measure="measureLine"
      :period="periodLine"
      :updated-at="data?.generated_at"
      :loading="loading"
      :refreshing="refreshing"
      :error="error"
      :is-permission-error="isPermissionError"
      :warming="warming"
      :not-implemented="notImplemented"
      :not-implemented-message="notImplementedMessage"
      :has-data="hasData"
      :kpi-count="stripKpis.length || 6"
      subject="executive data"
      permission-hint="Ask an administrator for executive dashboard access."
      @retry="retry"
    >
      <template #actions>
        <IntelligenceDateFilter v-model="selectedPeriod" :options="FISCAL_PERIOD_RANGES" />
        <Button variant="subtle" @click="router.push('/executive-reports')">
          <template #prefix><FileText class="h-4 w-4" /></template>
          Executive reports
        </Button>
        <Button variant="subtle" :disabled="!data" @click="exportData">
          <template #prefix><Download class="h-4 w-4" /></template>
          Export
        </Button>
        <RefreshButton :loading="refreshing" @click="reload" />
      </template>

      <OverviewTemplate
        :brief="brief"
        :as-of="data?.generated_at"
        :kpis="stripKpis"
        :currency="companyCurrency"
        chart-title="Revenue by month"
        :chart-hint="chartHint"
        :exceptions="exceptions"
        exceptions-title="Needs attention"
        exceptions-hint="Metrics that are off or near target, with the target"
        :sources="SOURCES"
        :footnote="footnote"
        :retrieved="data?.generated_at"
        :empty="isEmpty"
      >
        <details v-if="data?.narrative">
          <summary class="cursor-pointer text-ink-gray-8 underline underline-offset-2">Read the summary in words</summary>
          <p class="mt-2 max-w-[70ch] leading-relaxed">{{ data.narrative }}</p>
        </details>

        <template v-if="businessHealth.overall_score != null" #figure>
          <div class="flex min-w-56 flex-col gap-3 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <span class="text-sm font-medium text-ink-gray-7">Health score, 0 to 100</span>
            <span class="tnum text-2xl font-semibold leading-none text-ink-gray-9">
              {{ fmtInt(businessHealth.overall_score) }}
            </span>
            <div class="h-1 overflow-hidden rounded-full bg-surface-gray-2" aria-hidden="true">
              <div class="h-1 rounded-full bg-accent" :style="{ width: `${Math.min(100, Math.max(0, businessHealth.overall_score))}%` }" />
            </div>
            <span v-if="partialCoverage" class="text-sm text-ink-gray-7">{{ partialCoverage }}</span>
          </div>
        </template>

        <template #empty>
          <OverviewEmptyState
            title="No executive figures yet"
            :text="data?.restricted_note || businessHealth.coverage?.summary || 'The executive view fills in once the department dashboards have data.'"
            :steps="['Health score', 'Revenue by month', 'Departments']"
          />
        </template>

        <template v-if="revenueTrendData.length > 1" #chart>
          <div class="flex flex-col gap-3">
            <IntelligenceChart :config="revenueTrendConfig" :value-format="moneyCompact" class="h-72" />
            <div v-for="panel in variancePanels" :key="panel.key" class="flex flex-col gap-1">
              <p class="text-sm text-ink-gray-7">{{ panel.caption }}</p>
              <IntelligenceChart :config="panel.config" :value-format="moneyCompact" class="h-28" />
            </div>
          </div>
        </template>
        <template v-if="revenueTrendData.length > 1" #chart-actions>
          <button type="button" class="text-sm font-medium text-accent-strong underline underline-offset-2" @click="openExecDrill('Revenue', 'revenue_invoices')">
            See the invoices
          </button>
        </template>

        <template #panels>
          <section class="flex min-w-0 flex-col gap-3 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader
              title="Health score by department, 0 to 100"
              variant="caption"
              :level="3"
              :hint="['Mark at 80: green from 80, amber from 60', unscoredHint].filter(Boolean).join('. ')"
            />
            <ul v-if="departmentRows.length" class="divide-y divide-outline-gray-1">
              <li v-for="row in departmentRows" :key="row.key">
                <RouterLink :to="row.to" class="flex min-h-11 items-center gap-3 py-2 text-sm hover:bg-surface-gray-1">
                  <StatusDot :severity="row.severity" dot-only />
                  <span class="min-w-0 flex-1 truncate text-ink-gray-9" :title="row.label">{{ row.label }}</span>
                  <span class="relative h-2 w-24 shrink-0 bg-surface-gray-2" aria-hidden="true">
                    <span class="absolute inset-y-0 left-0 bg-accent" :style="{ width: `${row.width}%` }" />
                    <span class="absolute inset-y-0 left-[80%] w-px bg-ink-gray-9" />
                  </span>
                  <span class="tnum w-8 text-right font-semibold text-ink-gray-9">{{ row.score }}</span>
                </RouterLink>
              </li>
            </ul>
            <p v-else class="text-sm text-ink-gray-7">
              {{ businessHealth.coverage?.summary || data?.restricted_note || 'Not measured' }}
            </p>
          </section>

          <section class="flex min-w-0 flex-col gap-3 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader title="Other metrics on target" variant="caption" :level="3" />
            <ul v-if="strengths.length" class="divide-y divide-outline-gray-1">
              <li v-for="item in strengths" :key="item.key" class="flex items-baseline gap-3 py-2 text-sm">
                <span class="min-w-0 flex-1 text-ink-gray-7">{{ item.label }}</span>
                <span class="tnum font-semibold text-ink-gray-9">{{ item.value }}</span>
              </li>
            </ul>
            <p v-else class="text-sm text-ink-gray-7">{{ stripKpis.length || departmentRows.length ? 'No other metric is on target yet.' : NO_VALUE }}</p>
          </section>

          <section class="flex min-w-0 flex-col gap-3 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader title="Customers" variant="caption" :level="3" />
            <ul v-if="customerRows.length" class="divide-y divide-outline-gray-1">
              <li v-for="kpi in customerRows" :key="kpi.label" class="flex items-center gap-3 py-2 text-sm">
                <StatusDot :severity="ragSeverity(kpi.rag_status)" dot-only />
                <span class="min-w-0 flex-1 text-ink-gray-7">{{ kpi.label }}</span>
                <span class="tnum font-semibold text-ink-gray-9">{{ formatKpiValue(kpi.value, kpi.format) }}</span>
              </li>
            </ul>
            <p v-else class="text-sm text-ink-gray-7">Customer data is unavailable.</p>
            <RouterLink to="/revenue-customers-intelligence" class="mt-auto inline-flex min-h-6 items-center text-sm font-medium text-accent-strong underline underline-offset-2">
              Open Revenue &amp; Customers
            </RouterLink>
          </section>

          <section class="flex min-w-0 flex-col gap-3 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader title="Operations and people" variant="caption" :level="3" />
            <ul v-if="operationRows.length" class="divide-y divide-outline-gray-1">
              <li v-for="kpi in operationRows" :key="kpi.label" class="text-sm">
                <button
                  v-if="kpi.key && EXEC_DRILL_BY_KPI_KEY[kpi.key]"
                  type="button"
                  class="flex min-h-11 w-full items-center gap-3 py-2 text-left hover:bg-surface-gray-1"
                  @click="openExecDrill(kpi.label, EXEC_DRILL_BY_KPI_KEY[kpi.key as string])"
                >
                  <StatusDot :severity="ragSeverity(kpi.rag_status)" dot-only />
                  <span class="min-w-0 flex-1 text-ink-gray-7">{{ kpi.label }}</span>
                  <span class="tnum font-semibold text-ink-gray-9">{{ formatKpiValue(kpi.value, kpi.format) }}</span>
                </button>
                <div v-else class="flex items-center gap-3 py-2">
                  <StatusDot :severity="ragSeverity(kpi.rag_status)" dot-only />
                  <span class="min-w-0 flex-1 text-ink-gray-7">{{ kpi.label }}</span>
                  <span class="tnum font-semibold text-ink-gray-9">{{ formatKpiValue(kpi.value, kpi.format) }}</span>
                </div>
              </li>
            </ul>
            <p v-else class="text-sm text-ink-gray-7">Operations data is unavailable.</p>
            <p v-if="mfgUnavailable" class="text-sm text-ink-gray-7">
              Manufacturing has no workstation or work order records, so it has no figures here.
            </p>
            <RouterLink to="/inventory-intelligence" class="mt-auto inline-flex min-h-6 items-center text-sm font-medium text-accent-strong underline underline-offset-2">
              Open Inventory
            </RouterLink>
          </section>
        </template>
      </OverviewTemplate>
    </IntelligenceDashboardShell>

    <IntelligenceDrillDown
      v-model:show="drillDown.show.value"
      :title="drillDown.title.value"
      :columns="drillDown.columns.value"
      :rows="drillDown.rows.value"
      :loading="drillDown.loading.value"
      :error="drillDown.error.value"
      :is-permission-error="drillDown.isPermissionError.value"
      :total="drillDown.total.value"
      :page="drillDown.page.value"
      @next-page="drillDown.nextPage()"
      @prev-page="drillDown.prevPage()"
      @close="drillDown.close()"
      @retry="drillDown.retry()"
    />
  </div>
</template>

<script setup lang="ts">
defineOptions({ name: 'ExecutiveDashboard' })
import { ref, computed, watch } from 'vue'
import { Download, FileText } from 'lucide-vue-next'
import { Button } from 'frappe-ui'
import IntelligenceDateFilter from '../components/IntelligenceDateFilter.vue'
import { FISCAL_PERIOD_RANGES } from '../utils/dateRangePresets'
import { useRoute, useRouter } from 'vue-router'
import { useDrillDown } from '../composables/useDrillDown'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import IntelligenceChart from '../components/IntelligenceChart.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'
import OverviewEmptyState from '../components/OverviewEmptyState.vue'
import { RouterLink } from 'vue-router'
import RefreshButton from '../components/RefreshButton.vue'
import SectionHeader from '../components/SectionHeader.vue'
import StatusDot from '../components/StatusDot.vue'
import type { Brief } from '../components/TabBrief.vue'
import type { StatItem } from '../components/StatStrip.vue'
import type { AttentionItem } from '../components/AttentionList.vue'
import { dashboardTitle } from '../helpers/dashboards'
import { scoreSeverity, ragSeverity } from '../utils/status'
import { fmtInt, fmtMoney, fmtPct, fmtSigned, formatCount, NO_VALUE } from '../utils/format'

/** One KPI leaf produced by `_kpi()` (executive_intelligence.py). */
interface ExecutiveKpi {
  /** Set by `validRows` from the payload key; not sent by the server. */
  key?: string
  label: string
  value: number | null
  format: string
  target?: number | null
  rag_status?: 'green' | 'amber' | 'red'
  variance_pct?: number
  variance_points?: number
  variance_ratio?: number
  variance_weeks?: number
  variance_turns?: number
  error?: string
  status?: string
  direction?: 'higher_is_better' | 'lower_is_better' | 'neutral'
  note?: string
  skus_out?: number
  skus_total?: number
  net_change?: number
}
type KpiBlock = Record<string, ExecutiveKpi | undefined>

interface ExecutiveAlert {
  priority: string
  domain?: string
  /** Absent on payloads cached before the severity vocabulary was unified. */
  severity?: string
  department: string
  message: string
  rag_status: string
}

interface BusinessHealthScore {
  overall_score: number | null
  overall_rag: string
  department_scores: Record<string, number>
  score_breakdown: { excellent: number; good: number; needs_attention: number }
  coverage?: {
    summary: string
    scored_count: number
    total_count: number
    weight_pct: number
    scored_departments: string[]
    unavailable_departments: string[]
  }
}

interface ExecutiveTrends {
  revenue?: number[]
  /** Sum of `revenue[]` (trailing-12-month window), computed server-side. */
  revenue_12m?: number
  /** ISO month labels (`YYYY-MM`) corresponding to `revenue[]`. */
  revenue_months?: string[]
  /** Same days one year earlier, aligned to `revenue_months`; null = no invoices that month. */
  revenue_py?: (number | null)[]
  /** Submitted Income Budgets spread over the same days, aligned to `revenue_months`; null = no Budget covers the month. */
  revenue_plan?: (number | null)[]
  sales_growth?: number[]
  new_hires_per_month?: number[]
  oee?: number[]
  customer_activity_change?: number[]
  stock_outflow_index?: number[]
}

interface ExecutiveSummaryData {
  period?: string
  /** ISO window of the selected period (`_period_window`). */
  period_start?: string
  period_end?: string
  company?: string
  generated_at?: string
  currency?: string
  kpis?: Record<string, KpiBlock>
  alerts?: ExecutiveAlert[]
  /** Green KPIs with a target to beat, classified by the server. */
  strengths?: Array<{ key: string; domain: string; label: string; value: number; format?: string }>
  narrative?: string | null
  business_health_score?: BusinessHealthScore | null
  trends?: ExecutiveTrends | null
  restricted_note?: string
}

const route = useRoute()
const router = useRouter()

const EXEC_ENDPOINT = 'nakhoda.api.intelligence.executive.get_executive_detail'
const drillDown = useDrillDown()

/** KPI key in the payload -> the detail metric its rows come from. Keyed by id, not matched on the label. */
const EXEC_DRILL_BY_KPI_KEY: Record<string, string> = {
  headcount: 'active_employees',
}

function openExecDrill(title: string, metric: string) {
  drillDown.open(EXEC_ENDPOINT, title, { metric })
}

const selectedPeriod = ref('YTD')
const companyCurrency = ref<string | null>(null)
const periodParams = computed(() => ({ period: selectedPeriod.value }))

const {
  data,
  loading,
  refreshing,
  error,
  isPermissionError,
  warming,
  notImplemented,
  notImplementedMessage,
  hasData,
  reload,
  retry,
} = useIntelligenceDashboard<ExecutiveSummaryData>({
  url: 'nakhoda.api.intelligence.executive.get_executive_summary',
  params: periodParams,
  cache: 'executive-dashboard',
})

const businessHealth = computed<Partial<BusinessHealthScore>>(
  () => data.value?.business_health_score || {},
)
const alerts = computed<ExecutiveAlert[]>(() => data.value?.alerts || [])
const kpis = computed<Record<string, KpiBlock>>(() => data.value?.kpis || {})
const trends = computed<ExecutiveTrends>(() => (data.value?.trends || {}) as ExecutiveTrends)

watch(
  () => data.value?.currency,
  (currency) => { if (currency) companyCurrency.value = currency },
)

const criticalAlerts = computed(() => alerts.value.filter((a) => a.rag_status === 'red'))
const watchAlerts = computed(() => alerts.value.filter((a) => a.rag_status === 'amber'))

/** Every KPI leaf by label, so an alert can say what it is measured against. */
const kpiByLabel = computed(() => {
  const map = new Map<string, ExecutiveKpi>()
  for (const block of Object.values(kpis.value)) {
    for (const k of Object.values(block ?? {})) {
      if (k && typeof k === 'object' && k.label) map.set(k.label, k)
    }
  }
  return map
})

// The strip: the KPIs the executive judges the business by, in priority order.
// Only a KPI with a real value and a real (non-zero) target is eligible, so a bare
// number never appears. The first six that qualify are shown; the rest are backups.
const STRIP_CANDIDATES: Array<[string, string]> = [
  ['financial', 'cash_runway'],
  ['financial', 'net_margin'],
  ['sales', 'growth_rate'],
  ['sales', 'profit_margin'],
  ['sales', 'fulfillment_rate'],
  ['risk', 'aggregate_risk'],
  ['customer', 'quote_conversion'],
  ['customer', 'health_score'],
]
const RAG_NOTE = { green: 'On target', amber: 'Near target', red: 'Off target' } as const

const stripEntries = computed(() => {
  const out: Array<{ key: string; kpi: ExecutiveKpi }> = []
  for (const [domain, name] of STRIP_CANDIDATES) {
    const k = kpis.value[domain]?.[name]
    if (k && typeof k === 'object' && !k.error && k.value != null && k.target) out.push({ key: `${domain}-${name}`, kpi: k })
  }
  return out.slice(0, 6)
})

const stripKpis = computed<StatItem[]>(() =>
  stripEntries.value.map(({ kpi }) => ({
    label: kpi.label,
    value: formatKpiValue(kpi.value, kpi.format),
    target: `${formatKpiValue(kpi.target, kpi.format)}${kpi.direction === 'lower_is_better' ? ' or lower' : ''}`,
    delta: planVariance(kpi),
    deltaBasis: 'PL' as const,
    deltaUnit: kpi.format === 'percentage' ? ('pp' as const) : ('%' as const),
    higherIsBetter: kpi.direction !== 'lower_is_better',
    neutral: kpi.direction === 'neutral',
    sublabel: kpi.rag_status ? RAG_NOTE[kpi.rag_status] : undefined,
    tone: kpi.rag_status === 'red' ? 'neg' : kpi.rag_status === 'amber' ? 'warn' : undefined,
  })),
)

// Exceptions are what the verdict (count) and the strip (figures) do not already say:
// an alert about a KPI that sits in the strip is dropped here.
const exceptions = computed<AttentionItem[]>(() => {
  const inStrip = new Set(stripEntries.value.map((e) => e.kpi.label))
  return [...criticalAlerts.value, ...watchAlerts.value]
    .filter((a) => !inStrip.has(a.message.split(' at ')[0]))
    .map((a) => {
      const kpi = kpiByLabel.value.get(a.message.split(' at ')[0])
      const to = alertDeptRoute(a.department)
      return {
        severity: a.severity || ragSeverity(a.rag_status),
        text: `${a.department}: ${a.message}`,
        consequence: kpi?.target ? `Target ${formatKpiValue(kpi.target, kpi.format)}` : undefined,
        link: to ? { label: `Open ${a.department.toLowerCase()}`, to } : undefined,
      }
    })
})

// The server says which KPIs are strengths; recomputing it here from rag_status
// is what once listed a 56% stockout rate as a strength. Ones already in the strip are not repeated.
const strengths = computed(() => {
  const inStrip = new Set(stripEntries.value.map((e) => e.key))
  return (data.value?.strengths ?? [])
    .filter((s) => !inStrip.has(s.key))
    .map((s) => ({ key: s.key, label: s.label, value: formatKpiValue(s.value, s.format ?? '') }))
})

/** Plan variance: percentage points for percent KPIs, percent of target otherwise. Null when the target is 0. */
function planVariance(kpi: ExecutiveKpi): number | null {
  if (kpi.value == null || !kpi.target) return null
  return kpi.format === 'percentage' ? kpi.value - kpi.target : ((kpi.value - kpi.target) / Math.abs(kpi.target)) * 100
}

/** Every KPI that has a value and a non-zero target, with its shortfall (positive = worse than target). */
const targeted = computed(() =>
  [...kpiByLabel.value.values()]
    .filter((k) => !k.error && k.value != null && k.target)
    .map((k) => {
      const gap = (k.value as number) - (k.target as number)
      const worse = k.direction === 'lower_is_better' ? gap : k.direction === 'neutral' ? 0 : -gap
      return { kpi: k, shortfall: worse / Math.abs(k.target as number) }
    }),
)

// The verdict names the metrics furthest from target with their figures, so a reader can check it.
const brief = computed<Brief | null>(() => {
  if (!data.value) return null
  const crit = criticalAlerts.value.length
  const watch = watchAlerts.value.length
  const off = targeted.value.filter((t) => t.kpi.rag_status && t.kpi.rag_status !== 'green' && t.shortfall > 0).sort((a, b) => b.shortfall - a.shortfall)
  const named = off.slice(0, 2).map(({ kpi }) => `${kpi.label} ${formatKpiValue(kpi.value, kpi.format)} (target ${formatKpiValue(kpi.target, kpi.format)})`)
  const total = targeted.value.length
  const onTarget = targeted.value.filter((t) => t.kpi.rag_status === 'green').length
  const headline = named.length
    ? `${named.join(' and ')} ${named.length === 1 ? 'is' : 'are'} off target; ${onTarget} of ${total} metrics with a target are on target.`
    : total
      ? `All ${total} metrics with a target are on target.`
      : businessHealth.value.coverage?.summary || 'No metric has a target to compare with.'
  return { severity: crit ? (criticalAlerts.value[0].severity || 'critical') : watch ? 'medium' : 'none', headline }
})

/** The IBCS page descriptor: who, what, when. */
const unitLine = computed(() => data.value?.company || undefined)
const measureLine = computed(() => `Health score, key metrics and revenue in ${companyCurrency.value ?? 'company currency'}`)
const periodLine = computed(() => {
  const d = data.value
  const range = d?.period_start && d?.period_end ? `${d.period_start}..${d.period_end}` : selectedPeriod.value
  return stripKpis.value.length ? `${range}, actual and plan (targets)` : range
})
const SOURCES = ['GL Entry', 'Sales Invoice', 'Stock Ledger Entry', 'Purchase Order', 'Employee', 'Work Order']
const footnote = computed(() =>
  [
    'Health score is the weighted mean of department scores, 0 to 100: Finance 25%, Sales 20%, Customers 15%, Operations 12%, People 10%, Manufacturing 10%, Risk 8%. A department averages its metrics, scoring green 100, amber 70 and red 30.',
    'Revenue excludes tax and is net of credit notes.',
    'Targets are built-in defaults of this dashboard, not set by the company.',
    hasPy.value ? 'Prior year is the same days one year earlier.' : '',
    hasPlan.value ? 'Plan is the submitted Budgets on income accounts, spread over the same days.' : '',
    partialCoverage.value ? `${partialCoverage.value}.` : '',
  ].filter(Boolean).join(' '),
)

/** The health score is a weighted mean over the departments that have data; say when some do not. */
const partialCoverage = computed(() => {
  const cov = businessHealth.value.coverage
  return cov && cov.scored_count < cov.total_count ? `From ${cov.scored_count} of ${cov.total_count} departments` : ''
})
const unscoredHint = computed(() => {
  const missing = businessHealth.value.coverage?.unavailable_departments ?? []
  return missing.length ? `Not scored: ${missing.map((d) => DEPT_LABEL[d] ?? d).join(', ')}` : undefined
})

const chartHint = computed(() =>
  trends.value.revenue_12m != null ? `Trailing 12 months, total ${fmtMoney(trends.value.revenue_12m, companyCurrency.value, { compact: true })}` : 'Trailing 12 months',
)
const isEmpty = computed(
  () =>
    !!data.value &&
    businessHealth.value.overall_score == null &&
    !stripKpis.value.length &&
    revenueTrendData.value.length <= 1 &&
    !exceptions.value.length,
)

const departmentRows = computed(() =>
  Object.entries(businessHealth.value.department_scores ?? {})
    .map(([key, score]) => ({
      key,
      label: DEPT_LABEL[key] ?? key,
      to: departmentRoutes[key] ?? '/executive-dashboard',
      score: fmtInt(score),
      raw: Number(score),
      width: Math.min(100, Math.max(0, Number(score))),
      severity: scoreSeverity(Number(score), { good: 80, warn: 60 }),
    }))
    .sort((a, b) => a.raw - b.raw),
)

/** KPI leaves that hold a real figure (no error, no missing value). */
function validRows(block: KpiBlock | undefined, skipGreen = false): ExecutiveKpi[] {
  return Object.entries(block ?? {})
    .filter(([, k]) => !!k && typeof k === 'object' && !(k as ExecutiveKpi).error && (k as ExecutiveKpi).value != null && !(skipGreen && (k as ExecutiveKpi).rag_status === 'green'))
    .map(([key, k]) => ({ ...(k as ExecutiveKpi), key }))
}
const customerRows = computed(() => (blockOk('customer') ? validRows(kpis.value.customer) : []))
const operationRows = computed(() => [
  ...(blockOk('operations') ? validRows(kpis.value.operations) : []),
  ...(blockOk('hr') ? validRows(kpis.value.hr, true) : []),
])

/** True when a KPI block is a real data block (not the _unavailable() sentinel). */
function blockOk(domain: string): boolean {
  const b = kpis.value[domain] as Record<string, unknown> | undefined
  return !!b && !b.error && b.status !== 'unavailable'
}

/** True when manufacturing returned the no-data sentinel. */
const mfgUnavailable = computed(() => {
  const b = kpis.value.manufacturing as Record<string, unknown> | undefined
  return !!b && b.status === 'unavailable'
})

const revenueTrendData = computed(() => {
  const values = trends.value.revenue ?? []
  // Without month labels the bars cannot be read, so no chart (payloads cached before the labels existed).
  const months = trends.value.revenue_months ?? []
  return values
    .map((v, i) => ({
      month: months[i],
      Revenue: v,
      'Prior year': trends.value.revenue_py?.[i] ?? null,
      Plan: trends.value.revenue_plan?.[i] ?? null,
    }))
    .filter((r) => r.month)
})
const hasPy = computed(() => revenueTrendData.value.some((r) => r['Prior year'] != null))
const hasPlan = computed(() => revenueTrendData.value.some((r) => r.Plan != null))

/** Money in the shared compact form, so every label on the page reads `mKES 19.5`. */
const moneyCompact = (v: number) => fmtMoney(v, companyCurrency.value, { compact: true })

// IBCS overlapped columns: the narrow dark actual sits in front of the wide plan (else prior-year)
// column. With both, prior year is a light line.
const revenueSeries = computed(() => [
  ...(hasPlan.value
    ? [{ name: 'Plan', type: 'bar' as const, scenario: 'PL' as const }]
    : hasPy.value
      ? [{ name: 'Prior year', type: 'bar' as const, scenario: 'PY' as const }]
      : []),
  {
    name: 'Revenue',
    type: 'bar' as const,
    scenario: 'AC' as const,
    overlay: hasPlan.value || hasPy.value,
    annotate: ['peak', 'latest'] as ('peak' | 'latest')[],
  },
  ...(hasPlan.value && hasPy.value ? [{ name: 'Prior year', type: 'line' as const, scenario: 'PY' as const }] : []),
])

const VARIANCE_BASES = [
  { key: 'Prior year' as const, name: 'Change on prior year', caption: 'Revenue minus prior year, same days', short: 'prior year' },
  { key: 'Plan' as const, name: 'Change on plan', caption: 'Revenue minus plan', short: 'plan' },
]

/** Revenue minus the basis, month by month; null where either side is missing. */
function gapsAgainst(key: 'Prior year' | 'Plan') {
  return revenueTrendData.value.map((r) => {
    const base = r[key]
    return { month: r.month, base, delta: base == null ? null : r.Revenue - base }
  })
}

const signedMoney = (d: number) => `${d < 0 ? '-' : '+'}${moneyCompact(Math.abs(d))}`

/** Variance bars under the main chart, one per basis that exists. */
const variancePanels = computed(() =>
  VARIANCE_BASES.filter((b) => revenueTrendData.value.some((r) => r[b.key] != null)).map((b) => ({
    key: b.key,
    caption: b.caption,
    config: {
      title: '',
      data: gapsAgainst(b.key).map((g) => ({ month: g.month, [b.name]: g.delta })),
      xAxis: { key: 'month', type: 'category' as const },
      yAxis: { title: '' },
      series: [{ name: b.name, type: 'bar' as const, variance: 'up-good' as const }],
    },
  })),
)

// The biggest shortfall and gain against each basis, numbered under the chart.
const revenueAnnotations = computed(() => {
  const out: { x: string; text: string; series: string }[] = []
  for (const b of VARIANCE_BASES) {
    const gaps = gapsAgainst(b.key).filter((g): g is typeof g & { base: number; delta: number } => g.delta != null)
    if (!gaps.length) continue
    const worst = gaps.reduce((a, c) => (c.delta < a.delta ? c : a))
    const best = gaps.reduce((a, c) => (c.delta > a.delta ? c : a))
    const say = (kind: string, g: typeof worst) =>
      `${kind} ${b.short}: ${g.month}, ${signedMoney(g.delta)}${g.base ? ` (${fmtSigned((g.delta / Math.abs(g.base)) * 100)})` : ''}`
    if (worst.delta < 0) out.push({ x: worst.month, text: say('Largest shortfall against', worst), series: 'Revenue' })
    if (best.delta > 0) out.push({ x: best.month, text: say('Largest gain on', best), series: 'Revenue' })
  }
  return out
})

const revenueTrendConfig = computed(() => ({
  title: '',
  data: revenueTrendData.value,
  xAxis: { key: 'month', type: 'category' as const },
  yAxis: { title: '', yMin: 0 },
  series: revenueSeries.value,
  annotations: revenueAnnotations.value,
}))

const departmentRoutes: Record<string, string> = {
  financial: '/financial-intelligence',
  sales: '/revenue-customers-intelligence',
  customer: '/revenue-customers-intelligence',
  operations: '/inventory-intelligence',
  risk: '/risk-intelligence',
  hr: '/hr-intelligence',
  manufacturing: '/manufacturing-intelligence',
}

// Alert.department values are _DOMAIN_LABELS-capitalised (People, Operations, …)
const DEPT_LABEL_TO_KEY: Record<string, string> = {
  Financial: 'financial',
  Sales: 'sales',
  Customer: 'customer',
  Operations: 'operations',
  Risk: 'risk',
  People: 'hr',
  HR: 'hr',
  Manufacturing: 'manufacturing',
}

function alertDeptRoute(dept: string): string {
  return departmentRoutes[DEPT_LABEL_TO_KEY[dept] ?? dept.toLowerCase()] ?? ''
}

const DEPT_LABEL: Record<string, string> = {
  financial: 'Finance',
  sales: 'Sales',
  customer: 'Customers',
  operations: 'Operations',
  risk: 'Risk',
  hr: 'People',
  manufacturing: 'Manufacturing',
}

function formatKpiValue(value: number | null | undefined, format: string): string {
  if (value === null || value === undefined) return NO_VALUE
  switch (format) {
    case 'currency':
      return fmtMoney(value, companyCurrency.value, { compact: true })
    case 'percentage':
      return fmtPct(value)
    case 'decimal':
      return formatCount(value, { decimals: Number.isInteger(value) ? 0 : 1 })
    case 'ratio':
      return `${formatCount(value, { decimals: 1 })}:1`
    case 'risk_score':
      return `${fmtInt(value)}/100`
    default:
      return fmtInt(value)
  }
}

function exportData() {
  const dataStr = JSON.stringify(data.value, null, 2)
  const dataUri = 'data:application/json;charset=utf-8,' + encodeURIComponent(dataStr)
  const link = document.createElement('a')
  link.setAttribute('href', dataUri)
  link.setAttribute('download', `executive_dashboard_${selectedPeriod.value}_${new Date().toISOString().split('T')[0]}.json`)
  link.click()
}
</script>
