<!-- frontend/src2/dashboard/RevenueSections.vue -->
<!--
  Revenue tab-group content for the merged Revenue & Customers dashboard.
  Receives the sales_intelligence payload from the shell and renders 6 tabs:
  Overview, Cash vs Credit, Sales Reps, Margins, Forecasts, Attribution.
  The TerritoryMap was removed from Attribution — it lives in the Customer
  Geography tab now.
-->
<script setup lang="ts">
import IntelligenceChart from '../components/IntelligenceChart.vue'
defineOptions({ name: 'RevenueSections' })
import { Button } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { apiCall } from '../helpers/api'
import { confirmDialog } from '../helpers/confirm_dialog'
import { computed, ref, watch } from 'vue'
import { createToast } from '../helpers/toasts'
import { chartPalette, themeColor } from '../utils/chartTheme'
import SectionHeader from '../components/SectionHeader.vue'
import type { Brief } from '../components/TabBrief.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'
import OverviewEmptyState from '../components/OverviewEmptyState.vue'
import StatusDot from '../components/StatusDot.vue'
import type { AttentionItem } from '../components/AttentionList.vue'
import BriefBlock from '../components/BriefBlock.vue'
import StatStrip, { type StatItem } from '../components/StatStrip.vue'
import ScrollX from '../components/financial/ScrollX.vue'
import { scoreSeverity, deltaInk, type Severity } from '../utils/status'
import { fmtMoney, fmtPct, fmtInt, fmtDays, fmtSigned, formatDate, asNumber, NO_VALUE } from '../utils/format'
import { DEFAULT_DATE_RANGES, FISCAL_PERIOD_RANGES, decodeCustomRange } from '../utils/dateRangePresets'
import type { DrillDownParams } from '../composables/useDrillDown'

const props = defineProps<{
  data: Record<string, unknown>
  activeTab: string
  dateFilter: string
  currency: string | null
  drillDownEndpoint: string
}>()

const emit = defineEmits<{
  (e: 'drill-down', endpoint: string, title: string, params: DrillDownParams): void
  (e: 'refresh'): void
}>()

function drillOpen(title: string, params: DrillDownParams) {
  emit('drill-down', props.drillDownEndpoint, title, params)
}

// ── Computed data accessors ────────────────────────────────────────────────
const summary = computed(() => (props.data.summary ?? {}) as Record<string, number>)
const revenueMetrics = computed(() => (props.data.revenue_metrics ?? {}) as Record<string, unknown>)
const paymentMix = computed(() => (props.data.payment_mix ?? {}) as Record<string, unknown>)
const salesReps = computed(() => (props.data.sales_reps ?? {}) as Record<string, unknown>)
const comparisons = computed(() => (props.data.comparisons ?? {}) as Record<string, unknown>)
const margins = computed(() => (props.data.margins ?? {}) as Record<string, unknown>)
const fulfillment = computed(() => (props.data.fulfillment ?? {}) as Record<string, unknown>)
const forecasts = computed(() => (props.data.forecasts ?? {}) as Record<string, unknown>)

/**
 * The sales forecast panel, read from the payload rather than assumed.
 *
 * The template hardcoded "Next 90 Days" and three 30-day buckets. The model
 * returns 30 days, so two buckets always rendered zero and the heading was
 * wrong by a factor of three.
 */
interface SalesForecastPayload {
  forecast?: { yhat?: number; yhat_lower?: number; yhat_upper?: number }[]
  forecast_summary?: { total_forecast?: number; avg_daily_forecast?: number; trend?: string; days?: number; stale_days?: number; quality_note?: string | null }
  method?: string
  metrics?: Record<string, number>
  data_range?: { start?: string; end?: string }
}
/** Daily forecast rows carry their date; the sales-forecast type above only lists the fields read elsewhere. */
interface DailyForecastRow { ds?: string; yhat?: number; yhat_lower?: number; yhat_upper?: number }
const salesForecast = computed(
  () => (forecasts.value.sales_forecast ?? null) as SalesForecastPayload | null,
)
const forecastDays = computed(
  () => salesForecast.value?.forecast_summary?.days ?? salesForecast.value?.forecast?.length ?? 0,
)
/**
 * Forecast error, reported as error rather than as "accuracy".
 *
 * This read `100 - mape`. MAPE divides by actuals, so a single zero-sales day
 * sends it past 100 and the panel showed a negative accuracy -- this site
 * measures MAPE 162.7%, which rendered as "-62.7%". sMAPE is bounded and
 * defined at zero, and is what the model health page reports, so the two
 * surfaces now agree.
 */
const forecastError = computed(() => {
  const metrics = salesForecast.value?.metrics
  if (!metrics) return null
  if (typeof metrics.smape === 'number') {
    return { label: 'sMAPE', value: metrics.smape, days: metrics.horizon_days }
  }
  if (typeof metrics.mape === 'number') {
    return { label: 'MAPE', value: metrics.mape, days: metrics.horizon_days }
  }
  return null
})
/** Friendly model name — the payload carries raw enums like `linear_trend`. */
const METHOD_LABELS: Record<string, string> = {
  linear_trend: 'Linear trend',
  moving_average: 'Moving average',
  seasonal_naive: 'Seasonal naïve',
  prophet: 'Prophet',
  arima: 'ARIMA',
}
const methodLabel = computed(() => {
  const m = salesForecast.value?.method
  return m ? (METHOD_LABELS[m] ?? m.replace(/_/g, ' ')) : NO_VALUE
})
/** Plain-language direction from the payload's `trend`. */
const forecastTrendLabel = computed(() => {
  const t = salesForecast.value?.forecast_summary?.trend
  return t === 'up' ? 'Rising' : t === 'down' ? 'Falling' : t ? 'Flat' : NO_VALUE
})
/**
 * sMAPE/MAPE is meaningless to most readers. Turn it into a High/Medium/Low
 * reliability band (lower error = higher reliability) and keep the raw figure
 * as a sublabel for anyone who wants it.
 */
const forecastReliability = computed(() => {
  const e = forecastError.value
  if (!e) return null
  const level = e.value < 20 ? 'High' : e.value < 40 ? 'Medium' : 'Low'
  return { level, value: e.value, label: e.label, days: e.days }
})
const fulfillmentRate = computed(
  () => asNumber(fulfillment.value.fulfillment_rate) ?? asNumber(summary.value.fulfillment_rate) ?? null,
)
// The server reports 0 days when there were no sales to divide by: unmeasured, not "paid instantly".
const dso = computed(() => {
  const v = asNumber(fulfillment.value.dso) ?? asNumber(summary.value.dso)
  return v !== undefined && v > 0 ? v : null
})
const fulfillmentSeverity = computed(() => scoreSeverity(fulfillmentRate.value, { good: 95, warn: 85 }))
const dsoSeverity = computed(() => scoreSeverity(dso.value, { good: 30, warn: 60, higherIsBetter: false }))

// ── Local format helpers (respect server currency) ────────────────────────
function money(value: number | null | undefined): string {
  return fmtMoney(value, props.currency)
}
function pct(value: number | null | undefined): string {
  return fmtPct(value)
}
function num(value: number | null | undefined): string {
  return fmtInt(value)
}
/** Compact money for chart labels and axes: `mKES 316.9`. The exact figure stays in tables and tooltips. */
function moneyCompact(value: number | null | undefined): string {
  return fmtMoney(value, props.currency, { compact: true })
}

// ── Window, basis and partial-period helpers ──────────────────────────────
/** The selected filter, spelled out, so a section never implies a fixed window. */
const windowLabel = computed(() => {
  const f = props.dateFilter
  const custom = decodeCustomRange(f)
  if (custom) return `${custom.start} to ${custom.end}`
  return [...DEFAULT_DATE_RANGES, ...FISCAL_PERIOD_RANGES].find(r => r.value === f)?.label ?? f
})

// IBCS page descriptors and footnotes: where each tab's figures come from.
const TAB_SOURCES: Record<string, string[]> = {
  'rev-overview': ['ERPNext Sales Invoice (submitted, returns excluded)', 'ERPNext Stock Ledger (cost of sales)'],
  'rev-payment': ['ERPNext Sales Invoice (net sales split by payment terms)', 'ERPNext Payment Entry (receivables)'],
  'rev-reps': ['ERPNext Sales Invoice', 'ERPNext Sales Team allocations'],
  'rev-margins': ['ERPNext Sales Invoice', 'ERPNext Stock Ledger (cost of sales)'],
  'rev-forecasts': ['ERPNext Sales Invoice (history)', 'Nakhoda sales forecast model (FC)'],
  'rev-sources': ['ERPNext Lead and Quotation linked to Sales Invoice'],
}
const retrievedOn = computed(() => formatDate(props.data.analysis_date as string | undefined))
const sourceNote = computed(() => {
  const s = TAB_SOURCES[props.activeTab]
  return s && props.activeTab !== 'rev-overview' ? `Source: ${s.join('; ')}. Retrieved ${retrievedOn.value}.` : ''
})

interface TrendRow {
  period: string
  revenue?: number | null
  is_partial?: boolean
  py_revenue?: number | null
  top_driver?: { name: string; revenue: number; share_pct: number | null } | null
}
const monthlyTrendRows = computed(() => (comparisons.value.monthly_trend as TrendRow[]) ?? [])
// The in-progress month arrives flagged `is_partial`; its MoM is never headlined.
const currentMonthPartial = computed(
  () => monthlyTrendRows.value[monthlyTrendRows.value.length - 1]?.is_partial === true,
)
interface PeriodTotals { revenue?: number; transactions?: number; aov?: number; period?: string }
const currentMonth = computed(() => (comparisons.value.current_month ?? {}) as PeriodTotals)
const lastMonth = computed(() => (comparisons.value.last_month ?? {}) as PeriodTotals)
const lastYearMonth = computed(() => (comparisons.value.last_year_same_month ?? {}) as PeriodTotals)
const momGrowth = computed(() => asNumber(comparisons.value.mom_growth) ?? null)
const yoyGrowth = computed(() => asNumber(comparisons.value.yoy_growth) ?? null)

// One growth basis on the page: trailing 12 months against the 12 before. The verdict and the strip's
// Net sales delta both read it; the month-to-date comparison stays in Period comparison, labelled as such.
const trailing12 = computed(
  () => ((props.data.summary as Record<string, any> | undefined)?.trailing_12m ?? {}) as
    { growth_pct?: number | null; basis?: string; same_window?: boolean },
)
const verdict = computed<Brief>(() => {
  const g = asNumber(trailing12.value.growth_pct)
  if (g === undefined) return { severity: 'none', headline: 'There is not enough history yet to compare net sales with the prior 12 months.' }
  const severity = g < 0 ? 'medium' : 'none'
  const headline = g === 0
    ? 'Net sales over the last 12 months are flat on the 12 months before.'
    : `Net sales over the last 12 months are ${g > 0 ? 'up' : 'down'} ${fmtPct(Math.abs(g))} on the 12 months before.`
  return { severity, headline }
})


// Unattributed revenue is ~0 once the basis is net; hide the note then.
const unattributedRevenue = computed(() => asNumber(salesReps.value.unattributed_revenue) ?? null)
const forecastStaleDays = computed(() => salesForecast.value?.forecast_summary?.stale_days ?? 0)
const forecastQualityNote = computed(() => salesForecast.value?.forecast_summary?.quality_note ?? null)
// ERPNext's built-in root Item Group: items left in it have no specific product group.
const ROOT_ITEM_GROUP = 'All Item Groups'

/**
 * Group-level margins (reps, product groups, sources) cluster around the
 * blended margin, so an absolute 30/15 scale paints every row red. Rate them
 * against the company's own blended margin instead.
 */
const marginBaseline = computed(
  () => asNumber(summary.value.overall_margin) ?? asNumber(margins.value.overall_margin) ?? null,
)
function groupMarginSeverity(v: number | null | undefined): Severity {
  const base = marginBaseline.value
  return base === null ? 'none' : scoreSeverity(v, { good: base * 1.2, warn: base * 0.8 })
}

// ── Exceptions (computed from payload; severity classification only) ──────
// Only what the verdict, the KPI strip and the chart do not already say:
// DSO and fulfilment sit in the strip, the low month is labelled on the chart.
function viewDetails(title: string, params: DrillDownParams): AttentionItem['link'] {
  return { label: 'View invoices', onClick: () => drillOpen(title, params) }
}
const attentionItems = computed((): AttentionItem[] => {
  const items: AttentionItem[] = []

  // A complete month that fell more than 20% on the one before it.
  const trend = monthlyTrendRows.value.filter(m => !m.is_partial)
  if (trend.length >= 2) {
    const softest = trend.reduce((a, b) => ((b.revenue ?? 0) < (a.revenue ?? 0) ? b : a))
    const sf_pct = (softest as unknown as { mom_pct?: number | null }).mom_pct
    if (sf_pct !== null && sf_pct !== undefined && sf_pct < -20) {
      items.push({
        severity: 'medium',
        text: `${formatPeriod(softest.period)} revenue fell ${fmtPct(Math.abs(sf_pct))} on the month before`,
        link: viewDetails(`Invoices: ${formatPeriod(softest.period)}`, { metric: 'invoices_by_period', period: softest.period }),
      })
    }
  }

  const rel = forecastReliability.value
  const stale = forecastStaleDays.value
  if (rel && (rel.level === 'Low' || stale > 30)) {
    items.push({
      severity: 'medium',
      text: `Forecast reliability: ${rel.level}`,
      consequence: forecastQualityNote.value ?? `${rel.label} ${fmtPct(rel.value)}${stale > 0 ? `, model ${fmtDays(stale)} stale` : ''}`,
      link: { label: 'Retrain forecast', onClick: () => trainForecasts('sales') },
    })
  }

  return items
})
// ── Operational tile sublabel helpers ─────────────────────────────────────
const fulfillmentSublabel = computed(() => {
  const f = asNumber(fulfillment.value.fulfilled)
  const t = asNumber(fulfillment.value.total_orders)
  return f != null && t != null ? `${num(f)} of ${num(t)} orders` : undefined
})
const avgDaysSubLabel = computed(() => {
  const n = asNumber(revenueMetrics.value.unique_customers)
  return n != null ? `${num(n)} customers` : undefined
})


// ── State: ML training ────────────────────────────────────────────────────
const isTraining = ref<string | false>(false)
const trainingStatus = ref('')
const trainingOk = ref(true)

// ── State: source attribution (lazy) ──────────────────────────────────────
const sourceAttribution = ref<Record<string, unknown>[]>([])
const quotationAnalytics = ref<Record<string, unknown> | null>(null)
const isLoadingSources = ref(false)

// ── State: dimensional forecast (lazy) ────────────────────────────────────
const dimensionalForecast = ref<Record<string, unknown>>({})
const isLoadingDimensional = ref(false)
const productGroupPage = ref(0)
const territoryPage = ref(0)

// ── Chart config: monthly trend ───────────────────────────────────────────
const ANNOTATE: ('peak' | 'low' | 'latest')[] = ['peak', 'low', 'latest']
// The month in progress is its own muted series, so peak and low are picked from
// complete months only: a part-month is never "the low". PY is the same months a year
// earlier (the same days for a part-month); AC columns are overlaid narrower on PY.
const monthlyHasPy = computed(() => monthlyTrendRows.value.some(m => m.py_revenue != null))
const monthlyChartTitle = computed(
  () => `Net sales per month in ${props.currency ?? ''}, AC${monthlyHasPy.value ? ' against PY' : ''}`,
)
function monthNote(kind: 'Peak' | 'Low', m: TrendRow): string {
  const d = m.top_driver
  const driver = d ? `; largest customer ${d.name}${d.share_pct != null ? `, ${fmtPct(d.share_pct)} of the month` : ''}` : ''
  return `${kind} month, ${moneyCompact(m.revenue)}${driver}.`
}
const monthlyTrendConfig = computed(() => {
  const trend = monthlyTrendRows.value
  if (!trend.length) return null
  const hasPartial = trend.some(m => m.is_partial)
  const hasPy = monthlyHasPy.value
  const complete = trend.filter(m => !m.is_partial && m.revenue != null)
  const peak = complete.length > 1 ? complete.reduce((a, b) => ((b.revenue ?? 0) > (a.revenue ?? 0) ? b : a)) : null
  const low = complete.length > 1 ? complete.reduce((a, b) => ((b.revenue ?? 0) < (a.revenue ?? 0) ? b : a)) : null
  const notes = [
    ...(peak ? [{ x: formatPeriod(peak.period), text: monthNote('Peak', peak), series: 'Net sales' }] : []),
    ...(low && low !== peak ? [{ x: formatPeriod(low.period), text: monthNote('Low', low), series: 'Net sales' }] : []),
  ]
  return {
    data: trend.map(m => ({
      period: formatPeriod(m.period),
      ...(hasPy ? { PY: m.py_revenue ?? null } : {}),
      'Net sales': m.is_partial ? null : (m.revenue ?? null),
      'Month in progress': m.is_partial ? (m.revenue ?? null) : null,
    })),
    title: '',
    xAxis: { key: 'period', type: 'category' as const },
    yAxis: { title: '', yMin: 0 },
    stacked: hasPartial && !hasPy,
    annotations: notes,
    series: [
      ...(hasPy ? [{ name: 'PY', type: 'bar' as const, scenario: 'PY' as const }] : []),
      { name: 'Net sales', type: 'bar' as const, scenario: 'AC' as const, overlay: hasPy, annotate: ['latest' as const] },
      ...(hasPartial ? [{ name: 'Month in progress', type: 'bar' as const, color: themeColor('--app-muted-fill'), overlay: hasPy }] : []),
    ],
  }
})
// Second panel on the same month axis: AC minus PY per month, signed, green above zero and red below.
const monthlyVarianceConfig = computed(() => {
  if (!monthlyHasPy.value) return null
  return {
    data: monthlyTrendRows.value.map(m => ({
      period: formatPeriod(m.period),
      'Net sales vs PY': m.py_revenue != null && m.revenue != null ? m.revenue - m.py_revenue : null,
    })),
    title: '',
    xAxis: { key: 'period', type: 'category' as const },
    yAxis: { title: '' },
    series: [{ name: 'Net sales vs PY', type: 'bar' as const, variance: 'up-good' as const }],
  }
})

// ── Margins story ──────────────────────────────────────────────────────────
// The tab used to show three KPIs + two tables and silently drop the
// server's `margin_trend`. These derive the narrative spine (trajectory,
// peak/trough, GP concentration) from the same payload.
interface MarginPoint { period: string; margin: number; revenue: number; gp: number; partial: boolean }
const marginStory = computed(() => {
  const trend = ((margins.value.margin_trend as Record<string, unknown>[]) ?? [])
    .filter(t => typeof t.margin_pct === 'number')
  if (!trend.length) return null
  const pts: MarginPoint[] = trend.map(t => ({
    period: (t.period as string) ?? '',
    margin: t.margin_pct as number,
    revenue: (t.revenue as number) ?? 0,
    gp: (t.gross_profit as number) ?? 0,
    partial: t.is_partial === true,
  }))
  const latest = pts[pts.length - 1]
  const prior = pts.length > 1 ? pts[pts.length - 2] : null
  const deltaPp = prior ? latest.margin - prior.margin : null
  const best = pts.reduce((a, b) => (b.margin > a.margin ? b : a))
  const worst = pts.reduce((a, b) => (b.margin < a.margin ? b : a))
  const avg = pts.reduce((s, p) => s + p.margin, 0) / pts.length
  return { latest, prior, deltaPp, best, worst, avg, months: pts.length }
})
// One chart, two axes: net sales (columns, left) and gross margin % (line, right) on one month axis.
// The month in progress is its own muted column and has no margin point: a part-month is never a trend point.
const marginRows = computed(() => (margins.value.margin_trend as Record<string, unknown>[]) ?? [])
const marginChartConfig = computed(() => {
  const trend = marginRows.value
  if (!trend.length) return null
  const hasPartial = trend.some(m => m.is_partial === true)
  return {
    data: trend.map(m => ({
      period: formatPeriod(m.period as string),
      'Net sales': m.is_partial === true ? null : (asNumber(m.revenue) ?? null),
      'Month in progress': m.is_partial === true ? (asNumber(m.revenue) ?? null) : null,
      'Gross margin %': m.is_partial === true ? null : (asNumber(m.margin_pct) ?? null),
    })),
    title: '',
    xAxis: { key: 'period', type: 'category' as const },
    yAxis: { title: '', yMin: 0 },
    y2Axis: { title: '' },
    stacked: hasPartial,
    series: [
      { name: 'Net sales', type: 'bar' as const, scenario: 'AC' as const },
      ...(hasPartial ? [{ name: 'Month in progress', type: 'bar' as const, color: themeColor('--app-muted-fill') }] : []),
      { name: 'Gross margin %', type: 'line' as const, axis: 'y2' as const, color: themeColor('--app-pos-fill'), showDataPoints: true, annotate: ANNOTATE },
    ],
  }
})
// Product groups ranked by gross-profit contribution (share of total GP),
// so the table answers "where does the profit actually come from".
const marginGroups = computed(() => {
  const groups = (margins.value.by_product_group as Record<string, unknown>[]) ?? []
  const totalGp = groups.reduce((s, g) => s + ((g.gross_profit as number) ?? 0), 0)
  return [...groups]
    .sort((a, b) => ((b.gross_profit as number) ?? 0) - ((a.gross_profit as number) ?? 0))
    .slice(0, 10)
    .map((g): Record<string, unknown> & { gp_share: number } => ({
      ...g,
      gp_share: totalGp > 0 ? ((g.gross_profit as number) ?? 0) / totalGp * 100 : 0,
    }))
})

// ── Train ML models ───────────────────────────────────────────────────────
function trainForecasts(modelType: string) {
  confirmDialog({
    title: 'Train Forecast Model',
    message: `This recomputes the ${modelType} forecast from the latest invoices, then refreshes the dashboard. It can take a minute.`,
    primaryActionLabel: 'Train Model',
    onSuccess: async () => {
      isTraining.value = modelType
      trainingStatus.value = ''
      try {
        // The endpoint recomputes inline (no background job), so the
        // dashboard payload is reloaded once it returns.
        const result = (await apiCall('nakhoda.api.intelligence.sales.train_forecast_models', {
          model_type: modelType,
        })) as Record<string, unknown>
        const message = (result?.message as string) || 'Forecast recomputed'
        emit('refresh')
        trainingStatus.value = message
        trainingOk.value = true
        createToast({
          title: 'Forecast Recomputed',
          message,
          variant: 'success',
        })
      } catch (e: unknown) {
        const msg = e instanceof Error ? e.message : 'Unknown error'
        trainingStatus.value = `Training error: ${msg}`
        trainingOk.value = false
        createToast({ title: 'Training Error', message: msg, variant: 'error' })
      } finally {
        isTraining.value = false
      }
    },
  })
}

// ── Lazy loaders ──────────────────────────────────────────────────────────
// Lazy loaders: each runs on first visit to its tab and again only when the
// filter changes. A response for a filter that is no longer selected is dropped.
const dimensionalCache = new Map<string, Record<string, unknown>>()
let sourcesLoadedFor: string | null = null

async function loadDimensionalForecast(force = false) {
  const filter = props.dateFilter
  const cached = force ? undefined : dimensionalCache.get(filter)
  if (cached) {
    dimensionalForecast.value = cached
    productGroupPage.value = 0
    territoryPage.value = 0
    return
  }
  isLoadingDimensional.value = true
  try {
    const result = (await apiCall('nakhoda.api.intelligence.sales.get_historical_and_forecast_by_dimension', {
      dimension: 'both',
      date_filter: filter,
    })) as Record<string, unknown>
    dimensionalCache.set(filter, result)
    if (filter !== props.dateFilter) return
    dimensionalForecast.value = result
    productGroupPage.value = 0
    territoryPage.value = 0
  } catch {
    createToast({ title: 'Error', message: 'Failed to load dimensional forecast', variant: 'error' })
  } finally {
    if (filter === props.dateFilter) isLoadingDimensional.value = false
  }
}

async function loadSourceAttribution() {
  const filter = props.dateFilter
  isLoadingSources.value = true
  try {
    const [attribution, quotation] = await Promise.all([
      apiCall('nakhoda.api.intelligence.sales.source_attributed_sales', { date_filter: filter }),
      apiCall('nakhoda.api.intelligence.sales.quotation_analytics', { date_filter: filter }),
    ])
    if (filter !== props.dateFilter) return
    sourceAttribution.value = (attribution as Record<string, unknown>[]) || []
    quotationAnalytics.value = quotation as Record<string, unknown>
    sourcesLoadedFor = filter
  } catch (e: unknown) {
    console.error('Error loading source attribution:', e)
  } finally {
    if (filter === props.dateFilter) isLoadingSources.value = false
  }
}

function drillSource(source: string) {
  drillOpen(`Invoices attributed to ${source}`, { metric: 'sales_by_source', source, period: props.dateFilter })
}

// ── Transposed table builders ─────────────────────────────────────────────
interface DimItem {
  period: string
  product_group?: string
  territory?: string
  revenue: number
  transactions: number
  is_forecast: boolean
}
interface DimRow {
  product_group?: string
  territory?: string
  values: Record<string, { revenue: number; transactions: number; is_forecast: boolean }>
  total_revenue: number
  total_transactions: number
}

function buildTransposedDimData(
  rawData: DimItem[],
  keyField: 'product_group' | 'territory',
): { periods: string[]; rows: DimRow[]; forecastPeriods: Set<string> } {
  if (!rawData.length) return { periods: [], rows: [], forecastPeriods: new Set() }
  const forecastPeriods = new Set<string>()
  const periodsSet = new Set<string>()
  const groupsMap = new Map<string, Map<string, { revenue: number; transactions: number; is_forecast: boolean }>>()
  rawData.forEach(item => {
    periodsSet.add(item.period)
    if (item.is_forecast) forecastPeriods.add(item.period)
    const key = item[keyField] ?? 'Unknown'
    if (!groupsMap.has(key)) groupsMap.set(key, new Map())
    groupsMap.get(key)!.set(item.period, {
      revenue: item.revenue,
      transactions: item.transactions,
      is_forecast: item.is_forecast,
    })
  })
  const periods = Array.from(periodsSet).sort()
  const rows: DimRow[] = []
  groupsMap.forEach((periodData, groupKey) => {
    let totalRevenue = 0
    let totalTransactions = 0
    const values: DimRow['values'] = {}
    periods.forEach(period => {
      const d = periodData.get(period)
      if (d) {
        values[period] = d
        totalRevenue += d.revenue
        totalTransactions += d.transactions
      } else {
        values[period] = { revenue: 0, transactions: 0, is_forecast: false }
      }
    })
    const row: DimRow = { values, total_revenue: totalRevenue, total_transactions: totalTransactions }
    row[keyField] = groupKey
    rows.push(row)
  })
  rows.sort((a, b) => b.total_revenue - a.total_revenue)
  return { periods, rows, forecastPeriods }
}

const transposedProductGroupData = computed(() =>
  buildTransposedDimData(
    (dimensionalForecast.value.combined_product_group as DimItem[]) || [],
    'product_group',
  ),
)
const paginatedTransposedProductGroups = computed(() => {
  const start = productGroupPage.value * 15
  return transposedProductGroupData.value.rows.slice(start, start + 15)
})
const transposedTerritoryData = computed(() =>
  buildTransposedDimData(
    (dimensionalForecast.value.combined_territory as DimItem[]) || [],
    'territory',
  ),
)
const paginatedTransposedTerritories = computed(() => {
  const start = territoryPage.value * 15
  return transposedTerritoryData.value.rows.slice(start, start + 15)
})
const sparkRows = (d: ReturnType<typeof buildTransposedDimData>, page: DimRow[], key: 'product_group' | 'territory') => {
  const rows = page.map(r => ({ name: r[key] ?? NO_VALUE, ...sparkline(r, d.periods, d.forecastPeriods) }))
  return { rows, max: rows.reduce((m, r) => Math.max(m, r.actualTotal, r.forecastTotal), 0) }
}
const productGroupSpark = computed(() => sparkRows(transposedProductGroupData.value, paginatedTransposedProductGroups.value, 'product_group'))
const territorySpark = computed(() => sparkRows(transposedTerritoryData.value, paginatedTransposedTerritories.value, 'territory'))
/**
 * Overall monthly revenue — actuals then the model's projection — built by
 * summing the product-group dimensional rows across groups per month. Reuses
 * data already loaded for the tables (no extra call). `Actual` and `Forecast`
 * are separate columns so the chart draws a solid history line and a dashed
 * projection line; the last actual month is also written into `Forecast` so
 * the dashed line visually connects to where the solid one ends.
 */
const monthlyTrend = computed(() => {
  const rows = (dimensionalForecast.value.combined_product_group as DimItem[]) || []
  if (!rows.length) return null
  const byPeriod = new Map<string, { revenue: number; is_forecast: boolean }>()
  for (const r of rows) {
    const b = byPeriod.get(r.period) ?? { revenue: 0, is_forecast: false }
    b.revenue += r.revenue ?? 0
    if (r.is_forecast) b.is_forecast = true
    byPeriod.set(r.period, b)
  }
  const periods = Array.from(byPeriod.keys()).sort()
  const data = periods.map(p => {
    const { revenue, is_forecast } = byPeriod.get(p)!
    return {
      period: formatPeriod(p),
      AC: is_forecast ? null : revenue,
      FC: is_forecast ? revenue : null,
    } as Record<string, unknown>
  })
  // The last actual month is repeated in FC so the dotted line starts where the solid one ends.
  const lastActual = data.map(d => d.AC !== null).lastIndexOf(true)
  if (lastActual >= 0 && lastActual < data.length - 1) data[lastActual].FC = data[lastActual].AC
  return data
})
// Scenarios are drawn by encoding (solid AC, dotted FC); the axis starts at zero.
const revenueProjectionConfig = computed(() => {
  const d = monthlyTrend.value
  if (!d) return null
  return {
    data: d,
    title: '',
    xAxis: { key: 'period', type: 'category' as const },
    yAxis: { title: '', yMin: 0 },
    series: [
      { name: 'AC', type: 'line' as const, scenario: 'AC' as const, showDataPoints: true },
      { name: 'FC', type: 'line' as const, scenario: 'FC' as const, showDataPoints: true },
    ],
  }
})

interface TransposedRow {
  metric: string
  values: Record<string, number | null>
  total: number | null
  colorClass: string
  isCurrency?: boolean
  isPercent?: boolean
}

// ── Daily cash ratio: share of each day's net sales, 100% columns ────────
interface DailyMixItem {
  sale_date: string
  Cash?: number
  Credit?: number
  total?: number
  cash_pct?: number
}
// Days without invoices have no share to draw and are left out.
const dailyCashConfig = computed(() => {
  const days = ((paymentMix.value.daily_mix as DailyMixItem[]) || []).filter(d => (d.total ?? 0) > 0)
  if (!days.length) return null
  return {
    data: days.map(d => ({
      day: d.sale_date,
      Cash: ((d.Cash ?? 0) / (d.total as number)) * 100,
      Credit: ((d.Credit ?? 0) / (d.total as number)) * 100,
    })),
    title: '',
    xAxis: { key: 'day', type: 'category' as const },
    yAxis: { title: '', yMin: 0, yMax: 100 },
    stacked: true,
    series: [
      { name: 'Cash', type: 'bar' as const, color: chartPalette()[0] },
      { name: 'Credit', type: 'bar' as const, color: chartPalette()[1] },
    ],
  }
})

/**
 * Cost of Sales, Gross Margin (amount) and Gross Margin % rows shared by the
 * Weekly / Monthly / Daily tables. Margin % is GP / net sales (GP + cost), the
 * same net-sales basis the Margins tab uses -- not the tax-inclusive Revenue
 * row above it, which is grand_total.
 */
function grossProfitRows<T extends { cost_of_sales?: number; gross_profit?: number }>(
  items: T[],
  keyOf: (i: T) => string,
): TransposedRow[] {
  // A period with revenue but zero cost basis has no valuation yet
  // (incoming_rate not posted), not a genuine 100% margin. Treat cost <= 0
  // as "not valued": render — and exclude it from the totals rather than
  // reporting a fake full-margin figure.
  const hasCost = (i: T) => typeof i.cost_of_sales === 'number' && i.cost_of_sales > 0
  const cost = (i: T) => i.cost_of_sales ?? 0
  const gp = (i: T) => i.gross_profit ?? 0
  const costed = items.filter(hasCost)
  const totalCost = costed.reduce((s, i) => s + cost(i), 0)
  const totalGp = costed.reduce((s, i) => s + gp(i), 0)
  const totalNet = totalGp + totalCost
  const anyCost = costed.length > 0
  return [
    {
      metric: 'Cost of Sales',
      values: items.reduce((acc, i) => { acc[keyOf(i)] = hasCost(i) ? cost(i) : null; return acc }, {} as Record<string, number | null>),
      total: anyCost ? totalCost : null,
      colorClass: 'text-ink-gray-7',
      isCurrency: true,
    },
    {
      metric: 'Gross Margin',
      values: items.reduce((acc, i) => { acc[keyOf(i)] = hasCost(i) ? gp(i) : null; return acc }, {} as Record<string, number | null>),
      total: anyCost ? totalGp : null,
      colorClass: 'text-ink-gray-8',
      isCurrency: true,
    },
    {
      metric: 'Gross Margin %',
      values: items.reduce((acc, i) => {
        acc[keyOf(i)] = hasCost(i) ? (gp(i) / (gp(i) + cost(i))) * 100 : null
        return acc
      }, {} as Record<string, number | null>),
      total: anyCost && totalNet > 0 ? (totalGp / totalNet) * 100 : null,
      colorClass: 'text-ink-gray-8',
      isPercent: true,
    },
  ]
}

// ── Format helpers ─────────────────────────────────────────────────────────
function formatPeriod(period: string | null | undefined): string {
  if (!period || !/^\d{4}-\d{2}/.test(period)) return period || NO_VALUE
  return period.slice(0, 7)
}

// ── Attribution chart configs ─────────────────────────────────────────────
// Per-source rows enriched with revenue share, margin %, and avg/order — all
// derived from the {source, revenue, gross_profit, order_count} payload, no
// extra backend call.
const attributionRows = computed(() => {
  const rows = sourceAttribution.value
  const total = rows.reduce((s, r) => s + ((r.revenue as number) ?? 0), 0)
  return rows.map((r) => {
    const rev = (r.revenue as number) ?? 0
    const gp = (r.gross_profit as number) ?? 0
    const orders = (r.order_count as number) ?? 0
    return {
      source: r.source as string,
      revenue: rev,
      share: total > 0 ? (rev / total) * 100 : null,
      gross_profit: gp,
      margin_pct: rev > 0 ? (gp / rev) * 100 : null,
      order_count: orders,
      aov: orders > 0 ? rev / orders : null,
    }
  })
})
const attributionSummary = computed(() => {
  const rows = attributionRows.value
  if (!rows.length) return null
  const total = rows.reduce((s, r) => s + r.revenue, 0)
  const unattributed = rows.find(r => r.source === 'Unattributed')?.revenue ?? 0
  const attributed = total - unattributed
  const named = rows.filter(r => r.source !== 'Unattributed')
  const top = named[0] ?? null
  return {
    attributedRevenue: attributed,
    attributedPct: total > 0 ? (attributed / total) * 100 : 0,
    sourceCount: named.length,
    topSource: top ? top.source : NO_VALUE,
    topSourceRevenue: top ? top.revenue : null,
  }
})
// Net sales (wide light bar) with gross profit overlaid (narrow dark bar) on the same axis.
const attributionConfig = computed(() => {
  const d = attributionRows.value.slice(0, 10)
  if (!d.length) return null
  const overlay = { barGap: '-100%' }
  return {
    data: d.map(x => ({
      source: x.source,
      'Net sales': x.revenue,
      'Gross profit': x.gross_profit,
    })),
    title: '',
    xAxis: { key: 'source', type: 'category' as const },
    yAxis: { title: '', yMin: 0 },
    swapXY: true,
    series: [
      { name: 'Net sales', type: 'bar' as const, color: themeColor('--app-accent'), showDataLabels: true, echartOptions: { ...overlay, barWidth: '70%' } },
      { name: 'Gross profit', type: 'bar' as const, color: themeColor('--app-pos-fill'), showDataLabels: true, echartOptions: { ...overlay, barWidth: '35%' } },
    ],
  }
})
const lostReasonsData = computed(() => {
  const reasons = (quotationAnalytics.value?.lost_reasons as Record<string, unknown>[]) ?? []
  if (!reasons.length) return []
  // Compute total for percentage calculation
  const total = reasons.reduce((sum, r) => sum + ((r.count as number) ?? 0), 0)
  // Sort by count descending, then calculate percentage for each
  return reasons
    .map(r => ({
      reason: r.order_lost_reason as string,
      count: (r.count as number) ?? 0,
      percentage: total > 0 ? (((r.count as number) ?? 0) / total * 100) : 0,
    }))
    .sort((a, b) => b.count - a.count)
})
// Pareto view of the lost reasons: each row carries the running share down to it.
const lostReasonsRanked = computed(() => {
  let run = 0
  return lostReasonsData.value.map((r, i) => ({ ...r, rank: i + 1, cumulative: (run += r.percentage) }))
})
const lostReasonsHeadline = computed(() => {
  const r = lostReasonsRanked.value
  if (!r.length) return ''
  const total = r.reduce((s, x) => s + x.count, 0)
  const lead = `${r[0].reason} explains ${fmtPct(r[0].percentage)} of ${fmtInt(total)} lost quotes`
  const top = r[Math.min(2, r.length - 1)]
  return r.length > 1 ? `${lead}; the top ${top.rank} reasons explain ${fmtPct(top.cumulative)}.` : `${lead}.`
})

// ── Lazy-load on tab activation / filter change ───────────────────────────
// Immediate so a mount that lands on a lazy tab loads it; tabs not yet visited
// load nothing, and a visited tab reloads here only while it is the active one.
watch([() => props.activeTab, () => props.dateFilter], ([tab, filter]) => {
  if (tab === 'rev-forecasts') loadDimensionalForecast()
  if (tab === 'rev-sources' && sourcesLoadedFor !== filter) loadSourceAttribution()
}, { immediate: true })

const sourcesBrief = computed(
  () => (quotationAnalytics.value?.brief ?? null) as Brief | null,
)
// ── Server briefs + stat strips ───────────────────────────────────────────
// Headline text is built server-side (insights/ml/tab_briefs/revenue.py); the
// client only renders it, and renders nothing for an older cached payload.
const tabBriefs = computed(
  () => (props.data.tab_briefs ?? {}) as Record<string, Brief>,
)
// The DSO action repeats the banner's DSO, target and balance; only the other actions add anything.
const paymentBrief = computed<Brief | undefined>(() => {
  const b = tabBriefs.value['rev-payment']
  return b && { ...b, actions: b.actions?.filter((a) => !/DSO/.test(`${a.title} ${a.text}`)) }
})
const toneOf = (s: Severity): StatItem['tone'] =>
  s === 'high' || s === 'critical' ? 'neg' : s === 'medium' ? 'warn' : s === 'low' ? 'pos' : undefined
const ofRevenue = (v: unknown) => {
  const n = asNumber(v)
  return n == null ? undefined : `${fmtPct(n)} of net sales`
}
/** The server's own words for how DSO and the period growth figures are measured, shown beside the number. */
const dsoBasis = computed(() => {
  const raw = fulfillment.value.dso_basis as string | undefined
  const [start, end] = raw?.match(/\d{4}-\d{2}-\d{2}/g) ?? []
  if (!raw || !start || !end) return raw
  // The server labels any window "trailing 12 months", even when billing history is shorter.
  const months = (Date.parse(end) - Date.parse(start)) / (30.44 * 86_400_000)
  const span = months >= 11.5 ? 'trailing 12 months' : `${Math.round(months)} months of billing`
  return raw.replace(/\d{4}-\d{2}-\d{2} to \d{4}-\d{2}-\d{2}( \(trailing 12 months\))?/, `${formatDate(start)} to ${formatDate(end)} (${span})`)
})
const basisOf = (key: string) => (comparisons.value[key] as string | undefined) ?? null
/** A margin earns a status dot only when it is well below the blended margin; the rest is plain text. */
function belowBlended(v: number | null | undefined): boolean {
  const s = groupMarginSeverity(v)
  return s === 'high' || s === 'critical'
}

const paymentStrip = computed<StatItem[]>(() => [
  { label: 'Cash sales', amount: asNumber(paymentMix.value.cash_total) ?? null, sublabel: ofRevenue(paymentMix.value.cash_ratio) },
  { label: 'Credit sales', amount: asNumber(paymentMix.value.credit_total) ?? null, sublabel: ofRevenue(paymentMix.value.credit_ratio) },
  { label: 'DSO', value: dso.value == null ? null : fmtDays(dso.value, 1), sublabel: dsoBasis.value, tone: toneOf(dsoSeverity.value) },
  { label: 'Receivables outstanding', amount: asNumber(fulfillment.value.total_receivables) ?? null },
])

// Four figures, each judged against something real: last month, the prior month's margin, or the
// threshold this page already rates it by (DSO 30 days, fulfilment 95%).
const overviewKpis = computed<StatItem[]>(() => {
  const flagged = (s: Severity) => (s === 'low' || s === 'none' ? undefined : toneOf(s))
  const items: StatItem[] = []
  const revenue = asNumber(summary.value.total_revenue)
  if (revenue !== undefined) {
    // The amount covers the selected window, so it carries the trailing-12-month delta (the verdict's
    // basis) only when that window is the trailing 12 months; any other window shows no delta.
    const growth = trailing12.value.same_window ? asNumber(trailing12.value.growth_pct) : undefined
    items.push({
      label: 'Net sales',
      amount: revenue,
      sublabel: props.data.revenue_basis === 'net_of_tax' ? 'Net of tax' : undefined,
      delta: growth ?? null,
      deltaBasis: 'PY' as const,
      deltaLabel: 'trailing 12 months vs the 12 months before',
    })
  }
  const margin = asNumber(summary.value.overall_margin)
  const [priorMargin, latestMargin] = ((margins.value.margin_trend as Record<string, unknown>[]) ?? [])
    .filter(t => t.is_partial !== true)
    .map(t => asNumber(t.margin_pct))
    .filter((v): v is number => v !== undefined)
    .slice(-2)
  if (margin !== undefined) {
    items.push({
      label: 'Gross margin %',
      percent: margin,
      delta: latestMargin !== undefined ? latestMargin - priorMargin : null,
      deltaUnit: 'pp' as const,
      deltaLabel: 'last full month vs the one before',
    })
  }
  if (dso.value !== null) {
    items.push({
      label: 'Days sales outstanding',
      value: fmtDays(dso.value, 1),
      target: '30 days',
      higherIsBetter: false,
      tone: flagged(dsoSeverity.value),
      sublabel: dsoBasis.value,
    })
  }
  if (fulfillmentRate.value !== null) {
    items.push({
      label: 'Fulfilment rate',
      percent: fulfillmentRate.value,
      target: '95%',
      tone: flagged(fulfillmentSeverity.value),
      sublabel: fulfillmentSublabel.value,
    })
  }
  return items
})

/** What the strip does not carry: cash held, the forward look and order rhythm. */
const opsFigures = computed(() => {
  const fc = salesForecast.value?.forecast_summary?.total_forecast
  const avgGap = asNumber(revenueMetrics.value.avg_days_between_orders)
  const receivables = asNumber(fulfillment.value.total_receivables)
  return [
    { label: 'Receivables outstanding', value: money(receivables), sublabel: fulfillment.value.receivables_basis as string | undefined },
    {
      label: `${forecastDays.value || 30}-day forecast`,
      value: money(fc ?? null),
      sublabel: forecastReliability.value
        ? `${forecastTrendLabel.value}, ${forecastReliability.value.level.toLowerCase()} reliability`
        : forecastQualityNote.value ?? undefined,
    },
    { label: 'Days between orders', value: avgGap == null ? NO_VALUE : fmtDays(avgGap, 1), sublabel: avgDaysSubLabel.value },
  ]
})

const repsStrip = computed<StatItem[]>(() => {
  const reps = (salesReps.value.reps ?? []) as Record<string, number | string>[]
  const team = asNumber(salesReps.value.total_team_revenue)
  const top = salesReps.value.top_performer as Record<string, number | string> | undefined
  const best = reps.reduce<Record<string, number | string> | null>(
    (a, r) => (a === null || (r.margin_pct as number) > (a.margin_pct as number) ? r : a), null)
  const nameOf = (r: Record<string, number | string> | null | undefined) =>
    r ? String(r.sales_person_name || r.sales_person) : undefined
  return [
    { label: 'Team net sales', amount: team ?? null, sublabel: `${reps.length} reps` },
    { label: 'Top rep share of net sales', percent: top && team ? ((top.total_revenue as number) / team) * 100 : null, sublabel: nameOf(top) },
    { label: 'Blended gross margin %', percent: asNumber(margins.value.overall_margin) ?? null },
    { label: 'Best rep gross margin %', percent: best ? (best.margin_pct as number) : null, sublabel: nameOf(best) },
  ]
})

/** "Apr 26, ₹2.25M gross profit, +4.1pp vs blended" for a margin-trend month; the blended margin is the payload's overall margin. */
const monthSub = (t: Record<string, unknown> | null): string | undefined => {
  if (!t) return undefined
  const blended = asNumber(margins.value.overall_margin)
  const gp = asNumber(t.gross_profit)
  const diff = blended === undefined ? null : Number(t.margin_pct) - blended
  return [
    formatPeriod(t.period as string),
    gp === undefined ? null : `${money(gp)} gross profit`,
    diff === null ? null : `${fmtSigned(diff, { unit: 'pp' })} vs blended`,
  ].filter(Boolean).join(', ')
}

const marginsStrip = computed<StatItem[]>(() => {
  const done = ((margins.value.margin_trend ?? []) as Record<string, unknown>[])
    .filter(t => t.is_partial !== true && typeof t.margin_pct === 'number')
  const hi = done.reduce<Record<string, unknown> | null>((a, t) => (a === null || (t.margin_pct as number) > (a.margin_pct as number) ? t : a), null)
  const lo = done.reduce<Record<string, unknown> | null>((a, t) => (a === null || (t.margin_pct as number) < (a.margin_pct as number) ? t : a), null)
  const groups = (margins.value.by_product_group ?? []) as Record<string, unknown>[]
  const top = groups.reduce<Record<string, unknown> | null>((a, g) => (a === null || (g.margin_pct as number) > (a.margin_pct as number) ? g : a), null)
  return [
    { label: 'Blended gross margin %', percent: asNumber(margins.value.overall_margin) ?? null, sublabel: `${money(margins.value.total_profit as number)} gross profit` },
    { label: 'Peak month', percent: hi ? (hi.margin_pct as number) : null, sublabel: monthSub(hi) },
    { label: 'Trough month', percent: lo ? (lo.margin_pct as number) : null, sublabel: monthSub(lo) },
    { label: 'Top group gross margin %', percent: top ? (top.margin_pct as number) : null, sublabel: top ? String(top.item_group) : undefined },
  ]
})

const forecastStrip = computed<StatItem[]>(() => {
  const rows = salesForecast.value?.forecast ?? []
  const sum = (k: 'yhat_lower' | 'yhat_upper') =>
    rows.length && rows.every(r => typeof r[k] === 'number') ? rows.reduce((s, r) => s + (r[k] as number), 0) : null
  const rel = forecastReliability.value
  return [
    { label: 'FC total', amount: salesForecast.value?.forecast_summary?.total_forecast ?? null, sublabel: `${forecastDays.value} days, ${methodLabel.value}` },
    { label: 'FC lower bound total', amount: sum('yhat_lower') || null, sublabel: sum('yhat_lower') === 0 ? 'lower bound floors at zero' : 'sum of the daily lower bound' },
    { label: 'FC upper bound total', amount: sum('yhat_upper'), sublabel: 'sum of the daily upper bound' },
    { label: 'Model error', percent: rel ? rel.value : null, sublabel: rel ? `${rel.label}, ${rel.level} reliability` : undefined, tone: rel?.level === 'Low' ? 'warn' : undefined },
  ]
})

/**
 * The daily forecast with its interval drawn as a band: an invisible floor at the lower bound with the
 * interval width stacked on it. The axis starts at zero.
 */
const dailyForecastConfig = computed(() => {
  const rows = (salesForecast.value?.forecast ?? []) as DailyForecastRow[]
  if (!rows.length || rows.some((r) => !r.ds || typeof r.yhat !== 'number')) return null
  const band = { stack: 'interval', lineStyle: { opacity: 0 }, symbol: 'none' }
  return {
    data: rows.map((r) => {
      const lower = Number(r.yhat_lower ?? r.yhat)
      const upper = Number(r.yhat_upper ?? r.yhat)
      return {
        day: String(r.ds).slice(0, 10),
        'Lower bound': lower,
        'Interval width': Math.max(0, upper - lower),
        FC: Number(r.yhat),
      }
    }),
    title: '',
    xAxis: { key: 'day', type: 'category' as const },
    yAxis: { title: '', yMin: 0 },
    series: [
      { name: 'Lower bound', type: 'area' as const, color: themeColor('--ink-gray-5'), fillOpacity: 0, showDataPoints: false, echartOptions: band },
      { name: 'Interval width', type: 'area' as const, color: themeColor('--ink-gray-5'), fillOpacity: 0.18, showDataPoints: false, echartOptions: band },
      { name: 'FC', type: 'line' as const, scenario: 'FC' as const, showDataPoints: false },
    ],
  }
})

const sourcesStrip = computed<StatItem[]>(() => {
  const s = attributionSummary.value
  return [
    { label: 'Attributed net sales', amount: s ? s.attributedRevenue : null, sublabel: s ? `${pct(s.attributedPct)} of total net sales` : undefined },
    { label: 'Top lead source', value: s ? s.topSource : null, sublabel: s?.topSourceRevenue != null ? money(s.topSourceRevenue) : undefined },
    { label: 'Quote conversion', percent: quotationAnalytics.value ? (quotationAnalytics.value.conversion_rate as number) : null, sublabel: 'quotes won / total' },
    { label: 'Sources tracked', value: s ? String(s.sourceCount) : null, sublabel: 'excludes unattributed' },
  ]
})

// ── Cash vs Credit panels: arithmetic on payload fields only ──────────────
const DSO_TARGET = 30 // the `good` cut of `dsoSeverity`
const creditRatio = computed(() => asNumber(paymentMix.value.credit_ratio) ?? null)
// Working capital bridge. Three measures, three scales: per-day sales (flows), days, and receivables
// (a stock). Each bar is scaled only against bars of its own measure; a row never fills its own track.
interface BridgeBar { text: string; width: number; fill: string }
interface BridgeRow { label: string; bars: BridgeBar[]; marker?: { at: number; text: string } }
const bridge = computed<{ measure: string; rows: BridgeRow[] }[]>(() => {
  const daily = asNumber(fulfillment.value.avg_daily_sales)
  const ar = asNumber(fulfillment.value.total_receivables)
  const d = dso.value
  if (!daily || ar == null || d === null) return []
  const flows: BridgeRow[] = [
    { label: 'Net sales per day', bars: [{ text: `${money(daily)} / day`, width: 100, fill: 'bg-accent' }] },
  ]
  if (creditRatio.value != null) {
    flows.push({
      label: `Credit portion (${pct(creditRatio.value)})`,
      bars: [{ text: `${money((daily * creditRatio.value) / 100)} / day`, width: creditRatio.value, fill: 'bg-accent' }],
    })
  }
  const longest = Math.max(d, DSO_TARGET)
  const stock: BridgeRow[] = [{ label: 'Receivables outstanding', bars: [{ text: money(ar), width: 100, fill: 'bg-accent' }] }]
  const withinTarget = Math.min(ar, DSO_TARGET * daily)
  stock.push({ label: `Within ${DSO_TARGET} days of sales`, bars: [{ text: money(withinTarget), width: (withinTarget / ar) * 100, fill: 'bg-surface-green-3' }] })
  const excess = ar - DSO_TARGET * daily
  if (excess > 0) {
    stock.push({ label: 'Beyond target', bars: [{ text: money(excess), width: (excess / ar) * 100, fill: 'bg-surface-red-2' }] })
  }
  return [
    { measure: 'Net sales per day', rows: flows },
    {
      measure: 'Days',
      rows: [{
        label: 'Collection period (DSO)',
        bars: [{ text: fmtDays(d, 1), width: (d / longest) * 100, fill: 'bg-accent' }],
        marker: { at: (DSO_TARGET / longest) * 100, text: `${DSO_TARGET}-day target` },
      }],
    },
    { measure: 'Receivables', rows: stock },
  ]
})

// ── Sales Reps: concentration bar + spotlight cards ───────────────────────
interface RepRow { sales_person: string; sales_person_name?: string; total_revenue: number; margin_pct: number; gross_profit: number; avg_order_value: number; total_orders: number; unique_customers: number; rank: number }
const repName = (r: RepRow) => r.sales_person_name || r.sales_person
const rankedReps = computed(() =>
  [...((salesReps.value.reps ?? []) as RepRow[])].sort((a, b) => b.total_revenue - a.total_revenue),
)
// Share of team net sales by rep, ranked, with the tail as one named row.
const REP_BARS = 8
const repShareConfig = computed(() => {
  const team = asNumber(salesReps.value.total_team_revenue)
  const reps = rankedReps.value
  if (!team || !reps.length) return null
  const rows = reps.slice(0, REP_BARS).map(r => ({ rep: repName(r), 'Share of team net sales': (r.total_revenue / team) * 100 }))
  const tail = reps.slice(REP_BARS)
  if (tail.length) {
    rows.push({ rep: `Other reps (${tail.length})`, 'Share of team net sales': (tail.reduce((s, r) => s + r.total_revenue, 0) / team) * 100 })
  }
  return {
    data: rows,
    title: '',
    xAxis: { key: 'rep', type: 'category' as const },
    yAxis: { title: '', yMin: 0 },
    swapXY: true,
    series: [{ name: 'Share of team net sales', type: 'bar' as const, scenario: 'AC' as const, showDataLabels: true }],
  }
})

// Quotation funnel: one bar per stage on one count scale.
const quotationFunnelConfig = computed(() => {
  const q = quotationAnalytics.value
  if (!q) return null
  const stages: [string, unknown][] = [['Total quotes', q.total], ['Won', q.won], ['Open or expired', q.pending], ['Lost', q.lost]]
  return {
    data: stages.map(([stage, n]) => ({ stage, Quotes: asNumber(n) ?? 0 })),
    title: '',
    xAxis: { key: 'stage', type: 'category' as const },
    yAxis: { title: '', yMin: 0 },
    swapXY: true,
    series: [{ name: 'Quotes', type: 'bar' as const, scenario: 'AC' as const, showDataLabels: true }],
  }
})

// ── In-table bars and sparklines (rankings and time series are drawn, not tabulated) ───
/** Length of an in-cell bar as a percentage of the largest value in its column; zero baseline, never negative. */
const barWidth = (value: number | null | undefined, max: number): string =>
  `${max > 0 && typeof value === 'number' ? Math.max(0, Math.min(100, (value / max) * 100)) : 0}%`
const colMax = (rows: { [k: string]: unknown }[], key: string): number =>
  rows.reduce((m, r) => Math.max(m, asNumber(r[key]) ?? 0), 0)
const repMaxRevenue = computed(() => colMax((salesReps.value.reps ?? []) as Record<string, unknown>[], 'total_revenue'))
const attributionMaxRevenue = computed(() => colMax(attributionRows.value, 'revenue'))
const topMarginItems = computed(() => ((margins.value.top_margin_items as Record<string, unknown>[]) ?? []).slice(0, 8))
const lowMarginItems = computed(() => ((margins.value.low_margin_items as Record<string, unknown>[]) ?? []).slice(0, 8))
const marginItemsMax = computed(() => Math.max(colMax(topMarginItems.value, 'margin_pct'), colMax(lowMarginItems.value, 'margin_pct')))

const SPARK_W = 120
const SPARK_H = 28
/** One row of a dimension table as a sparkline: months on a zero baseline, history solid, FC dotted. */
function sparkline(row: DimRow, periods: string[], forecastPeriods: Set<string>) {
  const vals = periods.map(p => row.values[p]?.revenue ?? 0)
  const max = Math.max(...vals, 0) || 1
  const pts = vals.map((v, i) => ({
    x: periods.length > 1 ? (i / (periods.length - 1)) * SPARK_W : SPARK_W / 2,
    y: SPARK_H - (v / max) * SPARK_H,
    fc: forecastPeriods.has(periods[i]),
  }))
  const line = (a: typeof pts) => a.map(p => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')
  const firstFc = pts.findIndex(p => p.fc)
  return {
    actual: line(firstFc === -1 ? pts : pts.slice(0, firstFc)),
    forecast: firstFc === -1 ? '' : line(pts.slice(Math.max(0, firstFc - 1))),
    actualTotal: periods.reduce((s, p) => s + (forecastPeriods.has(p) ? 0 : (row.values[p]?.revenue ?? 0)), 0),
    forecastTotal: periods.reduce((s, p) => s + (forecastPeriods.has(p) ? (row.values[p]?.revenue ?? 0) : 0), 0),
  }
}

// ── Forecasts: model health + scenarios ───────────────────────────────────
const forecastRange = computed(() => {
  const rows = salesForecast.value?.forecast ?? []
  const lows = rows.map(r => r.yhat_lower).filter((v): v is number => typeof v === 'number')
  const ups = rows.map(r => r.yhat_upper).filter((v): v is number => typeof v === 'number')
  return { lows, ups, complete: rows.length > 0 && lows.length === rows.length && ups.length === rows.length }
})
const modelHealth = computed(() => {
  const sf = salesForecast.value
  if (!sf) return []
  const m = sf.metrics ?? {}
  const { lows, ups, complete } = forecastRange.value
  const range = sf.data_range
  return [
    { label: 'Method', value: methodLabel.value },
    { label: 'Training points', value: m.n_points == null ? NO_VALUE : `${num(m.n_points)} daily observations` },
    { label: 'Training window', value: range?.start && range?.end ? `${formatDate(range.start)} to ${formatDate(range.end)}` : NO_VALUE },
    { label: 'sMAPE', value: m.smape == null ? NO_VALUE : pct(m.smape) },
    { label: 'RMSE', value: m.rmse == null ? NO_VALUE : money(m.rmse) },
    { label: 'MAE', value: m.mae == null ? NO_VALUE : money(m.mae) },
    { label: 'Daily interval', value: complete ? `${money(Math.min(...lows))} to ${money(Math.max(...ups))}` : NO_VALUE },
  ]
})
const scenarioRows = computed(() => {
  const { lows, ups, complete } = forecastRange.value
  const base = salesForecast.value?.forecast_summary?.total_forecast
  if (!complete || base == null) return []
  const sum = (xs: number[]) => xs.reduce((s, v) => s + v, 0)
  return [
    { name: 'Downside', note: sum(lows) > 0 ? 'Sum of the daily lower bound' : 'The daily lower bound floors at zero, so there is no usable downside', amount: sum(lows) || null },
    { name: 'Base', note: 'Sum of the daily point forecast', amount: base },
    { name: 'Upside', note: 'Sum of the daily upper bound', amount: sum(ups) },
  ]
})
</script>

<template>
  <!-- ═══ Revenue Overview ═══ -->
  <OverviewTemplate
    v-if="activeTab === 'rev-overview'"
    :brief="verdict"
    :as-of="data.analysis_date as string | undefined"
    :kpis="overviewKpis"
    :currency="props.currency"
    :chart-title="monthlyChartTitle"
    :chart-hint="monthlyTrendRows.some(m => m.is_partial) ? 'Complete months; the muted column is the month in progress' : undefined"
    :sources="TAB_SOURCES['rev-overview']"
    :footnote="trailing12.basis ? `Growth: trailing 12 months vs the 12 before, ${trailing12.basis}` : undefined"
    :retrieved="data.analysis_date as string | undefined"
    :exceptions="attentionItems"
    :empty="!monthlyTrendRows.length && !((summary.total_revenue ?? 0) > 0)"
  >
    <template #hero>{{ windowLabel }}</template>

    <template #empty>
      <OverviewEmptyState
        title="No revenue in this period"
        text="There are no submitted Sales Invoices in the selected window. Widen the date range, or submit invoices to see revenue here."
        :steps="['Monthly revenue', 'Margin', 'Days sales outstanding', 'Fulfilment']"
      />
    </template>

    <template #chart>
      <template v-if="monthlyTrendConfig">
        <IntelligenceChart :config="monthlyTrendConfig" :value-format="moneyCompact" :class="monthlyVarianceConfig ? 'h-72' : 'h-80'" />
        <IntelligenceChart
          v-if="monthlyVarianceConfig"
          :config="monthlyVarianceConfig"
          :value-format="moneyCompact"
          hide-legend
          class="mt-1 h-32"
        />
      </template>
      <div v-else class="flex h-56 items-center justify-center text-sm text-ink-gray-6">No trend data</div>
      <List v-if="monthlyTrendConfig" class="sr-only" :columns="['minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)']" aria-label="Net sales per month">
        <ListHeader>
          <ListHeaderCell>Period</ListHeaderCell>
          <ListHeaderCell>Net sales</ListHeaderCell>
          <ListHeaderCell>PY</ListHeaderCell>
        </ListHeader>
        <ListRows :items="monthlyTrendRows" row-key="period" v-slot="{ item: m }">
          <ListRow>
            <ListCell>{{ formatPeriod(m.period) }}{{ m.is_partial ? ' (month in progress)' : '' }}</ListCell>
            <ListCell>{{ money(m.revenue) }}</ListCell>
            <ListCell>{{ m.py_revenue != null ? money(m.py_revenue) : NO_VALUE }}</ListCell>
          </ListRow>
        </ListRows>
      </List>
    </template>

    <template #panels>
      <!-- Period comparison: current | like-for-like prior | year-ago -->
      <section class="flex min-w-0 flex-col overflow-hidden rounded-lg border border-outline-gray-1 bg-card">
        <div class="flex items-center justify-between gap-2 border-b border-outline-gray-1 px-4 py-3">
          <h3 class="subhead">Period comparison</h3>
          <span class="text-xs text-ink-gray-7">{{ formatPeriod(currentMonth.period) }} vs prior periods</span>
        </div>
        <div class="flex flex-1 flex-col divide-y divide-outline-gray-1">
          <div class="flex-1 p-4">
            <p class="mb-1 text-xs text-ink-gray-6">{{ formatPeriod(currentMonth.period) }} (AC{{ currentMonthPartial ? ', month in progress' : '' }})</p>
            <p class="tnum text-xl font-bold text-ink-gray-9">{{ money(currentMonth.revenue) }}</p>
            <p class="mt-1 text-xs text-ink-gray-6">
              {{ num(currentMonth.transactions) }} orders
              <template v-if="currentMonth.aov"> · AOV {{ money(currentMonth.aov) }}</template>
            </p>
          </div>
          <div class="flex-1 p-4">
            <div class="mb-1 flex items-baseline justify-between gap-2">
              <p class="text-xs text-ink-gray-6">Prior month, same days</p>
              <span v-if="momGrowth !== null && (lastMonth.revenue ?? 0) > 0" :class="['shrink-0 text-xs font-bold tnum', deltaInk(momGrowth)]">
                {{ fmtSigned(momGrowth, { unit: '%' }) }}
              </span>
            </div>
            <p class="tnum text-lg font-semibold text-ink-gray-9">{{ money(lastMonth.revenue) }}</p>
            <p class="mt-1 text-xs text-ink-gray-6">{{ num(lastMonth.transactions) }} orders</p>
            <p v-if="basisOf('mom_basis')" class="mt-1 text-xs text-ink-gray-7">{{ basisOf('mom_basis') }}</p>
          </div>
          <div class="flex-1 p-4">
            <div class="mb-1 flex items-baseline justify-between gap-2">
              <p class="text-xs text-ink-gray-6">PY, same days</p>
              <span v-if="yoyGrowth !== null && (lastYearMonth.revenue ?? 0) > 0" :class="['shrink-0 text-xs font-bold tnum', deltaInk(yoyGrowth)]">
                ΔPY, month to date {{ fmtSigned(yoyGrowth, { unit: '%' }) }}
              </span>
            </div>
            <p class="tnum text-lg font-semibold text-ink-gray-9">{{ money(lastYearMonth.revenue) }}</p>
            <p class="mt-1 text-xs text-ink-gray-6">{{ num(lastYearMonth.transactions) }} orders</p>
            <p v-if="basisOf('yoy_basis')" class="mt-1 text-xs text-ink-gray-7">{{ basisOf('yoy_basis') }}</p>
          </div>
        </div>
      </section>

      <!-- Operations and cash: what the strip does not carry -->
      <section class="flex min-w-0 flex-col overflow-hidden rounded-lg border border-outline-gray-1 bg-card">
        <div class="border-b border-outline-gray-1 px-4 py-3">
          <h3 class="subhead">Operations and cash</h3>
        </div>
        <dl class="flex flex-1 flex-col divide-y divide-outline-gray-1">
          <div v-for="f in opsFigures" :key="f.label" class="flex-1 p-4">
            <dt class="mb-1 text-xs text-ink-gray-6">{{ f.label }}</dt>
            <dd class="tnum text-lg font-semibold text-ink-gray-9">{{ f.value }}</dd>
            <dd v-if="f.sublabel" class="mt-1 text-xs text-ink-gray-7">{{ f.sublabel }}</dd>
          </div>
        </dl>
      </section>
    </template>
  </OverviewTemplate>

  <!-- ═══ Cash vs Credit ═══ -->
  <div v-if="activeTab === 'rev-payment'">
    <BriefBlock class="mb-6" :brief="paymentBrief">
      <StatStrip :items="paymentStrip" :currency="props.currency" />
    </BriefBlock>
    <section v-if="bridge.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card">
      <h3 class="border-b border-outline-gray-1 px-4 py-3 text-base font-semibold text-ink-gray-9">Working capital bridge: net sales per day, collection days and receivables in {{ props.currency }}</h3>
      <p class="px-4 pt-3 text-xs text-ink-gray-7">Each group has its own scale: a bar is compared only with the bars in its group.</p>
      <div class="space-y-5 p-4">
        <div v-for="group in bridge" :key="group.measure">
          <p class="mb-2 text-xs font-semibold text-ink-gray-7">{{ group.measure }}</p>
          <div class="space-y-2">
            <div v-for="row in group.rows" :key="row.label" class="grid grid-cols-1 gap-1 text-sm sm:grid-cols-[14rem_1fr] sm:items-center sm:gap-3">
              <span class="text-ink-gray-7">{{ row.label }}</span>
              <div class="relative min-w-0" :class="row.marker ? 'pb-4' : ''">
                <div v-for="bar in row.bars" :key="bar.text" class="flex items-center gap-2">
                  <div class="h-4 shrink-0 rounded-sm" :class="bar.fill" :style="{ width: `${Math.max(0, Math.min(100, bar.width)) * 0.7}%` }" />
                  <span class="tnum whitespace-nowrap text-xs text-ink-gray-9">{{ bar.text }}</span>
                </div>
                <template v-if="row.marker">
                  <div class="absolute top-0 h-4 w-px bg-surface-gray-7" :style="{ left: `${row.marker.at * 0.7}%` }" aria-hidden="true" />
                  <span class="absolute top-4 -translate-x-1/2 whitespace-nowrap text-xs text-ink-gray-7" :style="{ left: `${row.marker.at * 0.7}%` }">{{ row.marker.text }}</span>
                </template>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <div class="mt-6">
      <SectionHeader
        variant="caption"
        title="Cash and credit as a share of each day's net sales, %"
        hint="Cash is the lower segment, credit the upper. Days with no invoices are left out."
        :level="3"
      />
      <div v-if="dailyCashConfig" class="mt-4">
        <IntelligenceChart :config="dailyCashConfig" :value-format="(v) => pct(v)" class="h-64" />
      </div>
      <div v-else class="mt-4 text-center py-8 text-ink-gray-6 bg-surface-gray-1 rounded-lg border border-outline-gray-1">No daily data available</div>
    </div>

  </div>

  <!-- ═══ Sales Reps ═══ -->
  <div v-if="activeTab === 'rev-reps'">
    <BriefBlock class="mb-6" :brief="tabBriefs['rev-reps']">
      <StatStrip :items="repsStrip" :currency="props.currency" />
      <p v-if="(unattributedRevenue ?? 0) >= 1" class="text-sm text-ink-gray-7">
        + {{ money(unattributedRevenue) }} ({{ pct(salesReps.unattributed_revenue_pct as number) }}) invoiced with no reconciling Sales Team allocation
      </p>
    </BriefBlock>
    <section v-if="repShareConfig" class="mb-6 min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4">
      <SectionHeader variant="caption" title="Share of team net sales by sales person, %" :hint="windowLabel" :level="3" />
      <IntelligenceChart
        :config="repShareConfig"
        :value-format="(v) => pct(v)"
        hide-legend
        class="mt-3"
        :style="{ height: `${Math.max(12, repShareConfig.data.length * 2.25 + 2)}rem` }"
      />
    </section>

    <SectionHeader variant="caption" :title="`Net sales, gross profit and gross margin % by sales person in ${props.currency}`" :hint="windowLabel" :level="3" />
    <p v-if="marginBaseline !== null" class="mt-1 text-sm text-ink-gray-7">
      A dot marks a margin below 80% of the blended {{ pct(marginBaseline) }}.
    </p>
    <ScrollX class="mt-4" label="Sales rep leaderboard">
      <List class="list-row-px-3 min-w-[64rem] text-sm" :columns="['2.5rem', 'minmax(10rem,1fr)', '12rem', '7rem', '6rem', '5rem', '7rem', '6rem', '7rem']" aria-label="Sales rep leaderboard">
        <ListHeader class="bg-surface-gray-1 text-ink-gray-7">
          <ListHeaderCell>#</ListHeaderCell>
          <ListHeaderCell>Sales person</ListHeaderCell>
          <ListHeaderCell class="justify-end">Net sales</ListHeaderCell>
          <ListHeaderCell class="justify-end">Gross profit</ListHeaderCell>
          <ListHeaderCell class="justify-end">Gross margin %</ListHeaderCell>
          <ListHeaderCell class="justify-end">Orders</ListHeaderCell>
          <ListHeaderCell class="justify-end">AOV</ListHeaderCell>
          <ListHeaderCell class="justify-end">Customers</ListHeaderCell>
          <ListHeaderCell class="justify-end">Incentives</ListHeaderCell>
        </ListHeader>
        <ListRows :items="(salesReps.reps as Record<string, unknown>[])" row-key="sales_person" v-slot="{ item: rep }">
          <ListRow class="py-2">
            <ListCell class="tnum text-ink-gray-7" :aria-label="`Rank ${rep.rank}`">{{ rep.rank }}</ListCell>
            <ListCell class="font-medium text-ink-gray-8" :title="rep.sales_person as string">
              <span class="truncate">{{ (rep.sales_person_name as string) || (rep.sales_person as string) }}</span>
            </ListCell>
            <ListCell class="justify-end gap-2 font-bold text-ink-gray-9 tnum">
              <span class="h-2 w-16 shrink-0" aria-hidden="true"><span class="block h-full rounded-sm bg-accent" :style="{ width: barWidth(rep.total_revenue as number, repMaxRevenue) }" /></span>
              <span class="w-24 text-right">{{ money(rep.total_revenue as number) }}</span>
            </ListCell>
            <ListCell class="justify-end text-ink-gray-7 tnum">{{ money(rep.gross_profit as number) }}</ListCell>
            <ListCell class="justify-end">
              <StatusDot v-if="belowBlended(rep.margin_pct as number)" severity="high" :label="pct(rep.margin_pct as number)" class="tnum" />
              <span v-else class="tnum text-ink-gray-7">{{ pct(rep.margin_pct as number) }}</span>
            </ListCell>
            <ListCell class="justify-end text-ink-gray-7 tnum">{{ num(rep.total_orders as number) }}</ListCell>
            <ListCell class="justify-end text-ink-gray-7 tnum">{{ money(rep.avg_order_value as number) }}</ListCell>
            <ListCell class="justify-end text-ink-gray-7 tnum">{{ num(rep.unique_customers as number) }}</ListCell>
            <ListCell class="justify-end text-ink-gray-7 tnum">{{ money(rep.total_incentives as number) }}</ListCell>
          </ListRow>
        </ListRows>
      </List>
    </ScrollX>
  </div>

  <!-- ═══ Margins ═══ -->
  <div v-if="activeTab === 'rev-margins'" class="space-y-6">
    <BriefBlock :brief="tabBriefs['rev-margins']">
      <StatStrip :items="marginsStrip" :currency="props.currency" />
    </BriefBlock>
    <p v-if="(margins.uncosted_items_excluded as number) > 0" class="text-sm text-ink-gray-6">
      {{ margins.uncosted_items_excluded }} item(s) still lack recorded cost ({{ money(margins.uncosted_revenue as number) }} net sales) and are held out of the rankings below.
    </p>


    <!-- Margin trend chart -->
    <div class="bg-surface-white rounded-lg border border-outline-gray-1 p-6">
      <SectionHeader
        variant="caption"
        :title="`Net sales per month in ${props.currency} and gross margin %, AC`"
        hint="Columns: net sales, left axis. Line: gross margin % of net sales, right axis. The muted column is the month in progress and has no margin point."
        :level="3"
      />
      <div v-if="marginChartConfig" class="mt-4">
        <IntelligenceChart :config="marginChartConfig" :value-format="(v, s) => (s === 'Gross margin %' ? pct(v) : moneyCompact(v))" class="h-72 sm:h-80" />
      </div>
      <p v-else class="mt-4 text-center py-12 text-ink-gray-6 text-sm">No margin history available.</p>
    </div>

    <div>
      <!-- Where profit comes from -->
      <SectionHeader variant="caption" :title="`Gross profit by product group in ${props.currency}, ${windowLabel}`"
        hint="Product groups ranked by share of total gross profit" :level="3" />
      <p v-if="marginBaseline !== null" class="mt-1 text-sm text-ink-gray-7">
        A dot marks a margin below 80% of the blended {{ pct(marginBaseline) }}.
      </p>
      <ScrollX class="mt-4" label="Product groups">
        <List class="list-row-px-3 min-w-[40rem] text-sm" :columns="['minmax(10rem,1fr)', '7rem', '7rem', '10rem', '6rem']" aria-label="Product groups by revenue, gross profit, share of total gross profit, and margin.">
          <ListHeader class="bg-surface-gray-1 text-ink-gray-7">
            <ListHeaderCell>Product group</ListHeaderCell>
            <ListHeaderCell class="justify-end">Net sales</ListHeaderCell>
            <ListHeaderCell class="justify-end">Gross profit</ListHeaderCell>
            <ListHeaderCell class="justify-end">Share of gross profit</ListHeaderCell>
            <ListHeaderCell class="justify-end">Gross margin %</ListHeaderCell>
          </ListHeader>
          <ListRows :items="marginGroups" row-key="item_group" v-slot="{ item: pg }">
            <ListRow class="py-2">
              <ListCell class="text-ink-gray-8">
                <span class="truncate">{{ pg.item_group || 'Uncategorized' }}</span>
                <span v-if="pg.item_group === ROOT_ITEM_GROUP" class="ml-2 shrink-0 text-ink-gray-7">(no product group set)</span>
              </ListCell>
              <ListCell class="justify-end text-ink-gray-8 tnum">{{ money(pg.revenue as number) }}</ListCell>
              <ListCell class="justify-end text-ink-gray-7 tnum">{{ money(pg.gross_profit as number) }}</ListCell>
              <ListCell class="justify-end gap-2">
                <div class="h-1.5 w-16 rounded-full bg-surface-gray-3 overflow-hidden" aria-hidden="true">
                  <div class="h-full rounded-full bg-accent" :style="{ width: Math.min(100, pg.gp_share as number) + '%' }"></div>
                </div>
                <span class="tnum text-ink-gray-7 w-12 text-right">{{ pct(pg.gp_share as number) }}</span>
              </ListCell>
              <ListCell class="justify-end">
                <StatusDot v-if="belowBlended(pg.margin_pct as number)" severity="high" :label="pct(pg.margin_pct as number)" class="tnum" />
                <span v-else class="tnum text-ink-gray-8">{{ pct(pg.margin_pct as number) }}</span>
              </ListCell>
            </ListRow>
          </ListRows>
        </List>
      </ScrollX>
    </div>

    <!-- Protect / Fix leaderboards, side by side under the full-width table -->
    <div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <div
        v-for="block in [
          { key: 'protect', title: 'Protect: highest gross margin %', hint: 'Top sellers by margin; guard their pricing and supply', items: topMarginItems },
          { key: 'fix', title: 'Fix: lowest gross margin %', hint: 'Sellers dragging the blended margin down', items: lowMarginItems },
        ]"
        :key="block.key"
      >
        <SectionHeader variant="caption" :title="block.title" :hint="block.hint" :level="3" />
        <div class="mt-2 divide-y divide-outline-gray-1">
          <div v-for="item in block.items" :key="item.item_code as string" class="flex items-center gap-2 py-1.5 text-sm">
            <span class="min-w-0 flex-1 truncate text-ink-gray-8" :title="`${item.item_code} - ${item.item_name}`">{{ item.item_code }}: {{ item.item_name }}</span>
            <span class="tnum shrink-0 text-ink-gray-7">{{ money(item.revenue as number) }}</span>
            <span class="h-2 w-16 shrink-0" aria-hidden="true"><span class="block h-full rounded-sm bg-accent" :style="{ width: barWidth(item.margin_pct as number, marginItemsMax) }" /></span>
            <span class="w-14 shrink-0 text-right font-semibold text-ink-gray-9 tnum">{{ pct(item.margin_pct as number) }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- ═══ Forecasts ═══ -->
  <div v-if="activeTab === 'rev-forecasts'">
    <BriefBlock class="mb-6" :brief="tabBriefs['rev-forecasts']">
      <StatStrip v-if="salesForecast" :items="forecastStrip" :currency="props.currency" />
    </BriefBlock>
    <p v-if="forecastStaleDays > 1" class="mb-6 text-sm text-ink-gray-7">
      The latest invoice is {{ fmtDays(forecastStaleDays) }} old, so the projection starts today rather than the day after the last sale.
    </p>
    <div class="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
      <section v-if="modelHealth.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card">
        <h3 class="border-b border-outline-gray-1 px-4 py-3 text-base font-semibold text-ink-gray-9">Model health</h3>
        <dl class="tnum divide-y divide-outline-gray-1 text-sm">
          <div v-for="row in modelHealth" :key="row.label" class="flex justify-between gap-3 px-4 py-2">
            <dt class="text-ink-gray-7">{{ row.label }}</dt>
            <dd class="font-medium text-ink-gray-9">{{ row.value }}</dd>
          </div>
        </dl>
      </section>
      <section v-if="dailyForecastConfig" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card">
        <h3 class="border-b border-outline-gray-1 px-4 py-3 text-base font-semibold text-ink-gray-9">FC net sales per day in {{ props.currency }}, next {{ forecastDays }} days, with interval</h3>
        <p class="px-4 pt-3 text-xs text-ink-gray-7">Dotted line: FC. Shaded band: lower to upper bound of the interval.</p>
        <div class="p-4"><IntelligenceChart :config="dailyForecastConfig" :value-format="moneyCompact" hide-legend class="h-72" /></div>
      </section>
    </div>
    <div class="mb-6">
      <section v-if="scenarioRows.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card">
        <h3 class="border-b border-outline-gray-1 px-4 py-3 text-base font-semibold text-ink-gray-9">FC net sales scenarios over {{ forecastDays }} days in {{ props.currency }}</h3>
        <ul class="divide-y divide-outline-gray-1">
          <li v-for="s in scenarioRows" :key="s.name" class="flex items-center justify-between gap-3 px-4 py-3">
            <div class="min-w-0">
              <p class="text-sm font-semibold text-ink-gray-9">{{ s.name }}</p>
              <p class="text-xs text-ink-gray-7">{{ s.note }}</p>
            </div>
            <p class="tnum text-lg font-semibold text-ink-gray-9">{{ money(s.amount) }}</p>
          </li>
        </ul>
      </section>
    </div>

    <!-- Revenue trend & projection -->
    <div class="mb-6 bg-surface-white rounded-lg border border-outline-gray-1 p-6">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <SectionHeader variant="caption" :title="`Net sales per month in ${props.currency}, AC and FC`"
          :hint="`Solid line: AC. Dotted line: FC.${currentMonthPartial ? ` ${formatPeriod(currentMonth.period)} is a month in progress, so its AC point is a part month.` : ''}`" :level="3" />
        <Button variant="subtle" theme="gray" :loading="isTraining === 'sales'" :disabled="!!isTraining" @click="trainForecasts('sales')">
          Retrain model
        </Button>
      </div>
      <p v-if="trainingStatus" class="mt-2 text-sm" :class="trainingOk ? 'text-ink-gray-8' : 'text-neg'">{{ trainingStatus }}</p>
      <div v-if="revenueProjectionConfig" class="mt-4 h-64 sm:h-72 lg:h-80">
        <IntelligenceChart :config="revenueProjectionConfig" :value-format="moneyCompact" class="h-64 sm:h-72 lg:h-80" />
      </div>
      <div v-else-if="isLoadingDimensional" class="mt-4 text-center py-12 text-ink-gray-6">
        <p class="text-sm">Loading net sales trend…</p>
      </div>
      <div v-else class="mt-4 text-center py-12 text-ink-gray-6">
        <p class="font-medium text-ink-gray-7">No forecast available yet</p>
        <p class="text-xs">Click “Retrain model” to generate projections</p>
      </div>
    </div>

    <div class="grid grid-cols-1 gap-6 xl:grid-cols-2">
    <!-- Dimensional forecast by product group -->
    <div class="min-w-0">
      <SectionHeader variant="caption" :title="`Net sales by product group in ${props.currency}: AC total, FC total and monthly trend`"
        hint="Trend: months on a zero baseline, solid is AC and dotted is FC. Bars compare groups on the same scale." :level="3" />
      <div v-if="productGroupSpark.rows.length" class="mt-4 overflow-hidden bg-surface-white rounded-lg border border-outline-gray-1">
        <ScrollX label="Net sales by product group">
        <List class="list-row-px-3 min-w-[31rem] text-sm" :columns="['minmax(6rem,1fr)', '8.5rem', '8.5rem', '7.5rem']" aria-label="Net sales by product group, AC total, FC total and monthly trend">
          <ListHeader class="bg-surface-gray-1 text-ink-gray-7">
            <ListHeaderCell>Product group</ListHeaderCell>
            <ListHeaderCell class="justify-end">AC total</ListHeaderCell>
            <ListHeaderCell class="justify-end">FC total</ListHeaderCell>
            <ListHeaderCell>Monthly trend</ListHeaderCell>
          </ListHeader>
          <ListRows :items="productGroupSpark.rows" :row-key="(_, idx) => idx" v-slot="{ item: row }">
            <ListRow class="py-2">
              <ListCell class="font-medium text-ink-gray-8" :title="row.name"><span class="truncate">{{ row.name }}</span></ListCell>
              <ListCell class="justify-end gap-2 text-ink-gray-9 tnum">
                <span class="h-2 w-8 shrink-0" aria-hidden="true"><span class="block h-full rounded-sm bg-accent" :style="{ width: barWidth(row.actualTotal, productGroupSpark.max) }" /></span>
                <span class="w-24 text-right">{{ money(row.actualTotal) }}</span>
              </ListCell>
              <ListCell class="justify-end gap-2 text-ink-gray-7 tnum">
                <span class="h-2 w-8 shrink-0" aria-hidden="true"><span class="block h-full rounded-sm bg-surface-gray-4" :style="{ width: barWidth(row.forecastTotal, productGroupSpark.max) }" /></span>
                <span class="w-24 text-right">{{ money(row.forecastTotal) }}</span>
              </ListCell>
              <ListCell>
                <svg :viewBox="`0 0 ${SPARK_W} ${SPARK_H}`" :width="SPARK_W" :height="SPARK_H" class="overflow-visible" role="img" :aria-label="`${row.name}: monthly net sales trend`">
                  <polyline :points="row.actual" fill="none" style="stroke: var(--app-accent)" stroke-width="1.5" />
                  <polyline v-if="row.forecast" :points="row.forecast" fill="none" style="stroke: var(--app-muted-fill)" stroke-width="1.5" stroke-dasharray="2 3" />
                </svg>
              </ListCell>
            </ListRow>
          </ListRows>
        </List>
        </ScrollX>
        <div class="flex justify-between items-center px-4 py-2 bg-surface-gray-1 border-t border-outline-gray-1">
          <span class="text-sm text-ink-gray-6">
            Showing {{ productGroupPage * 15 + 1 }} - {{ Math.min((productGroupPage + 1) * 15, transposedProductGroupData.rows.length) }}
            of {{ transposedProductGroupData.rows.length }} product groups
          </span>
          <div class="flex gap-2">
            <Button variant="outline" theme="gray" :disabled="productGroupPage === 0" @click="productGroupPage--">Previous</Button>
            <Button variant="outline" theme="gray" :disabled="(productGroupPage + 1) * 15 >= transposedProductGroupData.rows.length" @click="productGroupPage++">Next</Button>
          </div>
        </div>
      </div>
      <div v-else class="text-center py-8 text-ink-gray-6 bg-surface-gray-1 rounded-lg border border-outline-gray-1">
        <p class="text-ink-gray-7">No product group data available</p>
        <p class="text-xs text-ink-gray-6">The forecast returned no product group rows.</p>
      </div>
    </div>

    <!-- Dimensional forecast by territory -->
    <div class="min-w-0">
      <SectionHeader variant="caption" :title="`Net sales by territory in ${props.currency}: AC total, FC total and monthly trend`"
        hint="Trend: months on a zero baseline, solid is AC and dotted is FC. Bars compare territories on the same scale." :level="3" />
      <div v-if="territorySpark.rows.length" class="mt-4 overflow-hidden bg-surface-white rounded-lg border border-outline-gray-1">
        <ScrollX label="Net sales by territory">
        <List class="list-row-px-3 min-w-[31rem] text-sm" :columns="['minmax(6rem,1fr)', '8.5rem', '8.5rem', '7.5rem']" aria-label="Net sales by territory, AC total, FC total and monthly trend">
          <ListHeader class="bg-surface-gray-1 text-ink-gray-7">
            <ListHeaderCell>Territory</ListHeaderCell>
            <ListHeaderCell class="justify-end">AC total</ListHeaderCell>
            <ListHeaderCell class="justify-end">FC total</ListHeaderCell>
            <ListHeaderCell>Monthly trend</ListHeaderCell>
          </ListHeader>
          <ListRows :items="territorySpark.rows" :row-key="(_, idx) => idx" v-slot="{ item: row }">
            <ListRow class="py-2">
              <ListCell class="font-medium text-ink-gray-8" :title="row.name"><span class="truncate">{{ row.name }}</span></ListCell>
              <ListCell class="justify-end gap-2 text-ink-gray-9 tnum">
                <span class="h-2 w-8 shrink-0" aria-hidden="true"><span class="block h-full rounded-sm bg-accent" :style="{ width: barWidth(row.actualTotal, territorySpark.max) }" /></span>
                <span class="w-24 text-right">{{ money(row.actualTotal) }}</span>
              </ListCell>
              <ListCell class="justify-end gap-2 text-ink-gray-7 tnum">
                <span class="h-2 w-8 shrink-0" aria-hidden="true"><span class="block h-full rounded-sm bg-surface-gray-4" :style="{ width: barWidth(row.forecastTotal, territorySpark.max) }" /></span>
                <span class="w-24 text-right">{{ money(row.forecastTotal) }}</span>
              </ListCell>
              <ListCell>
                <svg :viewBox="`0 0 ${SPARK_W} ${SPARK_H}`" :width="SPARK_W" :height="SPARK_H" class="overflow-visible" role="img" :aria-label="`${row.name}: monthly net sales trend`">
                  <polyline :points="row.actual" fill="none" style="stroke: var(--app-accent)" stroke-width="1.5" />
                  <polyline v-if="row.forecast" :points="row.forecast" fill="none" style="stroke: var(--app-muted-fill)" stroke-width="1.5" stroke-dasharray="2 3" />
                </svg>
              </ListCell>
            </ListRow>
          </ListRows>
        </List>
        </ScrollX>
        <div class="flex justify-between items-center px-4 py-2 bg-surface-gray-1 border-t border-outline-gray-1">
          <span class="text-sm text-ink-gray-6">
            Showing {{ territoryPage * 15 + 1 }} - {{ Math.min((territoryPage + 1) * 15, transposedTerritoryData.rows.length) }}
            of {{ transposedTerritoryData.rows.length }} territories
          </span>
          <div class="flex gap-2">
            <Button variant="outline" theme="gray" :disabled="territoryPage === 0" @click="territoryPage--">Previous</Button>
            <Button variant="outline" theme="gray" :disabled="(territoryPage + 1) * 15 >= transposedTerritoryData.rows.length" @click="territoryPage++">Next</Button>
          </div>
        </div>
      </div>
      <div v-else class="mt-4 text-center py-8 text-ink-gray-6 bg-surface-gray-1 rounded-lg border border-outline-gray-1">
        <p class="text-ink-gray-7">No territory data available</p>
        <p class="text-xs text-ink-gray-6">The forecast returned no territory rows.</p>
      </div>
    </div>
    </div>

  </div>

  <!-- ═══ Attribution ═══ -->
  <div v-if="activeTab === 'rev-sources'" class="space-y-6">
    <BriefBlock :brief="sourcesBrief">
      <StatStrip v-if="attributionRows.length" :items="sourcesStrip" :currency="props.currency" />
    </BriefBlock>

    <!-- Revenue by lead source: chart + visible table -->
    <div class="bg-surface-white rounded-lg border border-outline-gray-1 p-6">
      <SectionHeader variant="caption" :title="`Net sales and gross profit by lead source in ${props.currency}, ${windowLabel}, AC`"
        hint="Attributed through the lead → invoice chain. Wide bar: net sales. Narrow bar: gross profit." :level="3" />
      <div class="mt-4 grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
      <div v-if="attributionConfig" class="h-56 sm:h-72 lg:h-80">
        <IntelligenceChart :config="attributionConfig" :value-format="moneyCompact" class="h-56 sm:h-72 lg:h-80" />
      </div>
      <ScrollX v-if="attributionRows.length" label="Revenue by lead source">
        <List class="list-row-px-3 min-w-[38rem] text-sm" :columns="['minmax(5.5rem,1fr)', '8rem', '3.5rem', '6rem', '6rem', '3.5rem', '5.5rem']" aria-label="Net sales, share, gross profit, gross margin %, orders and average order value by lead source">
          <ListHeader class="bg-surface-gray-1 text-ink-gray-7">
            <ListHeaderCell>Source</ListHeaderCell>
            <ListHeaderCell class="justify-end">Net sales</ListHeaderCell>
            <ListHeaderCell class="justify-end">Share</ListHeaderCell>
            <ListHeaderCell class="justify-end">Gross profit</ListHeaderCell>
            <ListHeaderCell class="justify-end">Gross margin %</ListHeaderCell>
            <ListHeaderCell class="justify-end">Orders</ListHeaderCell>
            <ListHeaderCell class="justify-end">AOV</ListHeaderCell>
          </ListHeader>
          <ListRows :items="attributionRows" row-key="source" v-slot="{ item: row }">
            <ListRow class="py-2" :class="row.source === 'Unattributed' ? 'text-ink-gray-5 italic' : ''" tabindex="0" @click="drillSource(row.source)" @keydown.enter="drillSource(row.source)">
              <ListCell class="font-medium text-ink-gray-8"><span class="truncate">{{ row.source }}</span></ListCell>
              <ListCell class="justify-end gap-2 font-bold text-ink-gray-9 tnum">
                <span class="h-2 w-6 shrink-0" aria-hidden="true"><span class="block h-full rounded-sm bg-accent" :style="{ width: barWidth(row.revenue, attributionMaxRevenue) }" /></span>
                <span class="w-24 text-right">{{ money(row.revenue) }}</span>
              </ListCell>
              <ListCell class="justify-end text-ink-gray-6 tnum">{{ pct(row.share) }}</ListCell>
              <ListCell class="justify-end text-ink-gray-7 tnum">{{ money(row.gross_profit) }}</ListCell>
              <ListCell class="justify-end">
                <StatusDot v-if="belowBlended(row.margin_pct)" severity="high" :label="pct(row.margin_pct)" class="tnum" />
                <span v-else class="tnum text-ink-gray-7">{{ pct(row.margin_pct) }}</span>
              </ListCell>
              <ListCell class="justify-end text-ink-gray-7 tnum">{{ num(row.order_count) }}</ListCell>
              <ListCell class="justify-end text-ink-gray-7 tnum">{{ row.order_count > 0 ? money(row.aov) : NO_VALUE }}</ListCell>
            </ListRow>
          </ListRows>
        </List>
      </ScrollX>
      <div v-else class="mt-4 text-center py-8 text-ink-gray-6">
        <p>No invoice in this period traces back to a lead, so there is nothing to attribute.</p>
      </div>
      </div>
    </div>

    <!-- Quotation funnel -->
    <div class="bg-surface-white rounded-lg border border-outline-gray-1 p-6">
      <SectionHeader variant="caption" title="Quotes by outcome, count"
        hint="Quote-to-order conversion and why deals are lost" :level="3" />
      <div v-if="quotationFunnelConfig && quotationAnalytics" class="mt-4 mb-6">
        <IntelligenceChart :config="quotationFunnelConfig" :value-format="(v) => fmtInt(v)" hide-legend class="h-44" />
        <div class="mt-2 flex flex-wrap gap-2">
          <Button variant="ghost" theme="gray" @click="drillOpen('Quotations', { metric: 'quotations', bucket: 'all', period: props.dateFilter })">
            All quotes ({{ num(quotationAnalytics.total as number) }})
          </Button>
          <Button variant="ghost" theme="gray" @click="drillOpen('Quotations won', { metric: 'quotations', bucket: 'won', period: props.dateFilter })">
            Won ({{ num(quotationAnalytics.won as number) }})
          </Button>
          <Button variant="ghost" theme="gray" @click="drillOpen('Quotations open or expired', { metric: 'quotations', bucket: 'pending', period: props.dateFilter })">
            Open or expired ({{ num(quotationAnalytics.pending as number) }})
          </Button>
          <Button variant="ghost" theme="gray" @click="drillOpen('Quotations lost', { metric: 'quotations', bucket: 'lost', period: props.dateFilter })">
            Lost ({{ num(quotationAnalytics.lost as number) }})
          </Button>
        </div>
      </div>
      <p v-if="!quotationAnalytics && !lostReasonsData.length" class="mt-4 text-sm text-ink-gray-7">No quotations in this period.</p>
      <div v-if="lostReasonsData.length" class="mt-6 border-t border-outline-gray-1 pt-6">
        <SectionHeader variant="caption" title="Why quotes are lost, % of lost quotes"
          hint="Largest reason first; the cumulative column shows how few reasons explain most losses" :level="4" />
        <p class="mt-3 text-base font-medium text-ink-gray-9">{{ lostReasonsHeadline }}</p>
        <div class="mt-4 overflow-hidden rounded-lg border border-outline-gray-1">
          <ScrollX label="Why quotes are lost">
            <List class="list-row-px-3 min-w-[34rem] text-sm" :columns="['2rem', 'minmax(8rem,1fr)', '6rem', 'minmax(10rem,1.5fr)', '6rem']" aria-label="Lost quotes by reason: count, share of lost quotes and cumulative share">
              <ListHeader class="bg-surface-gray-1 text-ink-gray-7">
                <ListHeaderCell>#</ListHeaderCell>
                <ListHeaderCell>Reason</ListHeaderCell>
                <ListHeaderCell class="justify-end">Lost quotes</ListHeaderCell>
                <ListHeaderCell>Share of lost quotes</ListHeaderCell>
                <ListHeaderCell class="justify-end">Cumulative</ListHeaderCell>
              </ListHeader>
              <ListRows :items="lostReasonsRanked" row-key="reason" v-slot="{ item: r }">
                <ListRow class="py-2 border-b border-outline-gray-1">
                  <ListCell class="text-ink-gray-6 tnum">{{ r.rank }}</ListCell>
                  <ListCell class="font-medium text-ink-gray-8"><span class="truncate" :title="r.reason">{{ r.reason }}</span></ListCell>
                  <ListCell class="justify-end text-ink-gray-9 tnum">{{ fmtInt(r.count) }}</ListCell>
                  <ListCell class="gap-3">
                    <span class="h-2 flex-1 rounded-full bg-surface-gray-2" role="img" :aria-label="`${r.reason}: ${fmtPct(r.percentage)} of lost quotes`">
                      <span class="block h-full rounded-full bg-accent" :style="{ width: `${Math.max(0, Math.min(100, r.percentage))}%` }" />
                    </span>
                    <span class="w-12 shrink-0 text-right text-ink-gray-9 tnum">{{ fmtPct(r.percentage) }}</span>
                  </ListCell>
                  <ListCell class="justify-end text-ink-gray-7 tnum">{{ fmtPct(r.cumulative) }}</ListCell>
                </ListRow>
              </ListRows>
            </List>
          </ScrollX>
        </div>
      </div>
      <div v-else-if="quotationAnalytics" class="text-center py-8 text-ink-gray-6">
        <p>No lost reason data available</p>
      </div>
    </div>
  </div>
  <p v-if="sourceNote" class="mt-6 text-xs text-ink-gray-7">{{ sourceNote }}</p>
</template>
