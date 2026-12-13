<!-- frontend/src2/dashboard/CustomerSections.vue -->
<!--
  Customer tab-group content for the merged Revenue & Customers dashboard.
  Receives the customer_intelligence payload from the shell and renders 7 tabs:
  Overview, Customers, Geography, Actions, Cohorts, Patterns, Rankings.
  The TerritoryMap lives here (not in Revenue Attribution).
-->
<script setup lang="ts">
defineOptions({ name: 'CustomerSections' })
import { Button, FormControl, Select, Tooltip } from 'frappe-ui'
import {
  List, ListCell, ListHeader, ListHeaderCell, ListHeaderCellSort, ListRow, ListRows,
} from 'frappe-ui/list'
import { apiCall, readFrappeError } from '../helpers/api'
import {
  Search, ChevronRight, Filter, Star,
} from 'lucide-vue-next'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useMediaQuery } from '@vueuse/core'
import { createToast } from '../helpers/toasts'
import TerritoryMap from '../components/TerritoryMap.vue'
import IntelligenceChart from '../components/IntelligenceChart.vue'
import { alphaColor, themeColor } from '../utils/chartTheme'
import {
  formatNumber, formatPercent,
  tierFilterOptions, rfmSegmentFilterOptions, riskFilterOptions,
  getRecentCustomers, addRecentCustomer, actionLabel,
} from '../utils/customerUtils'
import { asNumber, fmtDays, fmtInt, fmtMoney, formatDate, formatMonth, formatPeriodRange, NO_VALUE } from '../utils/format'
import { DEFAULT_DATE_RANGES, FISCAL_PERIOD_RANGES, decodeCustomRange } from '../utils/dateRangePresets'
import { severityFill, scoreSeverity, ragSeverity, prioritySeverity, deltaInk, type Severity } from '../utils/status'
import type { DrillDownParams } from '../composables/useDrillDown'
import SectionHeader from '../components/SectionHeader.vue'
import SkeletonBlock from '../components/SkeletonBlock.vue'
import StatusDot from '../components/StatusDot.vue'
import type { Brief } from '../components/TabBrief.vue'
import { barPct, capRows, cohortShade, quadrantCut as medianCut, quadrantOf as quadrantFor, type Quadrant } from './customerLogic'
import BriefBlock from '../components/BriefBlock.vue'
import StatStrip, { type StatItem } from '../components/StatStrip.vue'
import ScrollX from '../components/financial/ScrollX.vue'
import ShowAllToggle from '../components/ShowAllToggle.vue'

// ── Props & emits ──────────────────────────────────────────────────────────
const props = defineProps<{
  data: Record<string, unknown>
  activeTab: string
  dateFilter: string
  currency: string | null
  drillDownEndpoint: string
}>()

const emit = defineEmits<{
  (e: 'drill-down', endpoint: string, title: string, params: DrillDownParams): void
  (e: 'view-customer', customerId: string): void
}>()

function drillOpen(title: string, params: DrillDownParams) {
  emit('drill-down', props.drillDownEndpoint, title, params)
}

// Long lists open on their first 10 rows; each list has its own "Show all".
const expanded = reactive<Record<string, boolean>>({})
function shown<T>(key: string, rows: T[], limit = 10): T[] {
  return capRows(rows, expanded[key], limit)
}

function viewCustomerDetail(customerId: string) {
  recentCustomerIds.value = addRecentCustomer(customerId)
  emit('view-customer', customerId)
}

// Rankings row -> that customer's invoices over the selected window (D9).
function drillCustomerOrders(c: ScorecardRow) {
  drillOpen(`${c.customer_name} Orders`, { metric: 'top_customers', customer: c.customer, date_filter: props.dateFilter })
}

// ── Types ──────────────────────────────────────────────────────────────────
interface CustomerRow {
  customer_id: string
  customer_name?: string
  territory?: string
  rfm_segment?: string
  clv_tier?: string
  churn_risk?: string
  total_clv?: number
  historical_clv?: number
  predicted_12m_clv?: number
  health_status?: string
  health_score?: number
  order_count?: number
  recency_days?: number
  gross_profit?: number
}

interface ScorecardRow {
  customer: string
  customer_name: string
  revenue: number
  gross_profit: number
  margin_pct: number | null
  months_active: number
  total_months: number
  consistency_score: number
  avg_monthly_spend: number
  clv_tier?: string
  rfm_segment?: string
  churn_risk?: string
  health_status?: string
  health_score?: number
  quadrant?: Quadrant | null
}
interface ScorecardData {
  customers: ScorecardRow[]
  total_months: number
}
type RankSortKey = 'revenue' | 'gross_profit' | 'margin_pct' | 'months_active' | 'consistency_score' | 'health_score'
interface GeoPoint { name: string; value: number }
interface UnmappedTerritory { territory: string; value: number }
interface DayOfWeekDataRow { order_count: number }
interface ActionRec {
  action: string
  priority: string
  description: string
  suggestion: string
}
interface ActionItem {
  customer_id: string
  customer_name?: string
  clv_tier?: string
  health_status?: string
  churn_risk?: string
  historical_clv?: number
  predicted_12m_clv?: number
  outstanding_amount?: number
  recency_days?: number
  recommendations: ActionRec[]
}

// ── Recommendation tier labels ─────────────────────────────────────────────
const REC_TIER_LABELS: Record<number, string> = {
  0: 'Seasonal', 1: 'Rules', 2: 'FBT', 3: 'Popular', 4: 'Explore',
}

// ── State ──────────────────────────────────────────────────────────────────
type Rows = Record<string, unknown>[]
interface PurchasePatterns {
  status?: string
  message?: string
  brief?: Brief | null
  analysis_scope?: { top_percentile?: number; customer_count?: number; transaction_count?: number }
  summary?: { total_orders?: number; total_revenue?: number; peak_day?: string; peak_month?: string }
  day_of_week?: { data?: Rows; peak_day?: string }
  monthly?: { data?: Rows; peak_month?: string }
  seasonal?: { data?: Rows; peak_quarter?: string }
}
interface PeriodRow {
  period_start: string
  period_end: string
  buyers: number
  new: number
  repeat: number
  reactivated: number
}
interface GeoAnalysis {
  territory_geo?: Record<string, unknown>
  customer_group_analysis?: unknown[]
  territory_analysis?: unknown[]
  coverage?: { total_customers?: number; territories_covered?: number; customer_groups_covered?: number; total_revenue?: number }
}
const counts = ref<Record<string, number> | null>(null)
const scorecard = ref<ScorecardData | null>(null)
const isLoadingRankings = ref(false)
// Purchase patterns cached per date filter, so a window change refetches but
// flipping back to a seen window (or between tabs) does not.
const patternsByFilter = ref<Record<string, PurchasePatterns>>({})
const patternsLoadingKey = ref<string | null>(null)
const purchasePatternsData = computed(() => patternsByFilter.value[props.dateFilter] ?? null)
const isLoadingPatterns = computed(() => patternsLoadingKey.value === props.dateFilter && !purchasePatternsData.value)
const activeCutoff = ref('6')
// Period-wise counts: loaded lazily when the "Customers by period" panel opens.
const periodOpen = ref(false)
const periodGran = ref('auto')
const periodData = ref<{ granularity: string | null, periods: PeriodRow[] } | null>(null)

// Rankings filters + sort — all client-side over the one scorecard list.
const rankSearch = ref('')
const rankTier = ref('')
const rankSegment = ref('')
const rankRisk = ref('')
const minRevenue = ref('')
const minGrossProfit = ref('')
const minMargin = ref('')
const minMonths = ref('')
const minScore = ref('')
const rankSort = ref<RankSortKey>('revenue')
const rankDir = ref<'asc' | 'desc'>('desc')
const sortableCols: { key: RankSortKey; label: string }[] = [
  { key: 'revenue', label: 'Net sales' },
  { key: 'gross_profit', label: 'Gross profit' },
  { key: 'margin_pct', label: 'Gross margin %' },
  { key: 'months_active', label: 'Months' },
  { key: 'consistency_score', label: 'Consistency' },
  { key: 'health_score', label: 'Health' },
]

// ── Filters ────────────────────────────────────────────────────────────────
const customerFilter = ref('')
const tierFilter = ref('')
const riskFilter = ref('')
const rfmFilter = ref('')
const recentCustomerIds = ref<string[]>(getRecentCustomers())

// ── Computed data accessors ────────────────────────────────────────────────
const summary = computed(() => (props.data.summary ?? {}) as Record<string, unknown>)
const baseCurrency = computed<string | null>(() => (props.data.base_currency as string) ?? props.currency)
// D1: revenue on this dashboard is tax-exclusive; the payload says so at its root.
const revenueBasisNote = computed(() =>
  props.data.revenue_basis === 'net_of_tax'
    ? `Revenue shown net of tax${baseCurrency.value ? ` in ${baseCurrency.value}` : ''}`
    : null)
const windowLabel = computed(() => {
  const f = props.dateFilter
  const custom = decodeCustomRange(f)
  if (custom) return formatPeriodRange(custom)
  return [...DEFAULT_DATE_RANGES, ...FISCAL_PERIOD_RANGES].find(r => r.value === f)?.label ?? f
})
// IBCS footnotes: where each tab's figures come from.
const TAB_SOURCES: Record<string, string[]> = {
  'cust-overview': ['ERPNext Sales Invoice (net sales, lifetime)', 'ERPNext Customer', 'Nakhoda RFM, CLV and churn model'],
  'cust-list': ['ERPNext Customer', 'ERPNext Sales Invoice', 'Nakhoda CLV, health and churn model'],
  'cust-geography': ['ERPNext Sales Invoice', 'ERPNext Customer and Territory'],
  'cust-actions': ['Nakhoda next-best-action rules on ERPNext Sales Invoice and Payment Entry'],
  'cust-cohorts': ['ERPNext Sales Invoice (first purchase month per customer)'],
  'cust-patterns': ['ERPNext Sales Invoice (top customers by CLV)'],
  'cust-rankings': ['ERPNext Sales Invoice', 'ERPNext Stock Ledger (cost of sales)'],
}
const sourceNote = computed(() => {
  const s = TAB_SOURCES[props.activeTab]
  return s ? `Source: ${s.join('; ')}. Retrieved ${formatDate(props.data.analysis_date as string | undefined)}.` : ''
})
const customers = computed(() => {
  let list: CustomerRow[] = (props.data.customers ?? []) as unknown as CustomerRow[]
  if (customerFilter.value) {
    const search = customerFilter.value.toLowerCase()
    list = list.filter((c: CustomerRow) =>
      // Coerce each field: the payload occasionally carries a non-string
      // (e.g. territory `0` for customers with no territory), and calling
      // `.toLowerCase()` on it throws, crashing the whole tab.
      [c.customer_name, c.customer_id, c.territory, c.rfm_segment]
        .some(v => typeof v === 'string' && v.toLowerCase().includes(search)),
    )
  }
  if (tierFilter.value) list = list.filter(c => c.clv_tier === tierFilter.value)
  if (riskFilter.value) list = list.filter(c => c.churn_risk === riskFilter.value)
  if (rfmFilter.value) list = list.filter(c => c.rfm_segment === rfmFilter.value)
  return list
})

// Cards above the directory. Both read the same customers[] rows the table shows.
const criticalAll = computed(() =>
  ((props.data.customers ?? []) as unknown as CustomerRow[])
    .filter(c => c.churn_risk === 'Critical')
    .sort((a, b) => Number(b.predicted_12m_clv ?? 0) - Number(a.predicted_12m_clv ?? 0)),
)
const criticalTop = computed(() => criticalAll.value.slice(0, 5))
const criticalCount = computed(() => criticalAll.value.length)
const TIER_ORDER = ['Diamond', 'Platinum', 'Gold', 'Silver', 'Bronze']
const tierHealth = computed(() => {
  const by = new Map<string, { accounts: number; atRisk: number; healthy: number; critical: number }>()
  for (const c of (props.data.customers ?? []) as unknown as CustomerRow[]) {
    const tier = c.clv_tier || 'Unrated'
    const row = by.get(tier) ?? { accounts: 0, atRisk: 0, healthy: 0, critical: 0 }
    row.accounts++
    if (c.health_status === 'At Risk') row.atRisk++
    else if (c.health_status === 'Healthy' || c.health_status === 'Excellent') row.healthy++
    else if (c.health_status === 'Critical') row.critical++
    by.set(tier, row)
  }
  const rank = (t: string) => (TIER_ORDER.includes(t) ? TIER_ORDER.indexOf(t) : TIER_ORDER.length)
  return [...by.entries()].sort((a, b) => rank(a[0]) - rank(b[0])).map(([tier, v]) => ({ tier, ...v }))
})
const recentCustomerDetails = computed(() => {
  const allCustomers: CustomerRow[] = (props.data.customers ?? []) as unknown as CustomerRow[]
  return recentCustomerIds.value
    .map((id: string) => allCustomers.find((c: CustomerRow) => c.customer_id === id))
    .filter((c): c is CustomerRow => c !== undefined)
})

// ── Rankings scorecard (unified, filterable, sortable) ──────────────────────
// The scorecard endpoint carries revenue/profit/margin/months/consistency;
// tier, segment, risk and health come from the shell's customer payload,
// joined by customer id so the Rankings tab shares one row per customer.
const rankMeta = computed(() => {
  const m = new Map<string, CustomerRow>()
  for (const c of ((props.data.customers ?? []) as unknown as CustomerRow[])) {
    if (c.customer_id) m.set(String(c.customer_id), c)
  }
  return m
})
// Dot colour carries the quadrant: Stars good, Cash traps bad, Growing the accent, Drag neutral.
const QUADRANT_FILL: Record<Quadrant, string> = {
  Stars: '--app-pos-fill',
  'Cash traps': '--app-neg-fill',
  Growing: '--app-accent',
  Drag: '--ink-gray-6',
}
const quadrantCut = computed(() => medianCut(scorecard.value?.customers ?? []))
const quadrantOf = (r: { margin_pct: number | null; consistency_score: number | null }) => quadrantFor(r, quadrantCut.value)
const QP = { L: 50, R: 540, T: 20, B: 220 }
// Dot area follows lifetime net sales (radius ~ sqrt), so large customers read as large. The
// labelled outliers are the three biggest customers and the highest and lowest margin.
const QUADRANT_OUTLIER_LABELS = 3
const quadrantPlot = computed(() => {
  const cut = quadrantCut.value
  const pts = (scorecard.value?.customers ?? []).filter(r => r.margin_pct != null && r.consistency_score != null)
  if (!cut || pts.length < 2) return null
  const xs = pts.map(r => Number(r.margin_pct))
  const xmin = Math.min(...xs), xmax = Math.max(...xs)
  const ymax = Math.max(...pts.map(r => Number(r.consistency_score)))
  const revMax = Math.max(...pts.map(r => Math.max(Number(r.revenue) || 0, 0)))
  if (xmax === xmin || ymax <= 0) return null
  const px = (v: number) => QP.L + ((v - xmin) / (xmax - xmin)) * (QP.R - QP.L)
  const py = (v: number) => QP.B - (v / ymax) * (QP.B - QP.T)
  const radius = (rev: number) => 2.5 + 6 * Math.sqrt(revMax > 0 ? Math.max(rev, 0) / revMax : 0)
  const byRevenue = [...pts].sort((a, b) => (Number(b.revenue) || 0) - (Number(a.revenue) || 0))
  const labelled = new Set<string>([
    ...byRevenue.slice(0, QUADRANT_OUTLIER_LABELS).map(r => r.customer),
    pts[xs.indexOf(xmin)].customer,
    pts[xs.indexOf(xmax)].customer,
  ])
  const points = pts.map(r => ({
    id: r.customer, name: r.customer_name, margin: Number(r.margin_pct), consistency: Number(r.consistency_score),
    revenue: Number(r.revenue) || 0,
    x: px(Number(r.margin_pct)), y: py(Number(r.consistency_score)), q: quadrantOf(r) as Quadrant,
    r: radius(Number(r.revenue) || 0), label: labelled.has(r.customer),
  }))
  const counts: Record<Quadrant, number> = { Stars: 0, 'Cash traps': 0, Growing: 0, Drag: 0 }
  for (const p of points) counts[p.q]++
  return { points, counts, xmin, xmax, ymax, cx: px(cut.margin), cy: py(cut.consistency), cut }
})
const quadrantStrip = computed<StatItem[]>(() => {
  const c = quadrantPlot.value?.counts
  if (!c) return []
  return [
    { label: 'Stars', value: String(c.Stars), sublabel: 'margin and consistency above median', tone: 'pos' },
    { label: 'Cash traps', value: String(c['Cash traps']), sublabel: 'consistent, margin at or below median', tone: 'neg' },
    { label: 'Growing', value: String(c.Growing), sublabel: 'margin above median, less consistent' },
    { label: 'Drag', value: String(c.Drag), sublabel: 'margin and consistency at or below median' },
  ]
})
const scorecardRows = computed<ScorecardRow[]>(() => {
  const meta = rankMeta.value
  let rows = (scorecard.value?.customers ?? []).map((r) => {
    const md = meta.get(String(r.customer))
    return {
      ...r,
      clv_tier: md?.clv_tier,
      rfm_segment: md?.rfm_segment ?? r.rfm_segment,
      churn_risk: md?.churn_risk,
      health_status: md?.health_status,
      health_score: md?.health_score,
      quadrant: quadrantOf(r),
    } as ScorecardRow
  })
  const q = rankSearch.value.trim().toLowerCase()
  if (q) {
    rows = rows.filter(r =>
      [r.customer_name, r.customer].some(v => typeof v === 'string' && v.toLowerCase().includes(q)))
  }
  if (rankTier.value) rows = rows.filter(r => r.clv_tier === rankTier.value)
  if (rankSegment.value) rows = rows.filter(r => r.rfm_segment === rankSegment.value)
  if (rankRisk.value) rows = rows.filter(r => r.churn_risk === rankRisk.value)
  const gte = (v: number | undefined, min: string) => {
    const n = parseFloat(min)
    return Number.isNaN(n) || (typeof v === 'number' && v >= n)
  }
  rows = rows.filter(r =>
    gte(r.revenue, minRevenue.value) &&
    gte(r.gross_profit, minGrossProfit.value) &&
    gte(r.margin_pct ?? undefined, minMargin.value) &&
    gte(r.months_active, minMonths.value) &&
    gte(r.consistency_score == null ? undefined : r.consistency_score * 100, minScore.value))
  const key = rankSort.value
  const dir = rankDir.value === 'asc' ? 1 : -1
  return [...rows].sort((a, b) => (Number(a[key] ?? 0) - Number(b[key] ?? 0)) * dir)
})
function setRankSort(key: RankSortKey) {
  if (rankSort.value === key) rankDir.value = rankDir.value === 'asc' ? 'desc' : 'asc'
  else { rankSort.value = key; rankDir.value = 'desc' }
}
function clearRankFilters() {
  rankSearch.value = ''
  rankTier.value = ''
  rankSegment.value = ''
  rankRisk.value = ''
  minRevenue.value = ''
  minGrossProfit.value = ''
  minMargin.value = ''
  minMonths.value = ''
  minScore.value = ''
}
const geoAnalysis = computed(() => (props.data.geographic_analysis ?? {}) as GeoAnalysis)
const territoryGeo = computed(() => (geoAnalysis.value.territory_geo ?? {}) as Record<string, unknown>)
const territoryWorld = computed<GeoPoint[]>(() => (territoryGeo.value.world ?? []) as GeoPoint[])
const territoryIndia = computed<GeoPoint[]>(() => (territoryGeo.value.india ?? []) as GeoPoint[])
const customerGroups = computed(() => (geoAnalysis.value.customer_group_analysis ?? []) as {
  customer_group: string; customer_count: number; total_revenue: number; avg_order_value: number; avg_health_score: number
}[])
const territoryUnmapped = computed<UnmappedTerritory[]>(() => (territoryGeo.value.unmapped ?? []) as UnmappedTerritory[])
const mappedCustomers = computed(() => territoryWorld.value.reduce((s, r) => s + (Number(r.value) || 0), 0))
// Denominator is every customer counted by the backend, not mapped + unmapped
// territory buckets: customers with no territory are in neither bucket.
const totalGeoCustomers = computed(() => asNumber(geoAnalysis.value.coverage?.total_customers) ?? 0)
const unmappedCustomers = computed(() => Math.max(0, totalGeoCustomers.value - mappedCustomers.value))
const mapCoveragePct = computed(() =>
  totalGeoCustomers.value > 0 ? (mappedCustomers.value / totalGeoCustomers.value) * 100 : null)
const paretoAnalysis = computed(() => (props.data.pareto_analysis ?? {}) as Record<string, unknown>)
const cohortAnalysis = computed(() => (props.data.cohort_analysis ?? {}) as Record<string, unknown>)
const nextActions = computed(() => (props.data.next_best_actions ?? []) as ActionItem[])
// The payload caps next_best_actions; the true flagged count rides alongside.
const nextActionsTotal = computed(() => asNumber(props.data.next_best_actions_total) ?? nextActions.value.length)

// ── Customer Overview: Pareto columns, at-risk rail, RFM ranked list ──────
interface AtRiskRow {
  customer_id: string; customer_name: string; churn_risk: string
  historical_clv: number; recency_days: number; outstanding_amount: number
}
interface RfmSegRow { label: string; count: number; pct: number; barWidth: number }

// Pareto: the top customers by lifetime net sales as sorted columns (share of total net sales),
// with the cumulative share as a line on the same % axis. 80% and 100% are reference lines.
interface ParetoCustomer { customer: string; customer_name?: string; cumulative_percent: number }
const paretoTop = computed(() => ((paretoAnalysis.value.top_customers ?? []) as ParetoCustomer[]))
const paretoConfig = computed(() => {
  const rows = paretoTop.value
  if (!rows.length) return null
  return {
    data: rows.map((r, i) => ({
      customer: r.customer_name || r.customer,
      'Share of net sales': r.cumulative_percent - (i ? rows[i - 1].cumulative_percent : 0),
      'Cumulative share': r.cumulative_percent,
    })),
    title: '',
    xAxis: { key: 'customer', type: 'category' as const },
    yAxis: { title: '', yMin: 0, yMax: 100 },
    reference: [{ value: 80, label: '80%' }, { value: 100, label: '100%' }],
    series: [
      { name: 'Share of net sales', type: 'bar' as const, scenario: 'AC' as const },
      { name: 'Cumulative share', type: 'line' as const, color: themeColor('--ink-gray-7'), showDataPoints: true },
    ],
  }
})

// M0 is 100% by definition and would flatten the curve that matters, so the chart starts at M1.
const retentionConfig = computed(() => {
  const avg = (cohortAnalysis.value.average_retention ?? {}) as Record<string, number>
  const rows = Object.entries(avg).map(([m, v]) => ({ month: Number(m), value: Number(v) })).filter(r => r.month > 0).sort((a, b) => a.month - b.month)
  if (rows.length < 2) return null
  return {
    data: rows.map(r => ({ month: `M${r.month}`, 'Average retention': r.value })),
    title: '',
    xAxis: { key: 'month', type: 'category' as const },
    yAxis: { title: '', yMin: 0 },
    series: [{ name: 'Average retention', type: 'line' as const, scenario: 'AC' as const, showDataPoints: true, annotate: ['peak' as const, 'low' as const, 'latest' as const] }],
  }
})
const cohortRows = computed(() => (cohortAnalysis.value.cohort_retention ?? []) as { cohort: string; size: number; retention: Record<string, number> }[])
// The best M1+ cell sets the shading scale; M0 stays unshaded.
const cohortBest = computed(() => Math.max(0, ...cohortRows.value.flatMap(c => Object.entries(c.retention).filter(([m]) => m !== '0').map(([, v]) => v))))
// How many cohorts each month's average rests on: later months rest on fewer.
const cohortsAveraged = computed(() => Array.from({ length: 12 }, (_, n) => cohortRows.value.filter(c => c.retention[String(n)] !== undefined).length))

const atRiskCustomers = computed<AtRiskRow[]>(() =>
  (props.data.at_risk_customers ?? []) as AtRiskRow[])
// Already sorted by historical_clv desc from backend
const atRiskCritical = computed(() => atRiskCustomers.value.filter(c => c.churn_risk === 'Critical'))
const atRiskHigh = computed(() => atRiskCustomers.value.filter(c => c.churn_risk === 'High'))
const railItems = computed(() => [
  ...atRiskCritical.value.slice(0, 3).map(c => ({ ...c, severity: 'critical' })),
  ...atRiskHigh.value.slice(0, 4).map(c => ({ ...c, severity: 'high' })),
])
const atRiskSummaryCount = computed<number>(() => {
  const dist = (summary.value.churn_risk_distribution ?? {}) as Record<string, number>
  return (dist.High ?? 0) + (dist.Critical ?? 0)
})
const healthDistribution = computed<Record<string, number>>(() =>
  (summary.value.health_distribution ?? {}) as Record<string, number>)

const rfmSortedSegments = computed<RfmSegRow[]>(() => {
  const dist = (summary.value.rfm_segment_distribution ?? {}) as Record<string, number>
  const total = (summary.value.total_customers as number) || 1
  const entries = Object.entries(dist).sort((a, b) => b[1] - a[1])
  const maxC = entries.length ? entries[0][1] : 1
  return entries.map(([label, count]) => ({
    label,
    count,
    pct: (count / total) * 100,
    barWidth: (count / maxC) * 100,
  }))
})

// ── Geography breakdown (dimension-driven, drillable) ───────────────────────
// One endpoint slices sales by territory / item group / salesperson /
// customer with revenue, gross profit (SLE-based, matching Margins),
// distinct customers and transactions. Clicking a dimension row drills to
// the customers behind it; clicking a customer opens Customer Detail.
type GeoDim = 'territory' | 'item_group' | 'sales_person'
type GeoMeasure = 'revenue' | 'gross_profit' | 'customers' | 'margin_pct' | 'transactions'
interface GeoRow {
  key: string; label: string
  revenue: number; gross_profit: number; margin_pct: number
  customers: number; transactions: number
}
interface GeoBreakdown { dimension: string; rows: GeoRow[]; totals: Omit<GeoRow, 'key' | 'label'> }
interface GeoOptions { territories: string[]; item_groups: string[]; sales_persons: string[] }
const GEO_DIM_LABELS: Record<string, string> = {
  territory: 'Territory', item_group: 'Item Group', sales_person: 'Salesperson', customer: 'Customer',
}
const geoDim = ref<GeoDim>('territory')
const geoNarrow = ref<{ territory: string; item_group: string; sales_person: string }>({ territory: '', item_group: '', sales_person: '' })
const geoDrill = ref(false)
const geoResp = ref<GeoBreakdown | null>(null)
const geoLoading = ref(false)
const geoOptions = ref<GeoOptions>({ territories: [], item_groups: [], sales_persons: [] })
const geoSortKey = ref<GeoMeasure>('revenue')
const geoSortDir = ref<'asc' | 'desc'>('desc')

const effectiveGeoDim = computed(() => (geoDrill.value ? 'customer' : geoDim.value))
const geoRows = computed<GeoRow[]>(() => {
  const rows = [...(geoResp.value?.rows ?? [])]
  const k = geoSortKey.value
  const dir = geoSortDir.value === 'asc' ? 1 : -1
  return rows.sort((a, b) => (Number(a[k] ?? 0) - Number(b[k] ?? 0)) * dir)
})
const geoTotals = computed(() => geoResp.value?.totals ?? null)
const geoActiveNarrow = computed(
  () => Object.entries(geoNarrow.value).filter(([, v]) => v) as [GeoDim, string][],
)
function asSelectOptions(placeholder: string, vals: string[]) {
  return [{ value: '', label: placeholder }, ...vals.map(v => ({ value: v, label: v }))]
}

// ── Actions (next best actions) ────────────────────────────────────────────
// Each action leads with the real ledger figure at stake, not just advice:
// churn/re-engagement risk the booked revenue (`historical_clv`), payment
// follow-up the `outstanding_amount`, upsell/nurture the predicted 12-month
// forward value. All quantification, filtering and sorting is client-side.
type MoneyField = 'historical_clv' | 'outstanding_amount' | 'predicted_12m_clv'
const ACTION_MONEY: Record<string, { label: string; field: MoneyField }> = {
  CHURN_PREVENTION:     { label: 'Revenue at risk',     field: 'historical_clv' },
  RE_ENGAGEMENT:        { label: 'Revenue at risk',     field: 'historical_clv' },
  PAYMENT_FOLLOW_UP:    { label: 'Outstanding',         field: 'outstanding_amount' },
  UPSELL_OPPORTUNITY:   { label: '12-mo forward value', field: 'predicted_12m_clv' },
  NEW_CUSTOMER_NURTURE: { label: '12-mo forward value', field: 'predicted_12m_clv' },
}
const actionTypeOptions = [
  { value: '', label: 'All action types' },
  { value: 'CHURN_PREVENTION', label: 'Churn prevention' },
  { value: 'RE_ENGAGEMENT', label: 'Re-engagement' },
  { value: 'PAYMENT_FOLLOW_UP', label: 'Payment follow-up' },
  { value: 'UPSELL_OPPORTUNITY', label: 'Upsell opportunity' },
  { value: 'NEW_CUSTOMER_NURTURE', label: 'New customer nurture' },
]
const actionPriorityOptions = [
  { value: '', label: 'All priorities' },
  { value: 'High', label: 'High priority' },
  { value: 'Medium', label: 'Medium priority' },
]
const actionType = ref('')
const actionPriority = ref('')

function recImpact(item: ActionItem, rec: ActionRec): number {
  const m = ACTION_MONEY[rec.action]
  return m ? Number(item[m.field] ?? 0) : 0
}
function recImpactLabel(rec: ActionRec): string {
  return ACTION_MONEY[rec.action]?.label ?? ''
}
// Largest single ledger figure at stake for the customer. Uses max, not sum,
// so two recs pointing at the same field (churn + re-engagement) don't
// double-count the one revenue relationship.
function atStake(item: ActionItem): number {
  return item.recommendations.reduce((mx, r) => Math.max(mx, recImpact(item, r)), 0)
}
function hasHighPriority(item: ActionItem): boolean {
  return item.recommendations.some(r => r.priority === 'High')
}
const filteredActions = computed<ActionItem[]>(() => {
  let list = nextActions.value
  if (actionType.value) list = list.filter(a => a.recommendations.some(r => r.action === actionType.value))
  if (actionPriority.value) list = list.filter(a => a.recommendations.some(r => r.priority === actionPriority.value))
  // High-priority customers first, then biggest money at stake.
  return [...list].sort((a, b) =>
    (Number(hasHighPriority(b)) - Number(hasHighPriority(a))) || (atStake(b) - atStake(a)))
})
// The biggest stake sets the scale of the at-stake bars, so a card shows how it ranks at a glance.
const topStake = computed(() => Math.max(1, ...filteredActions.value.map(atStake)))
// Impact summary — one action item is one customer, so these sums never
// double-count a customer across its own recommendations.
const actionsSummary = computed(() => {
  let revenueAtRisk = 0, outstanding = 0, upside = 0, high = 0
  for (const a of nextActions.value) {
    const kinds = new Set(a.recommendations.map(r => r.action))
    if (kinds.has('CHURN_PREVENTION') || kinds.has('RE_ENGAGEMENT')) revenueAtRisk += Number(a.historical_clv ?? 0)
    if (kinds.has('PAYMENT_FOLLOW_UP')) outstanding += Number(a.outstanding_amount ?? 0)
    if (kinds.has('UPSELL_OPPORTUNITY') || kinds.has('NEW_CUSTOMER_NURTURE')) upside += Number(a.predicted_12m_clv ?? 0)
    if (hasHighPriority(a)) high++
  }
  return { revenueAtRisk, outstanding, upside, high, total: nextActions.value.length }
})
function clearActionFilters() { actionType.value = ''; actionPriority.value = '' }
// Customers per action type among the loaded flagged customers; a customer
// with several recommendations of one type counts once for that type.
const ACTION_BREAKDOWN_SEVERITY: Record<string, Severity> = {
  CHURN_PREVENTION: 'high', RE_ENGAGEMENT: 'medium', PAYMENT_FOLLOW_UP: 'medium',
  UPSELL_OPPORTUNITY: 'low', NEW_CUSTOMER_NURTURE: 'low',
}
const actionTypeBreakdown = computed(() => {
  const counts = new Map<string, number>()
  for (const a of nextActions.value)
    for (const k of new Set(a.recommendations.map(r => r.action))) counts.set(k, (counts.get(k) ?? 0) + 1)
  const max = Math.max(0, ...counts.values())
  return actionTypeOptions
    .filter(o => o.value && counts.get(o.value))
    .map(o => ({
      value: o.value, label: o.label, count: counts.get(o.value) as number,
      width: ((counts.get(o.value) as number) / max) * 100,
      fillClass: severityFill(ACTION_BREAKDOWN_SEVERITY[o.value] ?? 'none'),
    }))
})
const ACTION_CARD_LIMIT = 50
const actionsCountLabel = computed(() => {
  const reachable = Math.min(filteredActions.value.length, ACTION_CARD_LIMIT)
  const shown = expanded.actions ? reachable : Math.min(reachable, 10)
  // Only the 50 largest are listed; say so, or "of 257" promises rows nobody can open.
  if (actionType.value || actionPriority.value)
    return `Showing ${shown} of ${filteredActions.value.length > reachable ? 'the top ' : ''}${reachable} matching, high priority then largest stake first`
  return `Showing ${shown} of the top ${reachable}, high priority then largest stake first · ${formatNumber(nextActionsTotal.value)} flagged in all`
})
// `totalCrossSellRecommendations`, `crossSellData`, `loadCrossSellData`,
// `revenueSplit`/`loadRevenueSplit` and `variance`/`loadVariance` were removed:
// all were computed or fetched but never rendered. The revenue-split and
// variance calls fired on mount AND on every date-filter change, so each page
// view and each filter touch spent two round trips producing data nothing read.
const maxDayOfWeekOrders = computed((): number => {
  const rows: DayOfWeekDataRow[] = (purchasePatternsData.value?.day_of_week?.data ?? []) as unknown as DayOfWeekDataRow[]
  if (!rows.length) return 1
  return Math.max(...rows.map(d => d.order_count))
})
// Purchase patterns as columns with the peak and low labelled. Revenue is net of tax.
const patternConfig = (rows: Record<string, unknown>[] | undefined, key: string) => {
  if (!rows?.length) return null
  return {
    data: rows.map(r => ({ [key]: r[key], 'Net sales': r.total_revenue })),
    title: '',
    xAxis: { key, type: 'category' as const },
    yAxis: { title: '', yMin: 0 },
    series: [{ name: 'Net sales', type: 'bar' as const, scenario: 'AC' as const, annotate: ['peak' as const, 'low' as const] }],
  }
}
const monthlyPatternConfig = computed(() => patternConfig(purchasePatternsData.value?.monthly?.data, 'month_name'))
// Four quarters are parts of one whole, so the share view is a donut.
// Quarters are ordered, not categorical: one accent, fading with the quarter. The key under the donut
// carries the figures, because the chart's own legend collapses to "Q1 +3 more".
const QUARTER_ALPHA = [1, 0.7, 0.45, 0.25]
const quarterColors = computed(() => {
  const accent = themeColor('--app-accent')
  return QUARTER_ALPHA.map(a => alphaColor(accent, a))
})
const seasonalRows = computed(() => (purchasePatternsData.value?.seasonal?.data ?? []) as { quarter: string; total_revenue: number }[])
const seasonalDonutConfig = computed(() => {
  if (!seasonalRows.value.length) return null
  return {
    data: seasonalRows.value.map(r => ({ quarter: r.quarter, 'Net sales': r.total_revenue })),
    title: '',
    categoryColumn: 'quarter',
    valueColumn: 'Net sales',
    colors: quarterColors.value,
  }
})
const seasonalKey = computed(() => {
  const total = seasonalRows.value.reduce((s, r) => s + (r.total_revenue || 0), 0)
  return seasonalRows.value.map((r, i) => ({ ...r, alpha: QUARTER_ALPHA[i], share: total > 0 ? (r.total_revenue / total) * 100 : 0 }))
})
const listMaxClv = computed(() => customers.value.slice(0, 100).reduce((m, c) => Math.max(m, Number(c.total_clv ?? c.historical_clv ?? 0)), 0))
const rankMaxRevenue = computed(() => scorecardRows.value.reduce((m, r) => Math.max(m, r.revenue ?? 0), 0))
const geoMaxRevenue = computed(() => geoRows.value.reduce((m, r) => Math.max(m, Number(r.revenue) || 0), 0))

// ── Money formatter (server currency) ──────────────────────────────────────
function money(value: number | undefined | null): string {
  return fmtMoney(value, baseCurrency.value)
}
function moneyCompact(value: number | null | undefined): string {
  return fmtMoney(value, baseCurrency.value, { compact: true })
}

// ── Severity helpers ───────────────────────────────────────────────────────
function healthSeverity(status: string | undefined | null): Severity {
  // Backend `_classify_health()` only ever returns these four buckets.
  const map: Record<string, Severity> = {
    Excellent: 'none', Healthy: 'none',
    'At Risk': 'high', Critical: 'critical',
  }
  return map[String(status ?? '')] ?? 'none'
}
function churnSeverity(risk: string | undefined | null): Severity {
  const r = String(risk ?? '').toLowerCase()
  if (r === 'critical' || r === 'high') return 'high'
  if (r === 'medium') return 'medium'
  return 'none'
}
function retentionSeverity(pct: number | undefined): Severity {
  return scoreSeverity(pct, { good: 50, warn: 25, higherIsBetter: true })
}

// ── Lazy loaders ──────────────────────────────────────────────────────────
async function loadPurchasePatterns() {
  const key = props.dateFilter
  if (patternsByFilter.value[key]) return
  patternsLoadingKey.value = key
  try {
    const res = await apiCall('nakhoda.api.intelligence.customer.purchase_patterns', {
      top_percentile: 20,
      date_filter: key,
    }) as PurchasePatterns
    patternsByFilter.value = { ...patternsByFilter.value, [key]: res }
  } catch (e: unknown) {
    const { message } = readFrappeError(e, 'Could not load purchase patterns')
    console.error('Failed to load purchase patterns:', message)
  } finally {
    if (patternsLoadingKey.value === key) patternsLoadingKey.value = null
  }
}

async function loadCustomerCounts() {
  try {
    counts.value = await apiCall('nakhoda.api.intelligence.customer.customer_counts', {
      date_filter: props.dateFilter,
      active_cutoff_months: activeCutoff.value,
    }) as Record<string, number>
  } catch (e: unknown) {
    console.error('Failed to load customer counts:', readFrappeError(e).message)
  }
}

async function loadPeriodCounts() {
  try {
    periodData.value = await apiCall('nakhoda.api.intelligence.customer.customer_counts_by_period', {
      date_filter: props.dateFilter,
      granularity: periodGran.value,
      active_cutoff_months: activeCutoff.value,
    }) as typeof periodData.value
  } catch (e: unknown) {
    console.error('Failed to load customer counts by period:', readFrappeError(e).message)
  }
}
function periodLabel(p: Pick<PeriodRow, 'period_start' | 'period_end'>): string {
  return p.period_start === p.period_end
    ? formatDate(p.period_start)
    : `${formatDate(p.period_start)} to ${formatDate(p.period_end)}`
}
const cohortLabel = (key: string) => (/^\d{4}-\d{2}$/.test(key) ? formatMonth(key) : key)
// A period row drills with its own range, so the list matches the cell.
function drillPeriod(metric: 'new_customers' | 'reactivated_customers', title: string, p: PeriodRow) {
  drillOpen(`${title} · ${periodLabel(p)}`, {
    metric,
    date_filter: `custom:${p.period_start}:${p.period_end}`,
    active_cutoff_months: activeCutoff.value,
  })
}

// Counts strip. Total is the Customer master; "Buyers" is the customers who
// invoiced in the window (the dashboard's customer KPIs); Reactivated is
// customers who restarted buying after the "Inactive after" gap.
const countTiles = computed(() => {
  const c = (counts.value ?? {}) as Record<string, number>
  const months = activeCutoff.value
  return [
    { label: 'All customers', value: c.total, hint: 'Every enabled customer on the master, whether or not they bought in this period', drill: { title: 'All customers', params: { metric: 'total_customers' } } },
    { label: 'Buyers', value: c.transacting, hint: 'Customers with a sales invoice in the selected period' },
    { label: 'New', value: c.new_by_first_txn, hint: 'First-ever invoice falls in the selected period', drill: { title: 'New customers', params: { metric: 'new_customers', date_filter: props.dateFilter } } },
    { label: 'Repeat', value: c.repeat, hint: 'Bought in the period and had bought before it' },
    { label: 'Reactivated', value: c.reactivated, hint: `Bought in the period after ${months}+ months without buying`, drill: { title: 'Reactivated customers', params: { metric: 'reactivated_customers', date_filter: props.dateFilter, active_cutoff_months: months } } },
    { label: 'Inactive', value: c.inactive, hint: `No order or invoice in the last ${months} months` },
    { label: 'Advance pay', value: c.advance_payment },
    { label: 'Manufacturers', value: c.manufacturers },
    { label: 'Traders', value: c.traders },
  ]
})

async function loadRankings() {
  isLoadingRankings.value = true
  try {
    scorecard.value = await apiCall('nakhoda.api.intelligence.customer.customer_scorecard', {
      date_filter: props.dateFilter,
    }) as ScorecardData
  } catch (e: unknown) {
    console.error('Failed to load rankings:', readFrappeError(e).message)
  } finally {
    isLoadingRankings.value = false
  }
}

async function loadGeoOptions() {
  try {
    geoOptions.value = await apiCall('nakhoda.api.intelligence.customer.geography_options', {
      date_filter: props.dateFilter,
    }) as GeoOptions
  } catch (e: unknown) {
    console.error('Failed to load geography options:', readFrappeError(e).message)
  }
}

async function loadGeoBreakdown() {
  geoLoading.value = true
  try {
    geoResp.value = await apiCall('nakhoda.api.intelligence.customer.geography_breakdown', {
      dimension: effectiveGeoDim.value,
      date_filter: props.dateFilter,
      territory: geoNarrow.value.territory,
      item_group: geoNarrow.value.item_group,
      sales_person: geoNarrow.value.sales_person,
    }) as GeoBreakdown
  } catch (e: unknown) {
    createToast({ title: 'Error', message: readFrappeError(e, 'Failed to load geography breakdown').message, variant: 'error' })
  } finally {
    geoLoading.value = false
  }
}

function setGeoSort(k: GeoMeasure) {
  if (geoSortKey.value === k) geoSortDir.value = geoSortDir.value === 'asc' ? 'desc' : 'asc'
  else { geoSortKey.value = k; geoSortDir.value = 'desc' }
}
// A dimension row drills to the customers behind it: narrow by the clicked
// key and switch to the customer view. A customer row navigates to detail.
function geoRowClick(row: GeoRow) {
  if (effectiveGeoDim.value === 'customer') { viewCustomerDetail(row.key); return }
  geoNarrow.value = { ...geoNarrow.value, [geoDim.value]: row.key }
  geoDrill.value = true
}
function clearGeoDrill() { geoDrill.value = false }
function clearGeoAll() {
  geoNarrow.value = { territory: '', item_group: '', sales_person: '' }
  geoDrill.value = false
}


// ── Watchers ───────────────────────────────────────────────────────────────
watch([periodGran, activeCutoff, () => props.dateFilter, periodOpen], () => { if (periodOpen.value) loadPeriodCounts() })
watch(activeCutoff, () => loadCustomerCounts())
watch(() => props.activeTab, (tab) => {
  if (tab === 'cust-patterns') loadPurchasePatterns()
  if (tab === 'cust-rankings') loadRankings()
  if (tab === 'cust-geography') { loadGeoOptions(); loadGeoBreakdown() }
})

// Territory and customer group sit side by side from 1400px; each half then drops its secondary columns.
const geoCompact = useMediaQuery('(min-width: 1400px)')
const geoColumns = computed(() => {
  const customer = effectiveGeoDim.value === 'customer'
  if (geoCompact.value) return customer ? ['minmax(5rem,1fr)', '9rem', '6rem', '7.25rem', '1.5rem'] : ['minmax(5rem,1fr)', '5.75rem', '9rem', '6rem', '7.25rem', '1.5rem']
  return customer ? ['minmax(8rem,1fr)', '5rem', '7rem', '7rem', '5rem', '7rem', '6rem', '1.5rem'] : ['minmax(8rem,1fr)', '6.5rem', '5rem', '7rem', '7rem', '5rem', '7rem', '6rem', '1.5rem']
})

// Reload the geography slice whenever its dimension, drill state, narrow
// filters or the dashboard window change -- but only while the tab is open.
watch([effectiveGeoDim, geoNarrow, () => props.dateFilter], () => {
  if (props.activeTab === 'cust-geography') loadGeoBreakdown()
}, { deep: true })

watch(() => props.dateFilter, () => {
  loadCustomerCounts()
  loadRankings()
  if (props.activeTab === 'cust-geography') loadGeoOptions()
  if (props.activeTab === 'cust-patterns') loadPurchasePatterns()
})

onMounted(() => {
  recentCustomerIds.value = getRecentCustomers()
  loadCustomerCounts()
  loadRankings()
  if (props.activeTab === 'cust-geography') { loadGeoOptions(); loadGeoBreakdown() }
  if (props.activeTab === 'cust-patterns') loadPurchasePatterns()
})

// ── Server briefs + stat strips ───────────────────────────────────────────
// Headline text is built server-side (insights/ml/tab_briefs/customer.py); the
// client only renders it, and renders nothing for an older cached payload.
const tabBriefs = computed(() => (props.data.tab_briefs ?? {}) as Record<string, Brief>)
const patternsBrief = computed(() => (purchasePatternsData.value?.brief ?? null) as Brief | null)

const listStrip = computed<StatItem[]>(() => {
  const s = summary.value
  const health = (s.health_distribution ?? {}) as Record<string, number>
  const churn = (s.churn_risk_distribution ?? {}) as Record<string, number>
  const total = asNumber(s.total_customers)
  const atRisk = health['At Risk']
  return [
    { label: 'Portfolio CLV', amount: asNumber(s.total_clv) ?? null, sublabel: 'predicted lifetime' },
    { label: 'Health: at risk', value: atRisk != null ? formatNumber(atRisk) : null, sublabel: atRisk != null && total ? `${formatPercent((atRisk / total) * 100)} of accounts` : undefined },
    { label: 'Churn: critical', value: churn.Critical != null ? formatNumber(churn.Critical) : null, sublabel: 'accounts' },
    { label: 'Quote conversion', percent: asNumber(s.quote_conversion_rate) ?? null, sublabel: s.total_quotes != null ? `${formatNumber(s.converted_quotes as number)} of ${formatNumber(s.total_quotes as number)} quotes` : undefined },
  ]
})

const geoStrip = computed<StatItem[]>(() => {
  const cov: NonNullable<GeoAnalysis['coverage']> = geoAnalysis.value.coverage ?? {}
  const terr = (geoAnalysis.value.territory_analysis ?? []) as { revenue_share?: number }[]
  const top3 = terr.length >= 3 ? terr.slice(0, 3).reduce((a, t) => a + (t.revenue_share ?? 0), 0) : null
  return [
    { label: 'Territories covered', value: cov.territories_covered != null ? formatNumber(cov.territories_covered) : null },
    { label: 'Customer groups', value: cov.customer_groups_covered != null ? formatNumber(cov.customer_groups_covered) : null },
    { label: 'Net sales', amount: asNumber(cov.total_revenue) ?? null },
    { label: 'Top 3 territories', percent: top3, sublabel: 'of net sales' },
  ]
})

const actionsStrip = computed<StatItem[]>(() => {
  const scope = nextActionsTotal.value > nextActions.value.length ? ` · top ${nextActions.value.length} customers` : ''
  return [
    { label: 'Customers flagged', value: formatNumber(nextActionsTotal.value), sublabel: `${actionsSummary.value.high} high priority${nextActionsTotal.value > nextActions.value.length ? ` (of top ${nextActions.value.length})` : ''}` },
    { label: 'Net sales at risk', amount: actionsSummary.value.revenueAtRisk, sublabel: `lifetime, churn + re-engagement${scope}`, tone: actionsSummary.value.revenueAtRisk > 0 ? 'neg' : undefined },
    { label: 'Outstanding to collect', amount: actionsSummary.value.outstanding, sublabel: `payment follow-ups${scope}`, tone: actionsSummary.value.outstanding > 0 ? 'warn' : undefined },
    { label: 'Upsell and nurture upside', amount: actionsSummary.value.upside, sublabel: `predicted 12-month value${scope}` },
  ]
})

const cohortStrip = computed<StatItem[]>(() => {
  const avg = (cohortAnalysis.value.average_retention ?? {}) as Record<string, number>
  const cohorts = (cohortAnalysis.value.cohort_retention ?? []) as { cohort: string; size: number; retention: Record<string, number> }[]
  const best = cohorts.reduce<(typeof cohorts)[number] | null>(
    (a, c) => (c.retention?.['1'] != null && (a === null || c.retention['1'] > (a.retention['1'] ?? -1)) ? c : a), null)
  return [
    { label: 'Month 1 retention', percent: avg['1'] ?? null, sublabel: 'average across cohorts', tone: avg['1'] != null ? toneOf(retentionSeverity(avg['1'])) : undefined },
    { label: 'Month 2 retention', percent: avg['2'] ?? null, sublabel: 'average across cohorts' },
    { label: 'Cohorts tracked', value: cohorts.length ? String(cohorts.length) : null },
    { label: 'Best month 1 cohort', percent: best ? best.retention['1'] : null, sublabel: best ? `${cohortLabel(best.cohort)}, ${best.size} customers` : undefined },
  ]
})
const toneOf = (s: Severity): StatItem['tone'] =>
  s === 'high' || s === 'critical' ? 'neg' : s === 'medium' ? 'warn' : s === 'low' ? 'pos' : undefined
</script>

<template>
  <!-- Customer counts strip: always visible above tab content -->
  <div v-if="counts && activeTab === 'cust-overview'" class="mb-6">
    <dl class="grid grid-cols-2 gap-x-6 gap-y-4 min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6 sm:grid-cols-4 xl:grid-cols-9">
      <div v-for="tile in countTiles" :key="tile.label" class="min-w-0" :title="tile.hint">
        <dt class="text-sm text-ink-gray-6">{{ tile.label }}</dt>
        <dd class="tnum text-lg font-semibold text-ink-gray-9">
          <button
            v-if="tile.drill && tile.value"
            type="button"
            class="underline decoration-dotted underline-offset-4 hover:text-ink-blue-3"
            @click="drillOpen(tile.drill.title, tile.drill.params)"
          >{{ formatNumber(tile.value) }}</button>
          <template v-else>{{ formatNumber(tile.value) }}</template>
        </dd>
      </div>
    </dl>
    <details class="mt-3 min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6" @toggle="periodOpen = ($event.target as HTMLDetailsElement).open">
      <summary class="cursor-pointer text-sm font-medium text-ink-gray-8">Customers by period</summary>
      <div class="mt-3 flex flex-wrap items-center gap-3">
        <Select
          v-model="periodGran"
          :options="[
            { value: 'auto', label: 'Auto' },
            { value: 'day', label: 'By day' },
            { value: 'week', label: 'By week' },
            { value: 'month', label: 'By month' },
          ]"
          class="text-sm"
        />
        <p class="text-sm text-ink-gray-6">Buyers, Repeat and Reactivated count a customer in every period they bought; New adds up to the window total.</p>
      </div>
      <div v-if="periodData?.periods.length" class="mt-3 max-h-80 overflow-auto">
        <List class="list-row-px-3 min-w-[34rem] text-sm" :columns="['minmax(8rem,1fr)', '5rem', '5rem', '5rem', '6.5rem']" aria-label="Customer cohorts by period">
          <ListHeader class="sticky top-0 z-10 bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
            <ListHeaderCell>Period</ListHeaderCell>
            <ListHeaderCell class="justify-end">Buyers</ListHeaderCell>
            <ListHeaderCell class="justify-end">New</ListHeaderCell>
            <ListHeaderCell class="justify-end">Repeat</ListHeaderCell>
            <ListHeaderCell class="justify-end">Reactivated</ListHeaderCell>
          </ListHeader>
          <ListRows :items="periodData.periods" row-key="period_start" v-slot="{ item: p }">
            <ListRow class="py-1">
              <ListCell class="text-ink-gray-8">{{ periodLabel(p) }}</ListCell>
              <ListCell class="tnum justify-end">{{ formatNumber(p.buyers) }}</ListCell>
              <ListCell class="tnum justify-end">
                <button v-if="p.new" type="button" class="underline decoration-dotted underline-offset-4 hover:text-ink-blue-3" @click="drillPeriod('new_customers', 'New Customers', p)">{{ formatNumber(p.new) }}</button>
                <template v-else>{{ formatNumber(p.new) }}</template>
              </ListCell>
              <ListCell class="tnum justify-end">{{ formatNumber(p.repeat) }}</ListCell>
              <ListCell class="tnum justify-end">
                <button v-if="p.reactivated" type="button" class="underline decoration-dotted underline-offset-4 hover:text-ink-blue-3" @click="drillPeriod('reactivated_customers', 'Reactivated Customers', p)">{{ formatNumber(p.reactivated) }}</button>
                <template v-else>{{ formatNumber(p.reactivated) }}</template>
              </ListCell>
            </ListRow>
          </ListRows>
        </List>
      </div>
      <p v-else-if="periodData" class="mt-3 text-sm text-ink-gray-6">No periods for this window.</p>
    </details>
  </div>

  <!-- Active Cutoff Selector + window / revenue-basis caption -->
  <div class="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2">
    <Select
      v-model="activeCutoff"
      :options="[
        { value: '3', label: 'Inactive after: 3 months' },
        { value: '6', label: 'Inactive after: 6 months' },
        { value: '12', label: 'Inactive after: 12 months' },
      ]"
      class="text-sm"
    />
    <p class="text-sm text-ink-gray-6">
      Window: {{ windowLabel }}<template v-if="revenueBasisNote"> · {{ revenueBasisNote }}</template>
    </p>
  </div>

  <!-- ═══ Customer Overview (Variant C: Hero + Attention Rail, + A's RFM ranked-bar list) ═══ -->
  <div v-if="activeTab === 'cust-overview'" class="grid gap-6 lg:grid-cols-3">

    <!-- Left: Attention Rail first (at-risk customers sorted by CLV; stacks first on mobile) -->
    <section class="flex min-h-0 min-w-0 flex-col rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6" aria-label="Needs attention">
      <div class="shrink-0 border-b border-outline-gray-1 pb-3">
        <SectionHeader variant="caption" title="Needs attention" :level="2" />
        <p class="mt-0.5 text-sm text-ink-gray-7">
          {{ formatNumber(atRiskSummaryCount) }} accounts with high or critical churn risk<template v-if="railItems.length && railItems.length < atRiskSummaryCount">; the top {{ formatNumber(railItems.length) }} are listed</template>
        </p>
      </div>
      <ul v-if="railItems.length" class="divide-y divide-outline-gray-1">
        <li v-for="item in railItems" :key="item.customer_id">
          <button
            type="button"
            class="flex w-full min-w-0 flex-col gap-0.5 py-3 text-left hover:bg-surface-gray-1"
            @click="viewCustomerDetail(item.customer_id)"
          >
            <span class="flex min-w-0 items-center gap-2 text-sm font-medium text-ink-gray-9">
              <StatusDot :severity="item.severity" dot-only />
              <span class="truncate">{{ item.customer_name }}</span>
            </span>
            <span class="tnum flex flex-wrap gap-x-3 text-sm text-ink-gray-7">
              <span class="font-semibold text-ink-gray-9">{{ money(item.historical_clv) }}</span>
              <span>{{ fmtDays(item.recency_days) }} inactive</span>
              <span v-if="(item.outstanding_amount ?? 0) > 0">{{ money(item.outstanding_amount) }} outstanding</span>
            </span>
          </button>
        </li>
      </ul>
      <p v-else class="py-6 text-sm text-ink-gray-7">No accounts at high or critical churn risk.</p>

      <p class="mt-auto border-t border-outline-gray-1 py-3 text-sm text-ink-gray-7">
        {{ formatNumber(nextActionsTotal) }} actions queued across flagged accounts
      </p>

      <div class="border-t border-outline-gray-1 pt-3">
        <h3 class="subhead mb-2">Health distribution</h3>
        <ul class="space-y-1 text-sm">
          <li v-for="(count, status) in healthDistribution" :key="status" class="flex items-center justify-between gap-2">
            <span class="text-ink-gray-7">{{ status }}</span>
            <span class="tnum font-medium text-ink-gray-9">{{ formatNumber(count) }}</span>
          </li>
        </ul>
        <button
          type="button"
          class="mt-2 text-sm text-accent hover:underline"
          @click="drillOpen('Customers by Health Status', { metric: 'customers_by_health', date_filter: props.dateFilter })"
        >
          View customers
        </button>
      </div>
    </section>

    <!-- Right: Hero Pareto + stat tiles + RFM ranked bar list (2/3 width) -->
    <div class="lg:col-span-2 flex flex-col gap-5">

      <!-- Hero Pareto panel -->
      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <h2 v-if="paretoAnalysis.top_80_percent_customers != null" class="mb-1 text-base font-semibold leading-snug text-ink-gray-9">
          {{ formatPercent(paretoAnalysis.top_80_percent_customers as number) }} of customers
          account for 80% of lifetime net sales.
        </h2>
        <h2 v-else class="mb-1 text-base font-semibold leading-snug text-ink-gray-9">
          Concentration of lifetime net sales is not measured.
        </h2>
        <p class="mb-3 text-sm text-ink-gray-7">
          Top {{ formatNumber(paretoTop.length) }} customers ranked by lifetime net sales, each as a share of the total, with the cumulative share. Net of tax, in %.
        </p>

        <IntelligenceChart v-if="paretoConfig" :config="paretoConfig" hide-legend label="Pareto of customers: share of lifetime net sales per customer and cumulative share" />
        <div v-else class="h-32 flex items-center justify-center text-sm text-ink-gray-7">
          No Pareto data available: no customer has lifetime net sales in this period.
        </div>
        <div class="flex flex-wrap items-center gap-4 mt-2 text-sm text-ink-gray-7">
          <span>Columns: share of net sales. Line: cumulative share.</span>
          <button
            class="ml-auto text-sm text-accent hover:underline"
            @click="drillOpen('Customers by Revenue', { metric: 'customer_revenue', date_filter: props.dateFilter })"
          >
            View rankings
          </button>
        </div>
      </div>

      <!-- Stat tiles: CLV portfolio / Diamond tier / Champions / Quote conversion -->
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-4 min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <div class="min-w-0">
          <div class="subhead mb-1">CLV portfolio</div>
          <div class="text-lg font-semibold text-ink-gray-9 tnum leading-tight">{{ money(summary.total_clv as number) }}</div>
          <div class="text-sm text-ink-gray-7 mt-0.5">{{ money(summary.avg_clv as number) }} avg</div>
        </div>
        <div class="min-w-0">
          <div class="subhead mb-1">Diamond tier</div>
          <div class="text-lg font-semibold text-ink-gray-9 tnum leading-tight">{{ summary.clv_tier_distribution == null ? NO_VALUE : formatNumber((summary.clv_tier_distribution as Record<string,number>).Diamond ?? 0) }}</div>
          <div class="text-sm text-ink-gray-7 mt-0.5">Top 10% → {{ formatPercent(paretoAnalysis.top_10_percent_contribute as number) }}</div>
        </div>
        <div class="min-w-0">
          <div class="subhead mb-1">Champions</div>
          <div class="text-lg font-semibold text-ink-gray-9 tnum leading-tight">{{ summary.rfm_segment_distribution == null ? NO_VALUE : formatNumber((summary.rfm_segment_distribution as Record<string,number>).Champions ?? 0) }}</div>
          <div v-if="summary.rfm_segment_distribution != null" class="text-sm text-ink-gray-7 mt-0.5">+ {{ formatNumber((summary.rfm_segment_distribution as Record<string,number>)?.['Loyal Customers'] ?? 0) }} Loyal</div>
        </div>
        <div class="min-w-0">
          <div class="subhead mb-1">Quote conversion</div>
          <div class="text-lg font-semibold text-ink-gray-9 tnum leading-tight">{{ summary.quote_conversion_rate != null ? formatPercent(summary.quote_conversion_rate as number) : NO_VALUE }}</div>
          <div class="text-sm text-ink-gray-7 mt-0.5">{{ formatNumber(summary.converted_quotes as number) }} / {{ formatNumber(summary.total_quotes as number) }}</div>
        </div>
      </div>

      <!-- RFM ranked bar list (Variant A: horizontal, sorted by count desc) -->
      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <div class="border-b border-outline-gray-1 pb-3">
          <SectionHeader variant="caption" title="RFM segment distribution" :level="2"
            :hint="`${formatNumber(summary.total_customers as number)} customers`" />
        </div>
        <div class="space-y-2.5 pt-4">
          <div
            v-for="seg in rfmSortedSegments"
            :key="seg.label"
            class="flex items-center gap-3 min-w-0"
          >
            <span class="w-32 shrink-0 text-sm text-ink-gray-7 truncate">{{ seg.label }}</span>
            <div class="flex-1 min-w-0">
              <div
                class="h-2 rounded-full bg-surface-gray-2"
                role="img"
                :aria-label="`${seg.label}: ${seg.count} customers (${formatPercent(seg.pct)})`"
              >
                <div class="h-full rounded-full bg-accent" :style="{ width: `${seg.barWidth}%` }" />
              </div>
            </div>
            <span class="tnum text-sm font-medium text-ink-gray-9 w-8 text-right shrink-0">{{ formatNumber(seg.count) }}</span>
            <span class="text-sm text-ink-gray-7 w-10 text-right shrink-0">{{ formatPercent(seg.pct) }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- ═══ Customers (list) ═══ -->
  <div v-if="activeTab === 'cust-list'" class="space-y-4">
    <BriefBlock :brief="tabBriefs['cust-list']">
      <StatStrip :items="listStrip" :currency="baseCurrency" />
    </BriefBlock>
    <div class="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <h2 class="border-b border-outline-gray-1 pb-3 text-base font-semibold text-ink-gray-9">Critical accounts<span v-if="criticalCount > criticalTop.length" class="ml-2 text-sm font-normal text-ink-gray-7">Top {{ criticalTop.length }} of {{ criticalCount }} by predicted 12-month CLV</span></h2>
        <p v-if="!criticalTop.length" class="py-6 text-sm text-ink-gray-6">No customers are at Critical churn risk.</p>
        <ol v-else class="divide-y divide-outline-gray-1">
          <li v-for="(c, i) in criticalTop" :key="c.customer_id" class="flex min-w-0 items-center gap-3 py-3">
            <span class="tnum w-5 shrink-0 text-sm text-ink-gray-6">{{ i + 1 }}</span>
            <div class="min-w-0 flex-1">
              <p class="truncate text-sm font-semibold text-ink-gray-9">{{ c.customer_name || c.customer_id }}</p>
              <p class="truncate text-sm text-ink-gray-7">{{ c.territory || NO_VALUE }} · {{ c.recency_days == null ? NO_VALUE : `${fmtDays(c.recency_days)} inactive` }}</p>
            </div>
            <span class="shrink-0 text-sm text-ink-gray-7">{{ c.clv_tier || NO_VALUE }}</span>
            <div class="shrink-0 text-right">
              <p class="tnum text-sm font-semibold text-ink-gray-9">{{ money(c.predicted_12m_clv) }}</p>
              <p class="text-sm text-ink-gray-6">12m CLV</p>
            </div>
          </li>
        </ol>
      </section>
      <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <h2 class="border-b border-outline-gray-1 pb-3 text-base font-semibold text-ink-gray-9">Health by tier</h2>
        <ScrollX label="Health by tier">
        <List class="list-row-px-3 min-w-[26rem] text-sm" :columns="['minmax(0,1fr)', '5rem', '5rem', '5rem', '5rem']" aria-label="Health by tier">
          <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
            <ListHeaderCell>Tier</ListHeaderCell>
            <ListHeaderCell class="justify-end">Accounts</ListHeaderCell>
            <ListHeaderCell class="justify-end">At risk</ListHeaderCell>
            <ListHeaderCell class="justify-end">Healthy</ListHeaderCell>
            <ListHeaderCell class="justify-end">Critical</ListHeaderCell>
          </ListHeader>
          <ListRows :items="tierHealth" row-key="tier" v-slot="{ item: t }">
            <ListRow class="py-2">
              <ListCell class="font-medium text-ink-gray-9"><span class="truncate">{{ t.tier }}</span></ListCell>
              <ListCell class="tnum justify-end text-ink-gray-9">{{ t.accounts }}</ListCell>
              <ListCell class="tnum justify-end" :class="t.atRisk > 0 ? 'text-neg' : 'text-ink-gray-7'">{{ t.atRisk }}</ListCell>
              <ListCell class="tnum justify-end text-ink-gray-9">{{ t.healthy }}</ListCell>
              <ListCell class="tnum justify-end text-ink-gray-9">{{ t.critical }}</ListCell>
            </ListRow>
          </ListRows>
        </List>
        </ScrollX>
      </section>
    </div>
    <div class="flex min-w-0 flex-wrap gap-4 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <div class="flex-1 min-w-[200px]">
        <FormControl
          v-model="customerFilter" type="text" :debounce="300"
          placeholder="Search by name, ID, or territory..."
          aria-label="Search customers"
        >
          <template #prefix>
            <Search class="w-4 h-4 text-ink-gray-5" aria-hidden="true" />
          </template>
        </FormControl>
      </div>
      <div class="flex items-center gap-2">
        <Filter class="w-4 h-4 text-ink-gray-5" aria-hidden="true" />
        <Select v-model="tierFilter" :options="tierFilterOptions" aria-label="Filter by tier" class="text-sm" />
        <Select v-model="rfmFilter" :options="rfmSegmentFilterOptions" aria-label="Filter by RFM segment" class="text-sm" />
        <Select v-model="riskFilter" :options="riskFilterOptions" aria-label="Filter by risk level" class="text-sm" />
      </div>
      <span class="self-center text-sm text-ink-gray-6">
        {{ customers.length }} of {{ (props.data.customers as unknown[])?.length || 0 }} customers
      </span>
    </div>

    <div v-if="recentCustomerDetails.length > 0 && !customerFilter && !tierFilter && !riskFilter && !rfmFilter"
      class="flex items-center gap-3 px-1">
      <Star class="w-4 h-4 text-ink-gray-5 flex-shrink-0" aria-hidden="true" />
      <span class="text-sm font-medium text-ink-gray-6">Recent:</span>
      <div class="flex gap-2 flex-wrap">
        <Button v-for="rc in recentCustomerDetails" :key="rc.customer_id" variant="subtle" size="sm"
          @click="viewCustomerDetail(rc.customer_id)">
          {{ rc.customer_name }}
        </Button>
      </div>
    </div>

    <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <ScrollX label="Customers by lifetime value">
        <List class="list-row-px-3 min-w-[56rem] text-sm" :columns="['minmax(11rem,1.5fr)', 'minmax(6rem,1fr)', '5.5rem', '9rem', '6.5rem', '4.5rem', '6rem', '6rem', '1.5rem']" aria-label="Customers by lifetime value, highest first. Shows up to 100 rows of the filtered set.">
          <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
            <ListHeaderCell>Customer</ListHeaderCell>
            <ListHeaderCell>Territory</ListHeaderCell>
            <ListHeaderCell>CLV tier</ListHeaderCell>
            <ListHeaderCell>RFM segment</ListHeaderCell>
            <ListHeaderCell>Total CLV</ListHeaderCell>
            <ListHeaderCell class="justify-end">Orders</ListHeaderCell>
            <ListHeaderCell class="justify-center">Health</ListHeaderCell>
            <ListHeaderCell class="justify-center">Churn risk</ListHeaderCell>
            <ListHeaderCell><span class="sr-only">Open</span></ListHeaderCell>
          </ListHeader>
          <ListRows :items="shown('list', customers.slice(0, 100))" row-key="customer_id" v-slot="{ item: customer }">
            <ListRow class="cursor-pointer py-3" role="link" tabindex="0" @click="viewCustomerDetail(customer.customer_id)" @keydown.enter="viewCustomerDetail(customer.customer_id)">
              <ListCell>
                <div class="min-w-0">
                  <p class="truncate font-medium text-ink-gray-8">{{ customer.customer_name }}</p>
                  <p class="truncate text-sm text-ink-gray-6">{{ customer.customer_id }}</p>
                </div>
              </ListCell>
              <ListCell class="text-ink-gray-7"><span class="truncate">{{ customer.territory || NO_VALUE }}</span></ListCell>
              <ListCell class="text-ink-gray-7"><span class="truncate">{{ customer.clv_tier || NO_VALUE }}</span></ListCell>
              <ListCell class="whitespace-nowrap text-ink-gray-7">{{ customer.rfm_segment || NO_VALUE }}</ListCell>
              <ListCell class="gap-2 tnum font-medium text-ink-gray-8">
                <span class="relative h-3 flex-1 min-w-0"><span class="absolute inset-y-0 left-0 bg-accent" :style="{ width: barPct(Number(customer.total_clv ?? customer.historical_clv ?? 0), listMaxClv) }" /></span>
                <span class="shrink-0">{{ money(customer.total_clv ?? customer.historical_clv) }}</span>
              </ListCell>
              <ListCell class="justify-end tnum text-ink-gray-7">{{ customer.order_count }}</ListCell>
              <ListCell class="justify-center" :title="customer.health_score == null ? undefined : `Health score ${Math.round(customer.health_score)}`">
                <StatusDot :severity="healthSeverity(customer.health_status)" :label="customer.health_status || NO_VALUE" />
              </ListCell>
              <ListCell class="justify-center">
                <StatusDot :severity="churnSeverity(customer.churn_risk)" :label="customer.churn_risk || NO_VALUE" />
              </ListCell>
              <ListCell class="justify-center"><ChevronRight class="w-4 h-4 text-ink-gray-5" aria-hidden="true" /></ListCell>
            </ListRow>
          </ListRows>
        </List>
      </ScrollX>
      <ShowAllToggle :total="Math.min(customers.length, 100)" :expanded="!!expanded.list" @toggle="expanded.list = !expanded.list" />
      <div v-if="expanded.list && customers.length > 100" class="pt-3 text-sm text-center text-ink-gray-6">
        Showing 100 of {{ customers.length }} customers
      </div>
    </div>
  </div>

  <!-- ═══ Geography ═══ -->
  <div v-if="activeTab === 'cust-geography'" class="space-y-6">
    <BriefBlock :brief="tabBriefs['cust-geography']">
      <StatStrip :items="geoStrip" :currency="baseCurrency" />
    </BriefBlock>

    <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <div>
        <TerritoryMap
          :worldData="territoryWorld"
          :indiaData="territoryIndia"
          :unmapped="territoryUnmapped"
          metric="Customers"
        />
      </div>
      <p v-if="unmappedCustomers > 0" class="mt-3 border-t border-outline-gray-1 pt-3 text-sm text-ink-gray-6">
        Bars cover {{ formatNumber(mappedCustomers) }} of
        {{ formatNumber(totalGeoCustomers) }} customers
        ({{ formatPercent(mapCoveragePct) }}). City territories are counted
        under their parent state, so select India to see them. The remaining
        {{ formatNumber(unmappedCustomers) }} have no usable parent territory;
        those with a territory name are listed below the chart.
      </p>
    </div>

    <!-- Dimension-driven, drillable breakdown -->
    <div class="grid grid-cols-1 items-start gap-6 min-[1400px]:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
    <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <div class="flex flex-wrap items-center gap-3 pb-3 border-b border-outline-gray-1">
        <SectionHeader variant="caption"
          :title="geoDrill ? 'Customers' : (GEO_DIM_LABELS[geoDim] + ' breakdown')" :level="2" />
        <div class="flex flex-wrap items-center gap-2 ml-auto">
          <Select v-if="!geoDrill" v-model="geoDim" aria-label="Group by" class="text-sm"
            :options="[{ value: 'territory', label: 'By territory' }, { value: 'item_group', label: 'By item group' }, { value: 'sales_person', label: 'By salesperson' }]" />
          <Select v-model="geoSortKey" aria-label="Sort by measure" class="text-sm"
            :options="[{ value: 'revenue', label: 'Sort: Net sales' }, { value: 'gross_profit', label: 'Sort: Gross profit' }, { value: 'customers', label: 'Sort: Customers' }, { value: 'margin_pct', label: 'Sort: Gross margin %' }, { value: 'transactions', label: 'Sort: Transactions' }]" />
        </div>
      </div>

      <!-- Narrowing filters -->
      <div class="flex flex-wrap items-center gap-2 py-3 border-b border-outline-gray-1">
        <Select v-model="geoNarrow.territory" aria-label="Filter by territory" class="text-sm"
          :options="asSelectOptions('All territories', geoOptions.territories)" />
        <Select v-model="geoNarrow.item_group" aria-label="Filter by item group" class="text-sm"
          :options="asSelectOptions('All item groups', geoOptions.item_groups)" />
        <Select v-model="geoNarrow.sales_person" aria-label="Filter by salesperson" class="text-sm"
          :options="asSelectOptions('All salespeople', geoOptions.sales_persons)" />
        <Button v-if="geoActiveNarrow.length || geoDrill" variant="outline" theme="gray" size="sm" label="Clear" @click="clearGeoAll" />
        <span v-if="geoTotals" class="ml-auto text-sm text-ink-gray-6">
          {{ money(geoTotals.revenue) }} net sales · {{ formatPercent(geoTotals.margin_pct) }} gross margin · {{ formatNumber(geoTotals.customers) }} customers
        </span>
      </div>

      <!-- Drill breadcrumb -->
      <div v-if="geoDrill" class="flex flex-wrap items-center gap-2 py-2 border-b border-outline-gray-1">
        <Button variant="subtle" theme="gray" size="sm" :label="'Back to ' + GEO_DIM_LABELS[geoDim]" @click="clearGeoDrill" />
        <span v-for="[f, v] in geoActiveNarrow" :key="f" class="rounded bg-surface-gray-2 px-2 py-0.5 text-sm text-ink-gray-8">
          {{ GEO_DIM_LABELS[f] }}: {{ v }}
        </span>
      </div>

      <p v-if="geoResp && !geoLoading && !geoRows.length" class="p-6 text-center text-sm text-ink-gray-6">No sales fall in this period, so there is nothing to break down.</p>
      <div v-if="geoLoading" class="p-6"><SkeletonBlock :rows="6" /></div>
      <ScrollX v-else-if="geoRows.length" label="Sales breakdown">
      <List class="list-row-px-3 text-sm" :class="geoCompact ? '' : 'min-w-[56rem]'"
        :columns="geoColumns"
        aria-label="Sales breakdown: revenue, gross profit, margin, customers and transactions.">
        <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
          <ListHeaderCell>{{ effectiveGeoDim === 'customer' ? 'Customer' : GEO_DIM_LABELS[geoDim] }}</ListHeaderCell>
          <ListHeaderCellSort v-if="effectiveGeoDim !== 'customer'" align="end"
            :direction="geoSortKey === 'customers' ? geoSortDir : null" @click="setGeoSort('customers')">Customers</ListHeaderCellSort>
          <ListHeaderCell v-if="!geoCompact" class="justify-end">Share of net sales</ListHeaderCell>
          <ListHeaderCellSort align="end"
            :direction="geoSortKey === 'revenue' ? geoSortDir : null" @click="setGeoSort('revenue')">Net sales</ListHeaderCellSort>
          <ListHeaderCellSort align="end"
            :direction="geoSortKey === 'gross_profit' ? geoSortDir : null" @click="setGeoSort('gross_profit')">Gross profit</ListHeaderCellSort>
          <ListHeaderCellSort align="end"
            :direction="geoSortKey === 'margin_pct' ? geoSortDir : null" @click="setGeoSort('margin_pct')">Gross margin %</ListHeaderCellSort>
          <ListHeaderCellSort v-if="!geoCompact" align="end"
            :direction="geoSortKey === 'transactions' ? geoSortDir : null" @click="setGeoSort('transactions')">Transactions</ListHeaderCellSort>
          <ListHeaderCell v-if="!geoCompact" class="justify-end">Avg order</ListHeaderCell>
          <ListHeaderCell><span class="sr-only">Open</span></ListHeaderCell>
        </ListHeader>
        <ListRows :items="shown('geo', geoRows.slice(0, 100))" :row-key="(row) => row.key || row.label" v-slot="{ item: row }">
          <ListRow class="py-3" @click="geoRowClick(row)">
            <ListCell class="gap-2">
              <span class="truncate font-medium text-ink-gray-8">{{ row.label }}</span>
            </ListCell>
            <ListCell v-if="effectiveGeoDim !== 'customer'" class="justify-end tnum text-ink-gray-7">{{ formatNumber(row.customers) }}</ListCell>
            <ListCell v-if="!geoCompact" class="justify-end tnum text-ink-gray-6">{{ Number(geoTotals?.revenue) ? formatPercent((Number(row.revenue) / Number(geoTotals?.revenue)) * 100) : NO_VALUE }}</ListCell>
            <ListCell class="gap-2 tnum font-medium text-ink-gray-8">
              <span class="relative h-3 flex-1 min-w-0"><span class="absolute inset-y-0 left-0 bg-accent" :style="{ width: barPct(Number(row.revenue), geoMaxRevenue) }" /></span>
              <span class="shrink-0">{{ money(row.revenue) }}</span>
            </ListCell>
            <ListCell class="justify-end tnum text-ink-gray-7">{{ money(row.gross_profit) }}</ListCell>
            <ListCell class="justify-end tnum text-ink-gray-6">{{ formatPercent(row.margin_pct) }}</ListCell>
            <ListCell v-if="!geoCompact" class="justify-end tnum text-ink-gray-6">{{ formatNumber(row.transactions) }}</ListCell>
            <ListCell v-if="!geoCompact" class="justify-end tnum text-ink-gray-6">{{ Number(row.transactions) ? money(Number(row.revenue) / Number(row.transactions)) : NO_VALUE }}</ListCell>
            <ListCell class="justify-center"><ChevronRight class="w-4 h-4 text-ink-gray-5" aria-hidden="true" /></ListCell>
          </ListRow>
        </ListRows>
      </List>
      </ScrollX>
      <div v-else class="p-10 text-center text-ink-gray-6">
        <p class="text-sm">No data for this slice.</p>
      </div>
      <ShowAllToggle :total="Math.min(geoRows.length, 100)" :expanded="!!expanded.geo" @toggle="expanded.geo = !expanded.geo" />
      <div v-if="expanded.geo && geoRows.length > 100" class="pt-3 text-sm text-center text-ink-gray-6">
        Showing 100 of {{ geoRows.length }} rows
      </div>
    </div>

    <div v-if="customerGroups.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <div class="pb-3 border-b border-outline-gray-1">
        <h3 class="text-base font-semibold text-ink-gray-9">Customer group breakdown</h3>
        <p class="text-sm text-ink-gray-6">Revenue and health by customer group.</p>
      </div>
      <ScrollX label="Customer group breakdown">
      <List class="list-row-px-3 text-sm" :class="geoCompact ? '' : 'min-w-[34rem]'" :columns="geoCompact ? ['minmax(0,1fr)', '7.5rem'] : ['minmax(0,1fr)', '6rem', '8rem', '8rem', '8rem']" aria-label="Customer groups: accounts, revenue, average order value and average health score.">
        <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
          <ListHeaderCell>Customer group</ListHeaderCell>
          <ListHeaderCell v-if="!geoCompact" class="justify-end">Accounts</ListHeaderCell>
          <ListHeaderCell class="justify-end">Net sales</ListHeaderCell>
          <ListHeaderCell v-if="!geoCompact" class="justify-end">Avg order value</ListHeaderCell>
          <ListHeaderCell v-if="!geoCompact" class="justify-end">Avg health score</ListHeaderCell>
        </ListHeader>
        <ListRows :items="shown('groups', customerGroups)" row-key="customer_group" v-slot="{ item: g }">
          <ListRow class="py-3">
            <ListCell class="min-w-0 font-medium text-ink-gray-8">
              <span class="block min-w-0">
                <span class="block truncate">{{ g.customer_group || 'Unclassified' }}</span>
                <span v-if="geoCompact" class="block text-sm font-normal text-ink-gray-6">{{ formatNumber(g.customer_count) }} {{ Number(g.customer_count) === 1 ? 'account' : 'accounts' }} · avg order {{ money(g.avg_order_value) }} · health {{ formatNumber(g.avg_health_score, 1) }}</span>
              </span>
            </ListCell>
            <ListCell v-if="!geoCompact" class="justify-end tnum text-ink-gray-7">{{ formatNumber(g.customer_count) }}</ListCell>
            <ListCell class="justify-end tnum font-medium text-ink-gray-8">{{ money(g.total_revenue) }}</ListCell>
            <ListCell v-if="!geoCompact" class="justify-end tnum text-ink-gray-7">{{ money(g.avg_order_value) }}</ListCell>
            <ListCell v-if="!geoCompact" class="justify-end tnum text-ink-gray-7">{{ formatNumber(g.avg_health_score, 1) }}</ListCell>
          </ListRow>
        </ListRows>
      </List>
      </ScrollX>
      <ShowAllToggle :total="customerGroups.length" :expanded="!!expanded.groups" @toggle="expanded.groups = !expanded.groups" />
    </div>
    </div>
  </div>

  <!-- ═══ Actions ═══ -->
  <div v-if="activeTab === 'cust-actions'" class="space-y-6">
    <BriefBlock :brief="tabBriefs['cust-actions']">
      <StatStrip :items="actionsStrip" :currency="baseCurrency" />
    </BriefBlock>
    <div v-if="actionTypeBreakdown.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <SectionHeader variant="caption" title="Action type breakdown"
        :hint="`Customers per action type among the ${formatNumber(nextActions.length)} loaded of ${formatNumber(nextActionsTotal)} flagged; a customer can appear under several types`" :level="2" />
      <div class="mt-4 space-y-3">
        <button v-for="row in actionTypeBreakdown" :key="row.value" type="button"
          class="flex w-full items-center gap-3 min-w-0 text-left"
          :aria-label="`Filter the queue to ${row.label}`" @click="actionType = row.value">
          <span class="w-40 shrink-0 text-sm text-ink-gray-7 truncate">{{ row.label }}</span>
          <div class="flex-1 min-w-0">
            <div class="h-2 rounded-full bg-surface-gray-2" role="img" :aria-label="`${row.label}: ${row.count} customers`">
              <div class="h-full rounded-full" :class="row.fillClass" :style="{ width: `${row.width}%` }" />
            </div>
          </div>
          <span class="tnum text-sm font-medium text-ink-gray-9 w-10 text-right shrink-0">{{ formatNumber(row.count) }}</span>
        </button>
      </div>
    </div>

    <!-- Filters -->
    <div class="flex min-w-0 flex-wrap items-center gap-3 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <Select v-model="actionType" :options="actionTypeOptions" aria-label="Filter by action type" class="text-sm" />
      <Select v-model="actionPriority" :options="actionPriorityOptions" aria-label="Filter by priority" class="text-sm" />
      <Button variant="outline" label="Clear filters" @click="clearActionFilters" />
      <span class="ml-auto text-sm text-ink-gray-6">{{ actionsCountLabel }}</span>
    </div>

    <!-- Empty state -->
    <div v-if="!filteredActions.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 text-center md:p-6">
      <p class="mt-3 text-sm text-ink-gray-6">No action items match the current filters.</p>
    </div>

    <!-- Action table, biggest money at stake first; each action is one aligned line in both action columns -->
    <div v-else class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <ScrollX label="Customers needing action">
        <List class="list-row-px-3 min-w-[56rem] text-sm" :columns="['2rem', 'minmax(12rem,1.2fr)', '8rem', 'minmax(12rem,1fr)', 'minmax(16rem,1.8fr)', '1.5rem']" aria-label="Customers needing action, largest money at stake first. Shows up to 50 rows of the filtered set.">
          <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
            <ListHeaderCell class="pr-3 border-r border-outline-gray-1">#</ListHeaderCell>
            <ListHeaderCell class="pr-3 border-r border-outline-gray-1">Customer</ListHeaderCell>
            <ListHeaderCell class="pr-3 justify-end border-r border-outline-gray-1">At stake</ListHeaderCell>
            <ListHeaderCell class="pr-3 border-r border-outline-gray-1">Actions</ListHeaderCell>
            <ListHeaderCell class="pr-3 border-r border-outline-gray-1">Next step</ListHeaderCell>
            <ListHeaderCell><span class="sr-only">Open</span></ListHeaderCell>
          </ListHeader>
          <ListRows :items="shown('actions', filteredActions.slice(0, 50))" row-key="customer_id" v-slot="{ item, index }">
            <ListRow class="cursor-pointer items-stretch py-0 border-b border-outline-gray-1" role="link" tabindex="0" @click="viewCustomerDetail(item.customer_id)" @keydown.enter="viewCustomerDetail(item.customer_id)">
              <ListCell class="py-3 pr-3 border-r border-outline-gray-1 tnum font-medium text-ink-gray-6">{{ index + 1 }}</ListCell>
              <ListCell class="py-3 pr-3 border-r border-outline-gray-1">
                <div class="min-w-0">
                  <p class="font-semibold text-ink-gray-9">{{ item.customer_name }}</p>
                  <div class="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-ink-gray-7">
                    <span>{{ item.clv_tier || NO_VALUE }}</span>
                    <StatusDot :severity="churnSeverity(item.churn_risk)" :label="`${item.churn_risk || NO_VALUE} risk`" />
                    <StatusDot :severity="healthSeverity(item.health_status)" :label="item.health_status || NO_VALUE" />
                  </div>
                </div>
              </ListCell>
              <ListCell class="py-3 pr-3 border-r border-outline-gray-1 justify-end">
                <div class="w-full text-right">
                  <div class="font-semibold tnum text-ink-gray-9">{{ money(atStake(item)) }}</div>
                  <div class="mt-1 h-1 rounded-full bg-surface-gray-2" aria-hidden="true">
                    <div class="ml-auto h-full rounded-full bg-accent" :style="{ width: `${(atStake(item) / topStake) * 100}%` }" />
                  </div>
                </div>
              </ListCell>
              <ListCell class="py-3 pr-3 border-r border-outline-gray-1">
                <div class="w-full min-w-0">
                  <div v-for="rec in item.recommendations" :key="rec.action" class="flex h-6 items-center gap-2 min-w-0" :title="`${rec.description}${recImpact(item, rec) > 0 ? ` ${recImpactLabel(rec)}: ${money(recImpact(item, rec))}` : ''}`">
                    <StatusDot :severity="prioritySeverity(rec.priority)" :label="rec.priority" />
                    <span class="truncate font-medium text-ink-gray-8">{{ actionLabel(rec.action) }}</span>
                  </div>
                </div>
              </ListCell>
              <ListCell class="py-3 pr-3 border-r border-outline-gray-1">
                <div class="w-full min-w-0">
                  <p v-for="rec in item.recommendations" :key="rec.action" class="h-6 leading-6 truncate text-ink-gray-9" :title="rec.suggestion">{{ rec.suggestion }}</p>
                </div>
              </ListCell>
              <ListCell class="py-3 justify-center"><ChevronRight class="w-4 h-4 text-ink-gray-5" aria-hidden="true" /></ListCell>
            </ListRow>
          </ListRows>
        </List>
      </ScrollX>
      <ShowAllToggle v-if="filteredActions.length > 10" :total="Math.min(filteredActions.length, 50)" :expanded="!!expanded.actions" @toggle="expanded.actions = !expanded.actions" />
    </div>
  </div>

  <!-- ═══ Cohorts ═══ -->
  <div v-if="activeTab === 'cust-cohorts'" class="space-y-6">
    <BriefBlock :brief="tabBriefs['cust-cohorts']">
      <StatStrip :items="cohortStrip" :currency="baseCurrency" />
    </BriefBlock>
    <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <SectionHeader variant="caption" title="Average retention by month since first purchase" hint="Share of each cohort that bought again, in %. M0 is always 100% and is left out; later months average fewer cohorts" :level="2" />
      <IntelligenceChart v-if="retentionConfig" class="mt-4 h-64" :config="retentionConfig" :value-format="(v) => formatPercent(v, Number.isInteger(v) ? 0 : 1)" hide-legend label="Average cohort retention by month since first purchase" />
    </div>
    <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <SectionHeader variant="caption" title="Cohort retention matrix by first-purchase month" hint="Share of the cohort that bought in that month, in %. It can rise when a lapsed customer buys again. A stronger blue cell is a higher share. M0 is always 100%" :level="2" />
      <ScrollX class="mt-4" label="Cohort retention matrix">
        <List class="list-row-px-3 min-w-[58rem] text-sm" :columns="['7rem', '3.5rem', ...Array(12).fill('3.75rem')]" aria-label="Cohort retention by month since first purchase.">
          <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
            <ListHeaderCell>Cohort</ListHeaderCell>
            <ListHeaderCell class="justify-end">Size</ListHeaderCell>
            <ListHeaderCell v-for="n in 12" :key="n" class="justify-end">M{{ n - 1 }}</ListHeaderCell>
          </ListHeader>
          <ListRows :items="cohortRows" row-key="cohort" v-slot="{ item: cohort }">
            <ListRow class="py-1.5">
              <ListCell class="font-medium text-ink-gray-8">{{ cohortLabel(cohort.cohort) }}</ListCell>
              <ListCell class="justify-end tnum text-ink-gray-7">{{ cohort.size }}</ListCell>
              <ListCell v-for="n in 12" :key="n" class="justify-end">
                <span v-if="cohort.retention[n - 1] !== undefined"
                  class="tnum block w-full rounded px-1 py-1 text-right text-ink-gray-8"
                  :style="n > 1 ? cohortShade(cohort.retention[n - 1], cohortBest) : undefined">
                  {{ formatPercent(cohort.retention[n - 1]) }}
                </span>
                <span v-else class="text-ink-gray-5" aria-label="Not reached yet">{{ NO_VALUE }}</span>
              </ListCell>
            </ListRow>
          </ListRows>
          <ListRow v-if="Object.keys((cohortAnalysis.average_retention ?? {}) as Record<string, number>).length" class="border-t border-outline-gray-2 py-2">
            <ListCell class="font-semibold text-ink-gray-8">Average</ListCell>
            <ListCell class="justify-end text-ink-gray-5">{{ NO_VALUE }}</ListCell>
            <ListCell v-for="n in 12" :key="n" class="justify-end">
              <span v-if="(cohortAnalysis.average_retention as Record<string, number>)[n - 1] !== undefined" class="tnum px-1 font-medium text-ink-gray-9">
                {{ formatPercent((cohortAnalysis.average_retention as Record<string, number>)[n - 1]) }}
              </span>
              <span v-else class="text-ink-gray-5" aria-label="Not reached yet">{{ NO_VALUE }}</span>
            </ListCell>
          </ListRow>
          <ListRow class="py-1 text-sm text-ink-gray-6">
            <ListCell>Cohorts averaged</ListCell>
            <ListCell />
            <ListCell v-for="n in 12" :key="n" class="justify-end tnum"><span class="px-1">{{ cohortsAveraged[n - 1] || NO_VALUE }}</span></ListCell>
          </ListRow>
        </List>
      </ScrollX>
      <p v-if="!cohortRows.length" class="mt-4 text-center text-sm text-ink-gray-6">No customer has a first purchase in this period, so there are no cohorts to track.</p>
    </div>
  </div>

  <!-- ═══ Patterns ═══ -->
  <div v-if="activeTab === 'cust-patterns'" class="space-y-6">
    <BriefBlock :brief="patternsBrief" />
    <div v-if="isLoadingPatterns" class="flex items-center justify-center h-64">
      <div class="text-center space-y-3">
        <SkeletonBlock class="h-24 w-96 rounded-lg mx-auto" />
        <p class="text-sm text-ink-gray-6">Loading purchase patterns...</p>
      </div>
    </div>

    <div v-else-if="purchasePatternsData?.status === 'error'"
      class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <p class="text-sm font-medium text-ink-gray-8">Purchase pattern analysis could not be completed.</p>
      <p class="mt-1 text-sm text-ink-gray-6">{{ purchasePatternsData.message || 'The analysis returned an error.' }}</p>
    </div>

    <p v-else-if="purchasePatternsData && !purchasePatternsData.summary?.total_orders" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 text-sm text-ink-gray-7 md:p-6">
      No orders from the top customers by lifetime value fall in {{ windowLabel }}, so there are no weekday or seasonal patterns to show. Widen the date range.
    </p>
    <div v-else-if="purchasePatternsData" class="space-y-6">
      <p class="text-sm text-ink-gray-7">
        <strong class="text-ink-gray-9">Analysis scope:</strong> {{ windowLabel }} · Top {{ purchasePatternsData.analysis_scope?.top_percentile }}% of customers by CLV
        ({{ formatNumber(purchasePatternsData.analysis_scope?.customer_count as number) }} customers, {{ formatNumber(purchasePatternsData.analysis_scope?.transaction_count as number) }} transactions)
      </p>

      <StatStrip
        :items="[
          { label: 'Total orders', value: formatNumber(purchasePatternsData.summary?.total_orders as number) },
          { label: 'Net sales', amount: (purchasePatternsData.summary?.total_revenue as number) ?? null },
          { label: 'Peak day', value: (purchasePatternsData.summary?.peak_day as string | undefined) ?? null },
          { label: 'Peak month', value: (purchasePatternsData.summary?.peak_month as string | undefined) ?? null },
        ]"
        :currency="baseCurrency"
      />

      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Orders and net sales by day of week" :level="2" />
        <ScrollX class="mt-4" label="Day of week analysis">
          <List class="list-row-px-3 min-w-[40rem] text-sm" :columns="['minmax(8rem,1fr)', '5rem', '7rem', '7rem', '7rem', 'minmax(6rem,1fr)']" aria-label="Order activity by day of week.">
            <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
              <ListHeaderCell>Day</ListHeaderCell>
              <ListHeaderCell class="justify-end">Orders</ListHeaderCell>
              <ListHeaderCell class="justify-end">Net sales</ListHeaderCell>
              <ListHeaderCell class="justify-end">Gross profit</ListHeaderCell>
              <ListHeaderCell class="justify-end">AOV</ListHeaderCell>
              <ListHeaderCell>Orders, relative</ListHeaderCell>
            </ListHeader>
            <ListRows :items="(purchasePatternsData.day_of_week?.data as Record<string, unknown>[])" row-key="day_name" v-slot="{ item: day }">
              <ListRow class="py-2" :class="day.day_name === purchasePatternsData.day_of_week?.peak_day ? 'bg-surface-gray-1' : 'hover:bg-surface-gray-1'">
                <ListCell class="font-medium text-ink-gray-8">
                  {{ day.day_name }}
                  <span v-if="day.day_name === purchasePatternsData.day_of_week?.peak_day" class="ml-2 text-sm font-normal text-ink-gray-7">Peak</span>
                </ListCell>
                <ListCell class="justify-end tnum text-ink-gray-7">{{ formatNumber(day.order_count as number) }}</ListCell>
                <ListCell class="justify-end tnum text-ink-gray-7">{{ money(day.total_revenue as number) }}</ListCell>
                <ListCell class="justify-end tnum text-ink-gray-7">{{ money(day.gross_profit as number) }}</ListCell>
                <ListCell class="justify-end tnum text-ink-gray-7">{{ money(day.avg_order_value as number) }}</ListCell>
                <ListCell>
                  <div class="w-full bg-surface-gray-2 rounded-full h-2" role="img" :aria-label="'Activity bar: ' + day.day_name">
                    <div class="bg-accent h-2 rounded-full" :style="{ width: `${maxDayOfWeekOrders > 0 ? ((day.order_count as number) / maxDayOfWeekOrders) * 100 : 0}%` }" />
                  </div>
                </ListCell>
              </ListRow>
            </ListRows>
          </List>
        </ScrollX>
      </div>

      <div class="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
          <SectionHeader variant="caption" title="Net sales by month of year, top customers" :hint="`Peak month ${purchasePatternsData.monthly?.peak_month ?? NO_VALUE}; net of tax`" :level="2" />
          <IntelligenceChart v-if="monthlyPatternConfig" class="mt-4" :config="monthlyPatternConfig" :value-format="moneyCompact" hide-legend label="Net sales by month of year" />
        </div>

        <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
          <SectionHeader variant="caption" title="Net sales by quarter, top customers" :hint="`Peak quarter ${purchasePatternsData.seasonal?.peak_quarter ?? NO_VALUE}; net of tax`" :level="2" />
          <IntelligenceChart v-if="seasonalDonutConfig" kind="donut" class="mt-4" :config="seasonalDonutConfig" :value-format="moneyCompact" hide-legend label="Net sales by quarter" />
          <ul v-if="seasonalKey.length" class="mt-4 space-y-2 text-sm">
            <li v-for="q in seasonalKey" :key="q.quarter" class="flex items-center gap-2">
              <span class="size-3 shrink-0 rounded-full bg-accent" :style="{ opacity: q.alpha }" aria-hidden="true" />
              <span class="flex-1 truncate text-ink-gray-8">{{ q.quarter }}</span>
              <span class="tnum text-ink-gray-9">{{ moneyCompact(q.total_revenue) }}</span>
              <span class="w-12 text-right tnum text-ink-gray-7">{{ formatPercent(q.share) }}</span>
            </li>
          </ul>
        </div>
      </div>
    </div>

    <div v-else class="text-center py-12">
      <p class="mt-4 text-ink-gray-6">No purchase pattern data available</p>
    </div>
  </div>

  <!-- ═══ Rankings ═══ -->
  <div v-if="activeTab === 'cust-rankings'" class="space-y-4">
    <BriefBlock :brief="tabBriefs['cust-rankings']">
      <StatStrip v-if="quadrantPlot" :items="quadrantStrip" :currency="baseCurrency" />
    </BriefBlock>
    <template v-if="quadrantPlot">
      <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
        <SectionHeader variant="caption" title="Margin and consistency quadrant"
          :hint="`Split at the median margin ${formatPercent(quadrantPlot.cut.margin)} and median consistency ${formatPercent(quadrantPlot.cut.consistency * 100)}; one dot per customer, dot area is lifetime net sales`" :level="2" />
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 560 258" width="100%" class="mt-4 max-h-72" role="img"
          aria-label="Each customer plotted by gross margin percent and consistency score, split into four quadrants at the median of each">
          <line :x1="QP.L" :y1="QP.B" :x2="QP.R" :y2="QP.B" style="stroke: var(--outline-gray-2)" stroke-width="1" />
          <line :x1="QP.L" :y1="QP.T" :x2="QP.L" :y2="QP.B" style="stroke: var(--outline-gray-2)" stroke-width="1" />
          <line :x1="quadrantPlot.cx" :y1="QP.T" :x2="quadrantPlot.cx" :y2="QP.B" style="stroke: var(--app-warn)" stroke-width="1.2" stroke-dasharray="4 3" opacity="0.7" />
          <line :x1="QP.L" :y1="quadrantPlot.cy" :x2="QP.R" :y2="quadrantPlot.cy" style="stroke: var(--app-warn)" stroke-width="1.2" stroke-dasharray="4 3" opacity="0.7" />
          <circle v-for="p in quadrantPlot.points" :key="p.id" :cx="p.x" :cy="p.y" :r="p.r" :style="{ fill: `var(${QUADRANT_FILL[p.q]})`, stroke: 'var(--surface-white)' }" stroke-width="0.75" opacity="0.7">
            <title>{{ p.name }}: margin {{ formatPercent(p.margin) }}, consistency {{ formatPercent(p.consistency * 100) }}, net sales {{ money(p.revenue) }}</title>
          </circle>
          <template v-for="p in quadrantPlot.points" :key="`l-${p.id}`">
            <text v-if="p.label" :x="p.x > QP.R - 130 ? p.x - p.r - 3 : p.x + p.r + 3" :y="p.y + 3.5" class="text-sm" :text-anchor="p.x > QP.R - 130 ? 'end' : 'start'" style="fill: var(--ink-gray-9); stroke: var(--surface-white); stroke-width: 3px; paint-order: stroke">{{ p.name.length > 24 ? `${p.name.slice(0, 23)}…` : p.name }}</text>
          </template>
          <path :d="`M ${QP.L - 5} ${QP.B + 4} l 4 -8 M ${QP.L + 1} ${QP.B + 4} l 4 -8`" fill="none" style="stroke: var(--ink-gray-7)" stroke-width="1.2" />
          <text :x="QP.L + 6" :y="QP.T + 12" class="text-sm" font-weight="600" style="fill: var(--ink-gray-7); stroke: var(--surface-white); stroke-width: 3px; paint-order: stroke">Cash traps</text>
          <text :x="QP.R - 6" :y="QP.T + 12" class="text-sm" font-weight="600" style="fill: var(--ink-gray-7); stroke: var(--surface-white); stroke-width: 3px; paint-order: stroke" text-anchor="end">Stars</text>
          <text :x="QP.L + 6" :y="QP.B - 14" class="text-sm" font-weight="600" style="fill: var(--ink-gray-7); stroke: var(--surface-white); stroke-width: 3px; paint-order: stroke">Drag</text>
          <text :x="QP.R - 6" :y="QP.B - 14" class="text-sm" font-weight="600" style="fill: var(--ink-gray-7); stroke: var(--surface-white); stroke-width: 3px; paint-order: stroke" text-anchor="end">Growing</text>
          <text :x="QP.L" y="238" class="text-sm" style="fill: var(--ink-gray-7)" text-anchor="start">{{ formatPercent(quadrantPlot.xmin) }}</text>
          <text :x="QP.R" y="238" class="text-sm" style="fill: var(--ink-gray-7)" text-anchor="end">{{ formatPercent(quadrantPlot.xmax) }}</text>
          <text :x="(QP.L + QP.R) / 2" y="254" class="text-sm" style="fill: var(--ink-gray-7)" text-anchor="middle">Gross margin %</text>
          <text :x="QP.R" y="254" class="text-sm" style="fill: var(--ink-gray-7)" text-anchor="end">Axis starts at {{ formatPercent(quadrantPlot.xmin) }}, not 0%</text>
          <text x="44" :y="QP.B + 4" class="text-sm" style="fill: var(--ink-gray-7)" text-anchor="end">0%</text>
          <text x="44" :y="QP.T + 4" class="text-sm" style="fill: var(--ink-gray-7)" text-anchor="end">{{ formatPercent(quadrantPlot.ymax * 100) }}</text>
          <text :x="QP.L" y="10" class="text-sm" style="fill: var(--ink-gray-7)" text-anchor="start">Consistency score</text>
        </svg>
      </div>
    </template>
    <!-- Category filters -->
    <div class="flex min-w-0 flex-wrap items-center gap-3 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <div class="flex-1 min-w-[200px]">
        <FormControl v-model="rankSearch" type="text" :debounce="300"
          placeholder="Search by name or ID..." aria-label="Search customers">
          <template #prefix><Search class="w-4 h-4 text-ink-gray-5" aria-hidden="true" /></template>
        </FormControl>
      </div>
      <Select v-model="rankTier" :options="tierFilterOptions" aria-label="Filter by tier" class="text-sm" />
      <Select v-model="rankSegment" :options="rfmSegmentFilterOptions" aria-label="Filter by segment" class="text-sm" />
      <Select v-model="rankRisk" :options="riskFilterOptions" aria-label="Filter by risk level" class="text-sm" />
    </div>
    <!-- Numeric thresholds -->
    <div class="flex min-w-0 flex-wrap items-end gap-3 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <label class="text-sm text-ink-gray-6">Min net sales
        <FormControl v-model="minRevenue" type="number" placeholder="0" aria-label="Minimum revenue" class="mt-1 w-32" />
      </label>
      <label class="text-sm text-ink-gray-6">Min gross profit
        <FormControl v-model="minGrossProfit" type="number" placeholder="0" aria-label="Minimum gross profit" class="mt-1 w-32" />
      </label>
      <label class="text-sm text-ink-gray-6">Min gross margin %
        <FormControl v-model="minMargin" type="number" placeholder="0" aria-label="Minimum margin percent" class="mt-1 w-24" />
      </label>
      <label class="text-sm text-ink-gray-6">Min months active
        <FormControl v-model="minMonths" type="number" placeholder="0" aria-label="Minimum months active" class="mt-1 w-24" />
      </label>
      <label class="text-sm text-ink-gray-6">Min consistency %
        <FormControl v-model="minScore" type="number" placeholder="0" aria-label="Minimum consistency score" class="mt-1 w-24" />
      </label>
      <Button variant="outline" label="Clear filters" @click="clearRankFilters" />
    </div>

    <div v-if="isLoadingRankings && !scorecard" class="text-center py-12">
      <p class="mt-4 text-ink-gray-7">Loading customer scorecard…</p>
    </div>

    <div v-else class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
      <ScrollX label="Customer scorecard">
        <List class="list-row-px-3 min-w-[78rem] text-sm"
          :columns="['minmax(11rem,1.5fr)', '6rem', 'minmax(7rem,1fr)', '6rem', ...sortableCols.map(() => '6.5rem'), '8rem']"
          aria-label="Customer scorecard with revenue, gross profit, margin, months active and consistency. Click a metric header to sort, or a row to drill into that customer's orders.">
          <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
            <ListHeaderCell>Customer</ListHeaderCell>
            <ListHeaderCell>Tier</ListHeaderCell>
            <ListHeaderCell>Segment</ListHeaderCell>
            <ListHeaderCell>Risk</ListHeaderCell>
            <ListHeaderCellSort v-for="col in sortableCols" :key="col.key" align="end"
              :direction="rankSort === col.key ? rankDir : null" @click="setRankSort(col.key)">{{ col.label }}</ListHeaderCellSort>
            <ListHeaderCell>Quadrant</ListHeaderCell>
          </ListHeader>
          <ListRows :items="shown('rank', scorecardRows)" row-key="customer" v-slot="{ item: c }">
            <ListRow class="cursor-pointer py-2" role="link" tabindex="0" @click="drillCustomerOrders(c)" @keydown.enter="drillCustomerOrders(c)">
              <ListCell class="text-ink-gray-8"><span class="truncate">{{ c.customer_name }}</span></ListCell>
              <ListCell class="text-ink-gray-7"><span class="truncate">{{ c.clv_tier || NO_VALUE }}</span></ListCell>
              <ListCell class="text-ink-gray-7"><span class="truncate">{{ c.rfm_segment || NO_VALUE }}</span></ListCell>
              <ListCell><StatusDot :severity="churnSeverity(c.churn_risk)" :label="c.churn_risk || NO_VALUE" /></ListCell>
              <ListCell class="gap-2 tnum font-medium text-ink-gray-9">
                <span class="relative h-3 flex-1 min-w-0"><span class="absolute inset-y-0 left-0 bg-accent" :style="{ width: barPct(c.revenue, rankMaxRevenue) }" /></span>
                <span class="shrink-0">{{ money(c.revenue) }}</span>
              </ListCell>
              <ListCell class="justify-end tnum font-medium" :class="deltaInk(c.gross_profit)">{{ money(c.gross_profit) }}</ListCell>
              <ListCell class="justify-end tnum" :class="deltaInk(c.margin_pct)">{{ formatPercent(c.margin_pct) }}</ListCell>
              <ListCell class="justify-end tnum text-ink-gray-7">{{ c.months_active }}/{{ c.total_months }}</ListCell>
              <ListCell class="justify-end tnum text-ink-gray-9">{{ c.consistency_score == null ? NO_VALUE : formatPercent(c.consistency_score * 100) }}</ListCell>
              <ListCell class="justify-end tnum">
                <StatusDot v-if="c.health_score != null" :severity="healthSeverity(c.health_status)" :label="String(Math.round(c.health_score))" />
                <span v-else class="text-ink-gray-7">{{ NO_VALUE }}</span>
              </ListCell>
              <ListCell class="text-ink-gray-7">{{ c.quadrant || NO_VALUE }}</ListCell>
            </ListRow>
          </ListRows>
        </List>
        <div v-if="!scorecardRows.length" class="py-12 text-center text-ink-gray-6">No customers match these filters.</div>
      </ScrollX>
      <ShowAllToggle :total="scorecardRows.length" :expanded="!!expanded.rank" @toggle="expanded.rank = !expanded.rank" />
      <p class="pt-3 text-center text-sm text-ink-gray-6">
        {{ fmtInt(expanded.rank ? scorecardRows.length : Math.min(scorecardRows.length, 10)) }} of {{ fmtInt(scorecardRows.length) }} customers
        <span v-if="scorecard && scorecard.customers.length !== scorecardRows.length">match the filters ({{ fmtInt(scorecard.customers.length) }} in total)</span>
      </p>
    </div>
  </div>
  <p v-if="sourceNote" class="text-sm text-ink-gray-7">{{ sourceNote }}</p>
</template>
