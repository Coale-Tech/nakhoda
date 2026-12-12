<script setup lang="ts">
defineOptions({ name: 'ManufacturingIntelligence' })
import { ref, computed, onMounted, watch } from 'vue'
import { Tabs } from 'frappe-ui'
import { Factory } from 'lucide-vue-next'
import { useRoute } from 'vue-router'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { apiCall } from '../helpers/api'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import { scoreSeverity, prioritySeverity, type Severity } from '../utils/status'
import { formatCount, formatPercent, fmtSigned, NO_VALUE } from '../utils/format'
import { dashboardTitle } from '../helpers/dashboards'
import { useDrillDown } from '../composables/useDrillDown'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import KpiCard from '../components/KpiCard.vue'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import RefreshButton from '../components/RefreshButton.vue'
import SectionHeader from '../components/SectionHeader.vue'
import type { Brief } from '../components/TabBrief.vue'
import InsightBanner from '../components/InsightBanner.vue'
import type { AttentionItem } from '../components/AttentionList.vue'
import type { StatItem } from '../components/StatStrip.vue'
import StatusDot from '../components/StatusDot.vue'
import OverviewEmptyState from '../components/OverviewEmptyState.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'
import TabActions from '../components/TabActions.vue'
import IntelligenceChart from '../components/IntelligenceChart.vue'
import type { AxisChartConfig } from '../utils/chartConfig'

// ─── Payload interfaces (confirmed against insights/ml/manufacturing_intelligence.py) ───

interface OeeAnalysis {
  oee_score_pct?: number
  availability_pct?: number
  performance_pct?: number
  quality_pct?: number
  oee_rating?: string
  benchmark_comparison?: string
  /** Note shown when OEE is partial (availability/quality missing). */
  oee_data_note?: string
  /** Set instead of all other fields when there is no data at all. */
  message?: string
}

interface ProductionMetrics {
  total_work_orders?: number
  completed_orders?: number
  open_work_orders?: number
  pending_material_requests?: number
  completion_rate_pct?: number
  total_production_qty?: number
  planned_production_qty?: number
  quantity_achievement_pct?: number
  /** Latest month against the month before, in percent. */
  monthly_growth_rate?: number
  production_health?: string
  production_health_severity?: string
}

interface EfficiencyMetrics {
  average_efficiency_pct?: number
  efficiency_variance?: number
  efficiency_std_dev?: number
  consistency_rating?: string
  best_workstation?: string
  worst_workstation?: string
  efficiency_trend?: string
}

interface CapacityUtilization {
  overall_utilization_pct?: number
  available_capacity_pct?: number
  available_capacity_hours?: number
  capacity_constrained_stations?: number
  underutilized_stations?: number
  capacity_planning_status?: string
}

interface BottleneckRow {
  workstation?: string
  name?: string
  utilization_pct?: number
  load_pct?: number
  severity?: string
  improvement_potential?: number
}

interface BottleneckAnalysis {
  bottleneck_count?: number
  bottlenecks?: BottleneckRow[]
  priority_bottleneck?: string
  total_improvement_hours?: number
}

/** Workstation row from `_analyze_workstations` (insights/ml/manufacturing_intelligence.py).
 *  `utilization_pct`/`status` are always null: they require a workstation
 *  capacity (available hours) source that isn't wired in yet (see
 *  `capacity_data_note` on the parent section). `job_count`/`worked_hours`
 *  are real, from Job Card `actual_operating_time`. */
interface WorkstationRow {
  workstation?: string
  job_count?: number
  worked_hours?: number
  utilization_pct?: number | null
  status?: string | null
}

interface WorkstationPerformanceSection {
  workstation_count?: number
  workstation_performance?: WorkstationRow[]
  top_performer?: string
  bottom_performer?: string
}

/** Recommendation item from _generate_manufacturing_recommendations.
 *  Python returns: priority, category, title, description, actions[].
 *  Template also uses recommendation / impact / action / timeframe as optional fallbacks. */
interface ManufacturingRecommendation {
  priority?: string
  category?: string
  title?: string
  description?: string
  actions?: string[]
  recommendation?: string  // [INFERENCE] not in Python source; template uses as fallback for title
  impact?: string          // [INFERENCE] not in Python source; guarded by v-if
  action?: string          // [INFERENCE] not in Python source; guarded by v-if
  timeframe?: string       // [INFERENCE] not in Python source; guarded by v-if
}

/** Top-level payload for nakhoda.api.intelligence.manufacturing.get_manufacturing_overview */
interface ManufacturingPayload {
  period?: string
  /** Window the figures cover, as ISO dates. */
  period_start?: string
  period_end?: string
  /** Companies the figures cover. */
  companies?: string[]
  generated_at?: string
  production_metrics?: ProductionMetrics
  oee_analysis?: OeeAnalysis
  quality_metrics?: Record<string, unknown>
  efficiency_metrics?: EfficiencyMetrics
  capacity_utilization?: CapacityUtilization
  workstation_performance?: WorkstationPerformanceSection
  bottleneck_analysis?: BottleneckAnalysis
  cost_analysis?: Record<string, unknown>
  production_forecast?: Record<string, unknown>
  maintenance_insights?: Record<string, unknown>
  recommendations?: ManufacturingRecommendation[]
  raw_data?: Record<string, unknown>
  tab_briefs?: Record<string, Brief>
}

/** One forecast month from `_forecast_production`: `month` is an ISO month, or the offset 1..3 when the last actual month is unknown. */
interface ForecastPoint {
  month?: string | number
  forecasted_quantity?: number
  confidence?: string
}

/** Payload for nakhoda.api.intelligence.manufacturing.get_production_forecast (returns _forecast_production() dict). */
interface ProductionForecastData {
  current_monthly_avg?: number
  trend_direction?: string
  /** Units per month (not a percentage). */
  monthly_change_qty?: number
  quarterly_forecast?: ForecastPoint[]
  forecast_reliability?: string
  message?: string
  error?: string
}

/** OEE benchmark. It judges OEE only: completion, efficiency and capacity have their own references. */
const OEE_BENCHMARK_PCT = 85
const OEE_WARN_PCT = 65
/** Utilization at or above this is overload; below it is the normal operating range. */
const OVERLOAD_PCT = 90

const route = useRoute()
const drillDown = useDrillDown()
const MFG_ENDPOINT = 'nakhoda.api.intelligence.manufacturing.get_manufacturing_detail'

const productionForecast = ref<ProductionForecastData>({})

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
} =
  useIntelligenceDashboard<ManufacturingPayload>({
    url: 'nakhoda.api.intelligence.manufacturing.get_manufacturing_overview',
    cache: 'manufacturing-intelligence',
  })

const tabIndex = ref(0)
const ALL_TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'oee', label: 'OEE analysis' },
  { id: 'capacity', label: 'Capacity' },
  { id: 'forecast', label: 'Production forecast' },
  { id: 'recommendations', label: 'Recommendations' },
]
const noWorkOrders = computed(() => data.value?.production_metrics?.total_work_orders === 0)
// With no Work Orders the OEE, capacity and forecast tabs have nothing to show but
// "not measured", which the Overview already says once. Recommendations stay while there are any.
const tabs = computed(() =>
  ALL_TABS.filter((t) =>
    noWorkOrders.value
      ? t.id === 'overview' || (t.id === 'recommendations' && (data.value?.recommendations?.length ?? 0) > 0)
      : true,
  ).map((t, value) => ({ ...t, value })),
)
watch(() => tabs.value.length, (n) => { if (tabIndex.value >= n) tabIndex.value = 0 })
const activeTab = computed(() => tabs.value[tabIndex.value]?.id ?? 'overview')
const tabBriefs = computed(() => data.value?.tab_briefs ?? {})
const noteOf = (section: unknown) => (section as { message?: string } | undefined)?.message
const productionGaps = computed(() =>
  [
    { title: 'OEE', note: noteOf(data.value?.oee_analysis) },
    { title: 'Capacity', note: noteOf(data.value?.capacity_utilization) },
    { title: 'Bottlenecks', note: noteOf(data.value?.bottleneck_analysis) },
    { title: 'Production forecast', note: noteOf(data.value?.production_forecast) },
    { title: 'Quality', note: (data.value?.quality_metrics as { quality_data_note?: string } | undefined)?.quality_data_note },
    { title: 'Recommendations', note: data.value?.recommendations?.length ? undefined : 'No recommendations generated yet.' },
  ].filter((s): s is { title: string; note: string } => !!s.note),
)

const oeeAnalysis = computed(() => data.value?.oee_analysis ?? ({} as OeeAnalysis))
const productionMetrics = computed(() => data.value?.production_metrics ?? ({} as ProductionMetrics))
const capacityUtilization = computed(() => data.value?.capacity_utilization ?? ({} as CapacityUtilization))
const bottleneckAnalysis = computed(() => data.value?.bottleneck_analysis ?? ({} as BottleneckAnalysis))
const efficiencyMetrics = computed(() => data.value?.efficiency_metrics ?? ({} as EfficiencyMetrics))
const workstationPerformance = computed(
  () => data.value?.workstation_performance?.workstation_performance ?? ([] as WorkstationRow[]),
)
const recommendations = computed(() => data.value?.recommendations ?? ([] as ManufacturingRecommendation[]))

/** Recommendations rows with derived stable keys for the list rows. */
const mfgRecRows = computed(() =>
  recommendations.value.map((rec, index) => ({ ...rec, key: `r${index}` }))
)

/** Recommendations columns.
 *
 *  Bound to the fields `_generate_manufacturing_recommendations`
 *  (insights/ml/manufacturing_intelligence.py:526) actually emits:
 *  `priority`, `category`, `title`, `description`, `actions[]`. The old card
 *  markup also rendered `impact` / `action` / `timeframe`, which no backend
 *  path produces -- as columns those would be a permanent row of "-", so the
 *  emitted `description` and `actions` take their place instead.
 */
const mfgRecsColumns = [
  { label: 'Priority', key: 'priority', width: 0.9 },
  {
    label: 'Category',
    key: 'category',
    width: 1.2,
    getLabel: ({ row }: { row: ManufacturingRecommendation }) => row.category ?? NO_VALUE,
  },
  {
    label: 'Recommendation',
    key: 'recommendation',
    width: 2.4,
    getLabel: ({ row }: { row: ManufacturingRecommendation }) =>
      row.recommendation ?? row.title ?? NO_VALUE,
  },
  {
    label: 'Detail',
    key: 'description',
    width: 2.8,
    getLabel: ({ row }: { row: ManufacturingRecommendation }) => row.description ?? NO_VALUE,
  },
  {
    label: 'Next step',
    key: 'action',
    width: 2.6,
    getLabel: ({ row }: { row: ManufacturingRecommendation }) =>
      row.action ?? (row.actions?.length ? row.actions.join(' · ') : NO_VALUE),
  },
]

/** One shrinkable `fr` track per column, weighted by its `width`. */
const mfgRecsTracks = mfgRecsColumns.map((c) => `minmax(0,${c.width}fr)`)

interface MonthlyTrendRow { month: string; planned_qty: number; produced_qty: number }

/** Monthly trend rows from raw_data (planned/produced per month; `month` is ISO `YYYY-MM`). */
const monthlyTrend = computed<MonthlyTrendRow[]>(() =>
  (data.value?.raw_data?.monthly_trend as MonthlyTrendRow[] | undefined) ?? []
)

// ─── Page descriptor (who, what, when) and sources ───

const unitLabel = computed(() => data.value?.companies?.join(', ') || undefined)
const periodLabel = computed(() => {
  const d = data.value
  return d?.period_start && d?.period_end ? `${d.period_start}..${d.period_end} PL and AC` : `${d?.period ?? 'YTD'} PL and AC`
})
const SOURCES = ['ERPNext Work Order', 'ERPNext Job Card', 'ERPNext Workstation', 'ERPNext Material Request']
const FOOTNOTE =
  `Quantities are in Work Order units. OEE = availability x performance x quality. Utilization = worked hours / available hours; ${OVERLOAD_PCT}% and above is overload.`
const retrieved = computed(() => data.value?.generated_at?.slice(0, 10) ?? '')

// ─── Overview: strip, quantity chart, variance chart ───

/** OEE is judged against its own benchmark; no other measure borrows it. */
function oeeSeverity(score: number | undefined): Severity {
  return scoreSeverity(score, { good: OEE_BENCHMARK_PCT, warn: OEE_WARN_PCT, higherIsBetter: true })
}

function oeeTone(score: number | undefined): StatItem['tone'] {
  const sev = oeeSeverity(score)
  return sev === 'high' || sev === 'critical' ? 'neg' : sev === 'medium' ? 'warn' : sev === 'low' ? 'pos' : undefined
}

/** Red only for overload. The operating range and headroom are not good or bad, so they carry no colour. */
function utilizationSeverity(pct: number | null | undefined): Severity {
  return pct !== undefined && pct !== null && !Number.isNaN(pct) && pct >= OVERLOAD_PCT ? 'critical' : 'none'
}

function utilizationLabel(pct: number | null | undefined): string {
  if (pct === undefined || pct === null || Number.isNaN(pct)) return 'Not measured'
  return pct >= OVERLOAD_PCT ? 'Overloaded' : 'Within capacity'
}

const kpis = computed<StatItem[]>(() => {
  const pm = productionMetrics.value
  const util = capacityUtilization.value.overall_utilization_pct
  return [
    {
      label: 'OEE',
      percent: oeeAnalysis.value.oee_score_pct,
      sublabel: oeeAnalysis.value.oee_rating || undefined,
      tone: oeeTone(oeeAnalysis.value.oee_score_pct),
      target: OEE_BENCHMARK_PCT,
    },
    { label: 'Quantity produced vs plan', percent: pm.quantity_achievement_pct, target: 100 },
    {
      label: 'Work orders completed',
      percent: pm.completion_rate_pct,
      sublabel: pm.total_work_orders != null ? `${formatCount(pm.completed_orders)} of ${formatCount(pm.total_work_orders)}` : undefined,
      target: 100,
    },
    {
      label: 'Capacity utilization',
      percent: util,
      tone: utilizationSeverity(util) === 'critical' ? 'neg' : undefined,
      target: OVERLOAD_PCT,
      sublabel: 'Overload limit',
    },
  ]
})

/** What the payload says is not measured yet, once, instead of on every tab. */
const setupItems = computed<AttentionItem[]>(() => {
  const items: AttentionItem[] = productionGaps.value
    .filter((g) => g.title !== 'Recommendations')
    .map((g) => ({ severity: 'none', text: g.title, consequence: g.note }))
  if (!items.length && oeeAnalysis.value.oee_score_pct == null) {
    items.push({
      severity: 'none',
      text: 'Workstation capacity not configured',
      consequence: 'OEE, utilization and efficiency need available hours set for each workstation.',
    })
  }
  if (!monthlyTrend.value.length) {
    items.push({ severity: 'none', text: 'No monthly production quantities recorded in this period' })
  }
  return items
})

/** The server's one-sentence production verdict. */
const verdict = computed<Brief | null>(() =>
  productionMetrics.value.production_health
    ? { severity: productionMetrics.value.production_health_severity ?? 'none', headline: productionMetrics.value.production_health }
    : null,
)

/** Plan (PL) as an outline behind actual (AC), one bar per month. */
const productionChartConfig = computed<AxisChartConfig>(() => ({
  data: monthlyTrend.value.map((r) => ({ month: r.month, Plan: r.planned_qty, Actual: r.produced_qty })),
  title: '',
  xAxis: { key: 'month', type: 'category' },
  yAxis: { title: 'Quantity, units', yMin: 0 },
  series: [
    { name: 'Plan', type: 'bar', scenario: 'PL', echartOptions: { barGap: '-100%' } },
    { name: 'Actual', type: 'bar', scenario: 'AC', echartOptions: { barGap: '-100%' } },
  ],
}))

/** dPL: actual minus plan on the same scale, over-production desirable. */
const planVarianceChartConfig = computed<AxisChartConfig>(() => ({
  data: monthlyTrend.value.map((r) => ({ month: r.month, dPL: r.produced_qty - r.planned_qty })),
  title: '',
  xAxis: { key: 'month', type: 'category' },
  yAxis: { title: 'dPL, units' },
  series: [{ name: 'dPL', type: 'bar', variance: 'up-good', showDataLabels: true }],
}))

const signedUnits = (v: number) => fmtSigned(v, { unit: '', digits: 0 })

// ─── OEE tab ───

const oeeNotes = [
  { label: 'Availability', note: 'Actual run time vs planned production time' },
  { label: 'Performance', note: 'Actual speed vs ideal speed' },
  { label: 'Quality', note: 'Good units vs total units produced' },
]

/** Availability, performance, quality and OEE on one 0-100 scale. */
const oeeChartConfig = computed<AxisChartConfig>(() => {
  const o = oeeAnalysis.value
  const rows = [
    { measure: 'Availability', Actual: o.availability_pct },
    { measure: 'Performance', Actual: o.performance_pct },
    { measure: 'Quality', Actual: o.quality_pct },
    { measure: 'OEE', Actual: o.oee_score_pct },
  ].filter((r) => r.Actual != null)
  return {
    data: rows,
    title: '',
    xAxis: { key: 'measure', type: 'category' },
    yAxis: { title: '%', yMin: 0, yMax: 100 },
    swapXY: true,
    reference: [{ value: OEE_BENCHMARK_PCT, label: `OEE benchmark ${OEE_BENCHMARK_PCT}%` }],
    series: [{ name: 'Actual', type: 'bar', scenario: 'AC', showDataLabels: true }],
  }
})
const hasOeeParts = computed(() => (oeeChartConfig.value.data as unknown[]).length > 0)

/** OEE rating string ('World Class' / 'Good' / etc.) to Severity.
 *  `oee_rating` is null whenever the backend can't compute it (this site:
 *  always, since availability/quality aren't sourced yet -- see
 *  manufacturing_intelligence.py `_calculate_oee`). Null must map to 'none':
 *  defaulting to 'high' painted an honest "not measured" stub as a red
 *  "Not Rated" alert on every load. */
function oeeRatingSeverity(rating: string | undefined): Severity {
  if (!rating) return 'none'
  if (['World Class', 'Excellent'].includes(rating)) return 'low'
  if (['Good', 'Average'].includes(rating)) return 'medium'
  return 'high'
}

/** Worked hours per workstation, longest first. Utilization is never measured, so it is not drawn. */
const workstationRows = computed(() =>
  [...workstationPerformance.value]
    .filter((ws) => ws.worked_hours != null)
    .sort((a, b) => (b.worked_hours ?? 0) - (a.worked_hours ?? 0))
    .slice(0, 15),
)
const workstationJobs = computed(() => workstationPerformance.value.reduce((n, ws) => n + (ws.job_count ?? 0), 0))
const workstationChartConfig = computed<AxisChartConfig>(() => ({
  data: workstationRows.value.map((ws) => ({ workstation: ws.workstation, 'Worked hours': ws.worked_hours })),
  title: '',
  xAxis: { key: 'workstation', type: 'category' },
  yAxis: { title: 'Worked hours', yMin: 0 },
  swapXY: true,
  series: [{ name: 'Worked hours', type: 'bar', scenario: 'AC', showDataLabels: true }],
}))

// ─── Capacity tab ───

/** Bottleneck rows that carry a load figure, heaviest first. */
const bottleneckRows = computed(() =>
  (bottleneckAnalysis.value.bottlenecks ?? [])
    .map((b) => ({ workstation: b.workstation || b.name || NO_VALUE, load: b.utilization_pct ?? b.load_pct }))
    .sort((a, b) => (b.load ?? 0) - (a.load ?? 0)),
)
const bottleneckChartConfig = computed<AxisChartConfig>(() => ({
  data: bottleneckRows.value.filter((b) => b.load != null).map((b) => ({ workstation: b.workstation, Load: b.load })),
  title: '',
  xAxis: { key: 'workstation', type: 'category' },
  yAxis: { title: 'Load, % of capacity', yMin: 0, yMax: 100 },
  swapXY: true,
  reference: [{ value: OVERLOAD_PCT, label: `Overload limit ${OVERLOAD_PCT}%` }],
  series: [{ name: 'Load', type: 'bar', scenario: 'AC', showDataLabels: true }],
}))
const hasBottleneckLoad = computed(() => bottleneckRows.value.some((b) => b.load != null))
const utilizationPct = computed(() => capacityUtilization.value.overall_utilization_pct)

// ─── Forecast tab ───

const capitalise = (s: string | undefined) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : NO_VALUE)

const forecastFacts = computed(() => {
  const f = productionForecast.value
  if (f.current_monthly_avg == null) return []
  return [
    { label: 'Average monthly output', value: `${formatCount(f.current_monthly_avg)} units` },
    { label: 'Trend', value: capitalise(f.trend_direction) },
    { label: 'Change per month', value: `${fmtSigned(f.monthly_change_qty, { unit: '', digits: 1 })} units` },
    { label: 'Reliability', value: capitalise(f.forecast_reliability) },
  ]
})

const forecastPoints = computed<ForecastPoint[]>(() =>
  Array.isArray(productionForecast.value.quarterly_forecast)
    ? productionForecast.value.quarterly_forecast.filter((p) => p && typeof p.forecasted_quantity === 'number')
    : [],
)

/** Last six actual months (AC) followed by the forecast months (FC), one bar per month. */
const forecastChartConfig = computed<AxisChartConfig>(() => ({
  data: [
    ...monthlyTrend.value.slice(-6).map((r) => ({ month: r.month, Actual: r.produced_qty })),
    ...forecastPoints.value.map((p, i) => ({
      month: typeof p.month === 'string' ? p.month : `FC +${p.month ?? i + 1}`,
      Forecast: p.forecasted_quantity,
    })),
  ],
  title: '',
  xAxis: { key: 'month', type: 'category' },
  yAxis: { title: 'Quantity, units', yMin: 0 },
  stacked: true,
  series: [
    { name: 'Actual', type: 'bar', scenario: 'AC', showDataLabels: true },
    { name: 'Forecast', type: 'bar', scenario: 'FC', showDataLabels: true },
  ],
}))

async function loadForecast() {
  try {
    // Python get_production_forecast() returns the forecast dict directly, not {forecast: ...}
    const result = await apiCall<ProductionForecastData>('nakhoda.api.intelligence.manufacturing.get_production_forecast')
    productionForecast.value = result
  } catch (e) {
    console.error('Error loading production forecast:', e)
  }
}

function refreshAll() {
  reload()
  loadForecast()
}

onMounted(() => {
  loadForecast()
})
</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <IntelligenceDashboardShell
      :title="dashboardTitle(route.name)"
      :unit="unitLabel"
      measure="Production quantity in units, OEE and capacity utilization in %"
      :period="periodLabel"
      :updated-at="data?.generated_at"
      :loading="loading"
      :refreshing="refreshing"
      :error="error"
      :is-permission-error="isPermissionError"
      :warming="warming"
      :not-implemented="notImplemented"
      :not-implemented-message="notImplementedMessage"
      :has-data="hasData"
      subject="manufacturing data"
      permission-hint="Ask an administrator for Work Order and BOM read access."
      :kpi-count="4"
      @retry="retry"
    >
      <template #actions>
        <RefreshButton :loading="refreshing" @click="refreshAll" />
      </template>

      <div class="flex min-w-0 flex-col gap-6 p-4 md:p-6">
        <Tabs v-if="tabs.length > 1" v-model="tabIndex" :tabs="tabs" />

        <!-- One key message per tab: the overview hero, or the tab's own brief (the production verdict when it has none). -->
        <OverviewTemplate
          v-if="activeTab === 'overview'"
          :brief="verdict"
          :as-of="data?.generated_at"
          :kpis="kpis"
          :exceptions="setupItems"
          exceptions-title="Not measured yet"
          chart-title="Production quantity by month"
          :chart-hint="`Quantity in units, PL and AC, ${periodLabel}`"
          :empty="noWorkOrders"
          :sources="SOURCES"
          :footnote="FOOTNOTE"
          :retrieved="retrieved"
        >
          <!-- No Work Orders: the hero states the zero once; the empty state says what fills this page and how to get there. -->
          <template #empty>
            <OverviewEmptyState
              :icon="Factory"
              title="No production to measure yet"
              text="OEE, capacity, efficiency and the production forecast are calculated from Work Orders and workstation Job Cards. There are none on this site, so no figure is shown."
              :steps="[
                'Create a BOM for an item you make',
                'Create and submit a Work Order for it',
                'Complete it with a Manufacture stock entry',
                'Set available hours on each workstation',
              ]"
              :action="{ label: 'Open Work Orders in ERPNext', href: '/app/work-order' }"
            />
          </template>
          <template v-if="monthlyTrend.length > 0" #chart>
            <IntelligenceChart class="h-72" :config="productionChartConfig" />
            <p class="text-xs text-ink-gray-7">Actual minus plan, dPL in units</p>
            <IntelligenceChart class="h-40" :config="planVarianceChartConfig" :value-format="signedUnits" />
          </template>
          <template #panels>
            <section class="min-w-0 space-y-3 lg:col-span-2">
              <SectionHeader title="Work orders and requests" hint="Counts. Open a figure for its records." :level="2" />
              <div class="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <KpiCard
                  label="Completed work orders"
                  variant="tile"
                  :value="productionMetrics.completed_orders"
                  :sublabel="`of ${formatCount(productionMetrics.total_work_orders)}`"
                  :clickable="true"
                  @click="drillDown.open(MFG_ENDPOINT, 'Work Orders', { metric: 'completed_work_orders' })"
                />
                <KpiCard
                  label="Pending material requests"
                  variant="tile"
                  :value="productionMetrics.pending_material_requests"
                  :severity="(productionMetrics.pending_material_requests ?? 0) > 0 ? 'medium' : undefined"
                  sublabel="Awaiting action"
                  :clickable="true"
                  @click="drillDown.open(MFG_ENDPOINT, 'Pending Material Requests', { metric: 'material_requests' })"
                />
                <KpiCard
                  label="Efficiency"
                  variant="tile"
                  :percent="efficiencyMetrics.average_efficiency_pct"
                  :sublabel="efficiencyMetrics.consistency_rating || undefined"
                />
              </div>
            </section>
          </template>
        </OverviewTemplate>

        <div v-if="activeTab === 'oee'" class="flex min-w-0 flex-col gap-6">
          <InsightBanner :brief="tabBriefs.oee ?? verdict" />
          <TabActions :actions="tabBriefs.oee?.actions" />
          <div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4">
              <SectionHeader
                title="OEE and its components"
                :hint="`%, one scale, benchmark ${OEE_BENCHMARK_PCT}%, ${periodLabel}`"
                variant="caption"
                :level="2"
              />
              <StatusDot
                v-if="oeeAnalysis.oee_rating"
                class="mt-2"
                :severity="oeeRatingSeverity(oeeAnalysis.oee_rating)"
                :label="oeeAnalysis.oee_rating"
              />
              <IntelligenceChart
                v-if="hasOeeParts"
                class="mt-4 h-64"
                :config="oeeChartConfig"
                :value-format="(v) => formatPercent(v)"
              />
              <p v-else class="mt-4 text-sm text-ink-gray-7">{{ oeeAnalysis.message ?? 'OEE is not measured yet.' }}</p>
              <dl class="mt-4 space-y-1 text-sm text-ink-gray-7">
                <div v-for="row in oeeNotes" :key="row.label">
                  <dt class="inline font-semibold text-ink-gray-9">{{ row.label }}: </dt>
                  <dd class="inline">{{ row.note }}</dd>
                </div>
              </dl>
              <p v-if="oeeAnalysis.oee_data_note" class="mt-3 text-sm text-ink-gray-7">{{ oeeAnalysis.oee_data_note }}</p>
            </section>

            <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4">
              <SectionHeader
                title="Worked hours by workstation"
                :hint="`Hours, longest first, ${formatCount(workstationJobs)} jobs, ${periodLabel}`"
                variant="caption"
                :level="2"
              />
              <IntelligenceChart
                v-if="workstationRows.length > 0"
                class="mt-4"
                :style="{ height: `${Math.max(12, workstationRows.length * 2.25)}rem` }"
                :config="workstationChartConfig"
                :value-format="(v) => formatCount(v, { decimals: 1 })"
              />
              <p v-else class="mt-4 text-sm text-ink-gray-7">No workstation data available.</p>
              <p class="mt-3 text-sm text-ink-gray-7">
                Utilization per workstation is not measured: it needs available hours set on each workstation.
              </p>
            </section>
          </div>
        </div>

        <div v-if="activeTab === 'capacity'" class="flex min-w-0 flex-col gap-6">
          <InsightBanner :brief="tabBriefs.capacity ?? verdict" />
          <TabActions :actions="tabBriefs.capacity?.actions" />
          <div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4">
              <SectionHeader
                title="Capacity used"
                :hint="`%, overload limit ${OVERLOAD_PCT}%, ${periodLabel}`"
                variant="caption"
                :level="2"
              />
              <div class="mt-4 space-y-3">
                <div class="flex items-baseline justify-between gap-3">
                  <span class="tnum text-2xl font-semibold text-ink-gray-9">{{ formatPercent(utilizationPct) }}</span>
                  <StatusDot :severity="utilizationSeverity(utilizationPct)" :label="utilizationLabel(utilizationPct)" />
                </div>
                <!-- One thin bar: used capacity from 0 to 100, the overload limit marked. -->
                <div
                  class="relative h-1.5 w-full rounded-full bg-surface-gray-2"
                  role="img"
                  :aria-label="`Capacity used ${formatPercent(utilizationPct)}, overload limit ${OVERLOAD_PCT}%`"
                >
                  <div
                    class="h-1.5 rounded-full bg-ink-gray-8"
                    :style="{ width: Math.min(Math.max(utilizationPct ?? 0, 0), 100) + '%' }"
                  />
                  <div
                    class="absolute -top-1 h-3.5 w-px bg-ink-gray-9"
                    :style="{ left: OVERLOAD_PCT + '%' }"
                    aria-hidden="true"
                  />
                </div>
                <div class="tnum relative h-4 text-xs text-ink-gray-7">
                  <span class="absolute left-0">0%</span>
                  <span class="absolute -translate-x-1/2" :style="{ left: OVERLOAD_PCT + '%' }">{{ OVERLOAD_PCT }}%</span>
                  <span class="absolute right-0">100%</span>
                </div>
                <p v-if="capacityUtilization.available_capacity_hours != null" class="tnum text-sm text-ink-gray-7">
                  Available capacity: {{ formatCount(capacityUtilization.available_capacity_hours) }} h
                </p>
              </div>
            </section>

            <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4">
              <SectionHeader
                title="Bottlenecks by workstation"
                :hint="`Load in % of capacity, heaviest first, overload limit ${OVERLOAD_PCT}%`"
                variant="caption"
                :level="2"
              />
              <p class="tnum mt-4 text-sm text-ink-gray-7">
                <span class="text-2xl font-semibold text-ink-gray-9">{{ formatCount(bottleneckAnalysis.bottleneck_count) }}</span>
                {{ bottleneckAnalysis.bottleneck_count == null ? 'Not measured' : bottleneckAnalysis.bottleneck_count === 1 ? 'bottleneck' : 'bottlenecks' }}
              </p>
              <IntelligenceChart
                v-if="hasBottleneckLoad"
                class="mt-4"
                :style="{ height: `${Math.max(12, bottleneckRows.length * 2.25)}rem` }"
                :config="bottleneckChartConfig"
                :value-format="(v) => formatPercent(v)"
              />
              <ul v-else-if="bottleneckRows.length > 0" class="mt-4 space-y-1 text-sm text-ink-gray-9">
                <li v-for="b in bottleneckRows" :key="b.workstation">{{ b.workstation }}</li>
              </ul>
            </section>
          </div>
        </div>

        <div v-if="activeTab === 'forecast'" class="flex min-w-0 flex-col gap-6">
          <InsightBanner :brief="tabBriefs.forecast ?? verdict" />
          <TabActions :actions="tabBriefs.forecast?.actions" />
          <div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4">
              <SectionHeader
                title="Production quantity by month"
                hint="Quantity in units, AC last six months and FC next three"
                variant="caption"
                :level="2"
              />
              <IntelligenceChart
                v-if="forecastPoints.length > 0"
                class="mt-4 h-72"
                :config="forecastChartConfig"
                :value-format="(v) => formatCount(v)"
              />
              <p v-else class="mt-4 text-sm text-ink-gray-7">
                {{ productionForecast.message ?? (productionForecast.error ? 'The forecast could not be computed.' : 'The forecast appears once an analysis has run.') }}
              </p>
            </section>

            <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4">
              <SectionHeader title="Forecast basis" hint="Linear trend over the last six months" variant="caption" :level="2" />
              <dl v-if="forecastFacts.length" class="mt-4">
                <div
                  v-for="fact in forecastFacts"
                  :key="fact.label"
                  class="flex items-center justify-between gap-4 border-b border-outline-gray-1 py-2 last:border-0"
                >
                  <dt class="text-sm text-ink-gray-7">{{ fact.label }}</dt>
                  <dd class="tnum text-sm font-semibold text-ink-gray-9">{{ fact.value }}</dd>
                </div>
              </dl>
              <div class="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
                <KpiCard
                  label="Latest month vs previous"
                  :value="fmtSigned(productionMetrics.monthly_growth_rate, { unit: '%' })"
                  variant="tile"
                />
                <KpiCard
                  label="Produced in period"
                  :value="formatCount(productionMetrics.total_production_qty)"
                  sublabel="Units"
                  variant="tile"
                  :clickable="true"
                  @click="drillDown.open(MFG_ENDPOINT, 'Total Production Qty', { metric: 'completed_work_orders' })"
                />
              </div>
            </section>
          </div>
        </div>

        <div v-if="activeTab === 'recommendations'" class="flex min-w-0 flex-col gap-6">
          <InsightBanner :brief="tabBriefs.recommendations ?? verdict" />
          <TabActions :actions="tabBriefs.recommendations?.actions" />
          <div v-if="recommendations.length > 0" class="overflow-x-auto">
            <List
              class="list-row-px-3 min-w-[48rem] rounded-lg border border-outline-gray-1 bg-card text-sm"
              :columns="mfgRecsTracks"
            >
              <ListHeader class="[&>*]:text-ink-gray-7">
                <ListHeaderCell v-for="column in mfgRecsColumns" :key="column.key">{{ column.label }}</ListHeaderCell>
              </ListHeader>
              <ListRows :items="mfgRecRows" row-key="key">
                <template #default="{ item: row }">
                  <ListRow class="h-10">
                    <ListCell v-for="column in mfgRecsColumns" :key="column.key" class="text-ink-gray-8">
                      <StatusDot
                        v-if="column.key === 'priority' && row.priority"
                        :severity="prioritySeverity(row.priority)"
                        :label="row.priority"
                      />
                      <span
                        v-else
                        class="truncate"
                        :title="column.getLabel ? column.getLabel({ row }) : String(row[column.key as keyof typeof row] ?? '')"
                      >{{ column.getLabel ? column.getLabel({ row }) : row[column.key as keyof typeof row] }}</span>
                    </ListCell>
                  </ListRow>
                </template>
              </ListRows>
            </List>
          </div>
          <p v-else class="text-sm text-ink-gray-7">No recommendations available. Refresh to generate insights.</p>
        </div>

        <p v-if="activeTab !== 'overview'" class="tnum text-xs text-ink-gray-7">
          Source: {{ SOURCES.join('; ') }}. {{ FOOTNOTE }}<template v-if="retrieved"> Retrieved {{ retrieved }}.</template>
        </p>
      </div>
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
