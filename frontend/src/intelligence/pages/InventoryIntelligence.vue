<script setup lang="ts">
defineOptions({ name: 'InventoryIntelligence' })
import { Button, Tabs, Spinner } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { apiCall, ignoreRejection } from '../helpers/api'
import { ArrowRight, ArrowRightLeft, Layers } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useQueryIndex, useQueryParam } from '../composables/useQueryParam'
import { createToast } from '../helpers/toasts'
import {
  severityFill,
  ragSeverity, prioritySeverity, type Severity,
} from '../utils/status'
import { fmtDays, fmtInt, formatDate, formatCount, formatMoney, formatPercent, asNumber, NO_VALUE } from '../utils/format'
import IntelligenceChart from '../components/IntelligenceChart.vue'
import { themeColor } from '../utils/chartTheme'
import type { AxisChartConfig } from '../utils/chartConfig'
import { isCustomRange } from '../utils/dateRangePresets'
import IntelligenceDateFilter from '../components/IntelligenceDateFilter.vue'
import { useDrillDown } from '../composables/useDrillDown'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'
import OverviewEmptyState from '../components/OverviewEmptyState.vue'
import SectionHeader from '../components/SectionHeader.vue'
import type { Brief } from '../components/TabBrief.vue'
import InsightBanner from '../components/InsightBanner.vue'
import AttentionList, { type AttentionItem } from '../components/AttentionList.vue'
import StatusDot from '../components/StatusDot.vue'
import { dashboardTitle } from '../helpers/dashboards'
import { briefActionItems, headlineOnly, headlineOnlyBriefs } from '../helpers/briefActions'
import StatStrip, { type StatItem } from '../components/StatStrip.vue'
import RefreshButton from '../components/RefreshButton.vue'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import ShowAllRow from '../components/ShowAllRow.vue'
import { tidyName } from '../helpers/names'
import {
  abcPareto as abcParetoOf,
  agingZones as agingZonesOf,
  capRows as capRowsOf,
  coveragePct,
  deltaBasisFor,
  groupGm,
  itemCv,
  suffixed,
} from './inventoryLogic'


const INV_ENDPOINT = 'nakhoda.api.intelligence.inventory.get_inventory_detail'
const drillDown = useDrillDown()

const dateFilter = useQueryParam('range', '12m')
const route = useRoute()

// Training state
const isTraining = ref(false)
const trainingStatus = ref('')
const trainingSuccess = ref(false)

// Tab management
const tabIds = ['overview', 'turnover', 'abc-xyz', 'itemwise-be', 'aging', 'warehouses', 'procurement']
const tabIndex = useQueryIndex('tab', tabIds)

const tabDefs = [
  { label: 'Stock overview', value: 0 },
  { label: 'Turnover', value: 1 },
  { label: 'ABC/XYZ', value: 2 },
  { label: 'Itemwise break-even', value: 3 },
  { label: 'Aging (FIFO)', value: 4 },
  { label: 'Warehouses and transfers', value: 5 },
  { label: 'Procurement', value: 6 },
]

const activeTab = computed(() => tabIds[tabIndex.value] ?? 'overview')

const tabBriefs = computed(() => headlineOnlyBriefs(inventoryData.value?.tab_briefs))
const itemwiseBeBrief = computed(() => headlineOnly(itemwiseBeData.value?.brief as Brief | undefined))
const turnoverStrip = computed<StatItem[]>(() => [
  { label: 'Stock turns', value: asNumber(turnoverAnalysis.value.overall_turnover_ratio), unit: '×', sublabel: `COGS ÷ average stock value, last ${windowText.value}`, ...deltaBasis.value, delta: asNumber(turnoverAnalysis.value.turnover_change) },
  { label: 'Days of sales in stock', value: fmtDays(asNumber(turnoverAnalysis.value.days_sales_inventory)), sublabel: `365 ÷ stock turns, all groups, last ${windowText.value}`, higherIsBetter: false, ...deltaBasis.value, delta: asNumber(turnoverAnalysis.value.dsi_change) },
  { label: 'Gross margin', percent: asNumber(turnoverAnalysis.value.gross_margin_pct), sublabel: `(Revenue − COGS) ÷ revenue, last ${windowText.value}`, deltaUnit: 'pp' as const, ...deltaBasis.value, delta: asNumber(turnoverAnalysis.value.gross_margin_change) },
  { label: 'Stock value', amount: asNumber(turnoverAnalysis.value.current_inventory_value), sublabel: 'On hand at period end', ...deltaBasis.value, delta: asNumber(turnoverAnalysis.value.inventory_value_change) },
])

interface TurnoverRow {
  group: string
  sales?: number
  cogs?: number
  stock?: number
  itr?: number
  dsi?: number
  gm?: number
}
const turnoverRows = computed<TurnoverRow[]>(() =>
  ((turnoverAnalysis.value.by_product_group as Record<string, unknown>[]) ?? []).map((g) => {
    const sales = asNumber(g.sales_12m)
    const cogs = asNumber(g.cogs_12m)
    return { group: tidyName(g.item_group), sales, cogs, stock: asNumber(g.current_stock_value), itr: asNumber(g.turnover_ratio), dsi: asNumber(g.dsi), gm: groupGm(sales, cogs) }
  }),
)
const turnoverTotal = computed<TurnoverRow>(() => ({
  group: 'Total',
  sales: asNumber(turnoverAnalysis.value.revenue_12m),
  cogs: asNumber(turnoverAnalysis.value.cogs_12m),
  stock: asNumber(turnoverAnalysis.value.current_inventory_value),
  itr: asNumber(turnoverAnalysis.value.overall_turnover_ratio),
  dsi: asNumber(turnoverAnalysis.value.days_sales_inventory),
  gm: asNumber(turnoverAnalysis.value.gross_margin_pct),
}))

// Itemwise BE state (supplementary fetch — not the primary payload)
const itemwiseBeData = ref<Record<string, unknown> | null>(null)

// Tables past 10 rows (20 for itemwise) are capped; each has a "Show all" flag here.
const expanded = ref<Record<string, boolean>>({})
const capRows = <T,>(key: string, rows: readonly T[] | undefined, limit = 10): T[] => capRowsOf(rows, !!expanded.value[key], limit)
const itemwiseItems = computed(() => (itemwiseBeData.value?.items as unknown[] | undefined) ?? [])
// Every row can come back without a break-even quantity; ranking 600 dashes tells nobody anything.
const itemwiseHasCoverage = computed(() => itemwiseItems.value.some((i) => coveragePct(i) !== undefined))
const itemwiseBeLoading = ref(false)
const itemwiseBeError = ref<string | null>(null)

/** Shape of the inventory_intelligence endpoint payload. */
interface InventoryIntelligenceData {
  base_currency?: string
  stock_overview?: Record<string, unknown>
  turnover_analysis?: Record<string, unknown>
  aging_analysis?: Record<string, unknown>
  warehouse_analysis?: Record<string, unknown>
  transfer_recommendations?: unknown[]
  dead_stock?: Record<string, unknown>
  procurement_insights?: Record<string, unknown>
  abc_xyz?: AbcXyzData
  demand_planning?: Record<string, unknown> | null
  generated_at?: string
  company?: string
  period?: { start: string | null; end: string }
  tab_briefs?: Record<string, Brief>
  [k: string]: unknown
}

const {
  data: inventoryData,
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
} = useIntelligenceDashboard<InventoryIntelligenceData>({
  url: 'nakhoda.api.intelligence.inventory.inventory_intelligence',
  params: computed(() => ({ date_filter: dateFilter.value })),
  cache: 'inventory-intelligence',
})


// Train/refresh inventory intelligence
async function trainInventoryIntelligence() {
  isTraining.value = true
  trainingStatus.value = ''

  try {
    const result = await apiCall<Record<string, unknown>>('nakhoda.api.intelligence.inventory.train_inventory_intelligence', {
      date_filter: dateFilter.value,
    })
    trainingStatus.value = 'Analysis complete'
    trainingSuccess.value = true
    const stockOverview = (result.stock_overview as Record<string, unknown>) || {}
    createToast({
      title: 'Analysis complete',
      message: `Analyzed ${formatCount(stockOverview.total_skus as number)} SKUs across ${formatCount(stockOverview.warehouse_count as number)} warehouses`,
      variant: 'success',
    })
    // Refetch the primary payload through the composable so the UI sees the
    // freshly-trained numbers. Writing back into a now-computed `data` is no
    // longer an option.
    ignoreRejection(reload())
  } catch (e: unknown) {
    trainingStatus.value = `Analysis error: ${(e instanceof Error ? e.message : String(e))}`
    trainingSuccess.value = false
    createToast({
      title: 'Analysis error',
      message: (e instanceof Error ? e.message : String(e)) || 'Analysis failed',
      variant: 'error',
    })
  } finally {
    isTraining.value = false
  }
}

// Train ABC/XYZ Classification
const isTrainingAbcXyz = ref(false)
async function trainAbcXyz() {
  isTrainingAbcXyz.value = true

  try {
    const result = await apiCall('nakhoda.api.intelligence.inventory.inventory_classification', {
      refresh: true,
      date_filter: dateFilter.value,
    })
    createToast({
      title: 'ABC/XYZ Classification Complete',
      message: `Classified ${formatCount((result as Record<string, unknown>)?.total_items as number)} items`,
      variant: 'success',
    })
    ignoreRejection(reload())
  } catch (e: unknown) {
    createToast({
      title: 'Classification error',
      message: (e instanceof Error ? e.message : String(e)) || 'Classification failed',
      variant: 'error',
    })
  } finally {
    isTrainingAbcXyz.value = false
  }
}

/** Counts per ABC/XYZ class for the summary cards. */
interface AbcXyzSummary {
  a_count?: number; b_count?: number; c_count?: number
  x_count?: number; y_count?: number; z_count?: number
}
/** Shape of the abc_xyz sub-object returned by inventory_intelligence. */
interface AbcXyzData {
  summary?: AbcXyzSummary
  abc_summary?: unknown[]
  top_items?: unknown[]
  matrix?: Record<string, unknown>[]
  total_items?: number
  classification_date?: string
  [k: string]: unknown
}

// Computed values
const stockOverview = computed(() => (inventoryData.value?.stock_overview as Record<string, unknown>) || {})
const turnoverAnalysis = computed(() => (inventoryData.value?.turnover_analysis as Record<string, unknown>) || {})
const agingAnalysis = computed(() => (inventoryData.value?.aging_analysis as Record<string, unknown>) || {})
const warehouseAnalysis = computed(() => (inventoryData.value?.warehouse_analysis as Record<string, unknown>) || {})
const transferRecommendations = computed(() => (inventoryData.value?.transfer_recommendations as unknown[]) || [])
const deadStock = computed(() => (inventoryData.value?.dead_stock as Record<string, unknown>) || {})
const procurementInsights = computed(() => (inventoryData.value?.procurement_insights as Record<string, unknown>) || {})
const abcXyz = computed(() => (inventoryData.value?.abc_xyz as AbcXyzData | null) ?? null)
/** ABC rows by XYZ columns for the management grid; each cell is the payload `matrix` row for that class. */
const abcGrid = computed(() => {
  const m = (abcXyz.value?.matrix ?? []) as { class?: string; item_count?: number; total_value?: number; stock_value?: number }[]
  return ['A', 'B', 'C'].map(a => ({
    abc: a,
    cells: ['X', 'Y', 'Z'].map(x => ({ cls: a + x, row: m.find(r => r.class === a + x) })),
  }))
})
/** Pareto concentration: each ABC class's share of classified sales value, with its share of items. */
const abcPareto = computed(() => abcParetoOf(abcXyz.value?.abc_summary))
const demandPlanning = computed(() => (inventoryData.value?.demand_planning as Record<string, unknown> | null) ?? null)

// Format helpers
const baseCurrency = computed(() => inventoryData.value?.base_currency)
const money = (value: number | null | undefined) => formatMoney(value, baseCurrency.value, { compact: true })

// Windowed sections follow the selected filter. Dead stock (180d no-sale) and
// aging buckets are fixed by definition and keep their own labels.
const windowText = computed(() =>
  isCustomRange(dateFilter.value) ? 'selected range' : dateFilter.value === 'all' ? 'all time' : dateFilter.value,
)

function openDetail(title: string, metric: string, extra: Record<string, unknown> = {}) {
  drillDown.open(INV_ENDPOINT, title, { metric, date_filter: dateFilter.value, ...extra })
}
function openWarehouse(wh: unknown) {
  const name = (wh as Record<string, unknown>).warehouse as string
  openDetail(`${name} Stock`, 'warehouse_stock', { warehouse: name })
}


const reorderRows = computed(() => (procurementInsights.value.reorder_needed as Record<string, unknown>[] | undefined) ?? [])
const reorderTotal = computed(() => asNumber(procurementInsights.value.reorder_count))
const pendingRows = computed(() => (procurementInsights.value.pending_orders as Record<string, unknown>[] | undefined) ?? [])
const pendingTotal = computed(() => asNumber(procurementInsights.value.pending_orders_count))
const demandSummary = computed(() => demandPlanning.value?.summary as Record<string, unknown> | undefined)
const demandAlerts = computed(() => (demandPlanning.value?.reorder_alerts as Record<string, unknown>[] | undefined) ?? [])
const demandTotal = computed(() => asNumber(demandSummary.value?.total_items))

// --- overview tab: hero chart & attention rail ---------------------------------

/** Groups with positive stock, ordered by value (from the payload). */
const heroGroups = computed(
  () => (stockOverview.value.by_item_group as Record<string, unknown>[] | undefined) ?? []
)
const heroTotalValue = computed(() =>
  heroGroups.value.reduce((s, g) => s + (g.stock_value as number || 0), 0)
)
/** Dominant group's share of total on-hand value (0–100). */
const heroDominantPct = computed(() => {
  if (!heroTotalValue.value || !heroGroups.value[0]) return undefined
  return Math.round((heroGroups.value[0].stock_value as number || 0) / heroTotalValue.value * 100)
})
/** One group's share of total on-hand value (0-100). */
const heroSharePct = (value: number): number | undefined => (heroTotalValue.value > 0 ? (value / heroTotalValue.value) * 100 : undefined)
const heroInStockCount = computed(() =>
  heroGroups.value.reduce((s, g) => s + (g.item_count as number || 0), 0)
)

/** Reorder sublabel: denominator for the attention-rail item. */
const reorderSubLabel = computed((): string | undefined => {
  const total = asNumber(stockOverview.value.total_skus)
  return total ? `of ${formatCount(total)} active SKUs` : undefined
})

const agingBuckets = computed(
  () => agingAnalysis.value.age_buckets as Record<string, { value: number; count: number }> | undefined
)
const hasAgingData = computed(() => !!agingBuckets.value)

const agingRiskValue = computed(() => {
  const b = agingBuckets.value
  if (!b) return 0
  return (b['181-365 days']?.value ?? 0) + (b['365+ days']?.value ?? 0)
})
const agingRiskCount = computed(() => {
  const b = agingBuckets.value
  if (!b) return 0
  return (b['181-365 days']?.count ?? 0) + (b['365+ days']?.count ?? 0)
})

/** Portfolio split by age zone (0-180d, 181-365d, 365+d); shares are of the FIFO snapshot total. */
const agingZones = computed(() => agingZonesOf(agingBuckets.value))

/** One-line overview brief built from payload figures already on the page. */
const overviewSummary = computed(() => {
  const oos = asNumber(stockOverview.value.out_of_stock_count)
  const total = asNumber(stockOverview.value.total_skus)
  if (oos === undefined || !total) return ''
  if (oos === 0) return 'No active SKUs have zero or negative projected stock.'
  return `${formatCount(oos)} of ${formatCount(total)} active SKUs have no projected stock, ${formatPercent((oos / total) * 100)}.`
})

const deltaBasis = computed(() => deltaBasisFor(dateFilter.value))

const overviewStrip = computed<StatItem[]>(() => {
  const t = turnoverAnalysis.value
  const basis = deltaBasis.value
  return [
    { label: 'Stock value', amount: asNumber(stockOverview.value.total_value), delta: asNumber(t.inventory_value_change), ...basis },
    { label: 'Stock turns', value: asNumber(t.overall_turnover_ratio), unit: '×', delta: asNumber(t.turnover_change), ...basis },
    { label: 'Days of sales in stock', value: fmtDays(asNumber(t.days_sales_inventory)), delta: asNumber(t.dsi_change), higherIsBetter: false, ...basis },
    { label: 'Gross margin', percent: asNumber(t.gross_margin_pct), delta: asNumber(t.gross_margin_change), deltaUnit: 'pp' as const, ...basis },
  ]
})

/** Chart and section titles describe the content; the finding sits in the lead line and the tab brief. */
const heroTitle = 'Stock value by item group'
const heroLead = computed(() => {
  const top = heroGroups.value[0]
  return top && (heroDominantPct.value ?? 0) > 0 ? `${tidyName(top.item_group)} holds ${heroDominantPct.value}% of stock value.` : ''
})
const agingTitle = 'Stock value by age of stock'
const paretoTitle = 'Sales concentration by ABC class'

const agingStrip = computed<StatItem[]>(() => {
  const z = agingZones.value
  const risk = hasAgingData.value ? agingRiskValue.value : undefined
  return [
    { label: 'Aged 181+ days', amount: risk, tone: (risk ?? 0) > 0 ? 'warn' : undefined, sublabel: itemsLabel(agingRiskCount.value) },
    { label: 'Aged 365+ days, write-off risk', amount: z[2]?.value, tone: (z[2]?.value ?? 0) > 0 ? 'neg' : undefined, sublabel: itemsLabel(z[2]?.count) },
    { label: 'Stock value, FIFO snapshot', amount: z[0]?.total, sublabel: 'Positive-stock items' },
    { label: 'Items analyzed', value: formatCount(asNumber(agingAnalysis.value.total_items_analyzed)) },
  ]
})

const topWarehouse = computed(() =>
  ((warehouseAnalysis.value.by_warehouse as Record<string, unknown>[] | undefined) ?? [])
    .reduce<Record<string, unknown> | undefined>((m, w) => (!m || Number(w.stock_value) > Number(m.stock_value) ? w : m), undefined),
)
const warehouseStrip = computed<StatItem[]>(() => [
  { label: 'Stock value', amount: asNumber(warehouseAnalysis.value.total_stock_value) },
  { label: 'Warehouses', value: formatCount(asNumber(warehouseAnalysis.value.total_warehouses)) },
  { label: 'Largest warehouse', percent: asNumber(topWarehouse.value?.pct_of_total), sublabel: topWarehouse.value ? String(topWarehouse.value.warehouse) : undefined },
  { label: 'Transfers suggested', value: formatCount(transferRecommendations.value.length) },
])

const procurementStrip = computed<StatItem[]>(() => {
  const reorderNow = asNumber(demandSummary.value?.reorder_now_count)
  const monitor = asNumber(demandSummary.value?.monitor_count)
  return [
    { label: 'Items to reorder', value: formatCount(reorderTotal.value), tone: (reorderTotal.value ?? 0) > 0 ? 'neg' : undefined, sublabel: reorderSubLabel.value },
    { label: 'Reorder now (forecast)', value: formatCount(reorderNow), tone: (reorderNow ?? 0) > 0 ? 'neg' : undefined },
    { label: 'Pending purchase orders', value: formatCount(pendingTotal.value) },
    { label: 'Monitor', value: formatCount(monitor) },
    { label: 'Adequate', value: formatCount(asNumber(demandSummary.value?.adequate_count)) },
    { label: 'Items forecast', value: formatCount(demandTotal.value) },
  ]
})


/** One-line description of the no-projected-stock items for the attention rail: the reorder rows the stockout count itself tests. */
const oosDescription = computed(() => {
  if (asNumber(stockOverview.value.out_of_stock_count) === undefined) return ''
  const top3 = reorderRows.value
    .filter(r => (asNumber(r.projected_stock) ?? Number.POSITIVE_INFINITY) <= 0)
    .slice(0, 3)
    .map(r => String(r.item_name ?? r.item_code))
    .join(', ')
  return top3 ? `Top demand: ${top3}.` : ''
})

/** Top item with positive stock below 14d threshold (for low-stock rail entry). */
const lowStockTop = computed(
  () => reorderRows.value.find(r => (r.current_stock as number) > 0)
)

/** Navigate to a tab by its ID string. */
function goToTab(id: string) {
  const idx = tabIds.indexOf(id)
  if (idx >= 0) tabIndex.value = idx
}

const itemsLabel = (n: unknown) => {
  const v = asNumber(n)
  return v === undefined ? NO_VALUE : `${formatCount(v)} ${v === 1 ? 'item' : 'items'}`
}
/** Only stock past 180 days is at risk; younger ages stay neutral. */
const ageInk = (days: unknown) => ((asNumber(days) ?? 0) > 180 ? 'text-neg' : 'text-ink-gray-9')
const RAG_WORDS: Record<Severity, string> = { critical: 'Off track', high: 'Off track', medium: 'Watch', low: 'On track', none: '' }
const ragLabel = (rag: unknown) => RAG_WORDS[ragSeverity(rag as string)]

const overviewBrief = computed<Brief | null>(() => {
  if (!overviewSummary.value) return null
  const so = stockOverview.value
  const severity = (asNumber(so.out_of_stock_count) ?? 0) > 0 ? 'high' : (asNumber(so.low_stock_count) ?? 0) > 0 ? 'medium' : 'none'
  return { severity, headline: overviewSummary.value }
})

const rowName = (r: Record<string, unknown>) => String(r.item_name ?? r.item_code)
/** Ranked by consequence; every row links to the detail that resolves it. */
const attentionItems = computed<AttentionItem[]>(() => {
  const so = stockOverview.value
  const items: AttentionItem[] = []
  const reorder = reorderTotal.value ?? 0
  if (reorder > 0) {
    const top = reorderRows.value[0]
    items.push({
      severity: 'high',
      text: `${formatCount(reorder)} items need reorder`,
      consequence: [
        reorderSubLabel.value,
        top && `${rowName(top)}: ${formatCount(asNumber(top.current_stock))} on hand, ${formatCount(asNumber(top.avg_daily_demand), { decimals: 1 })} a day`,
      ].filter(Boolean).join('. ') + '.',
      link: { label: 'View reorder list', onClick: () => openDetail('Items needing reorder', 'reorder_items') },
    })
  }
  const pending = pendingTotal.value ?? 0
  if (pending > 0) {
    const p = pendingRows.value[0]
    items.push({
      severity: 'medium',
      text: `${formatCount(pending)} purchase orders pending`,
      consequence: p ? `Oldest: ${String(p.supplier_name ?? p.supplier)}, ${money(asNumber(p.grand_total))}, ${fmtDays(asNumber(p.days_pending))} pending.` : undefined,
      link: { label: 'View procurement tab', onClick: () => goToTab('procurement') },
    })
  }
  const low = asNumber(so.low_stock_count) ?? 0
  if (low > 0) {
    const t = lowStockTop.value
    items.push({
      severity: 'medium',
      text: `${formatCount(low)} low-stock items`,
      consequence: `Below 14 days of supply.${t ? ` ${rowName(t)}: ${formatCount(asNumber(t.current_stock))} units against ${formatCount(asNumber(t.avg_daily_demand), { decimals: 1 })} a day.` : ''}`,
      link: { label: 'View low-stock items', onClick: () => openDetail('Low-stock items', 'low_stock_items') },
    })
  }
  if (agingRiskCount.value > 0) {
    const o = (agingAnalysis.value.oldest_items as Record<string, unknown>[] | undefined)?.[0]
    items.push({
      severity: 'medium',
      text: `${itemsLabel(agingRiskCount.value)} aged 181+ days`,
      consequence: `${money(agingRiskValue.value)} at write-off risk.${o ? ` Oldest: ${rowName(o)}, ${fmtDays(asNumber(o.avg_age_days))}.` : ''}`,
      link: { label: 'View aging tab', onClick: () => goToTab('aging') },
    })
  }
  const dead = asNumber(deadStock.value.total_value) ?? 0
  if (dead > 0) {
    items.push({
      severity: 'medium',
      text: `Dead stock worth ${money(dead)}`,
      consequence: `${itemsLabel(deadStock.value.total_items)} with no sales in 180+ days.`,
    })
  }
  return items
})


// Age bucket: only stock past 180 days is at risk; everything younger is neutral
function ageBucketSeverity(name: string): Severity {
  if (name.includes('365+')) return 'high'
  if (name.includes('181-365')) return 'medium'
  return 'none'
}

const SOURCES = ['ERPNext Bin', 'ERPNext Stock Ledger Entry', 'ERPNext Sales Invoice', 'ERPNext Purchase Order']
const FOOTNOTE = 'Stock turns = COGS ÷ average stock value. Days of sales in stock = 365 ÷ stock turns. Gross margin = (revenue − COGS) ÷ revenue. Changes compare with the prior period of equal length.'
const snapshotDate = computed(() => (inventoryData.value?.generated_at ?? '').slice(0, 10) || NO_VALUE)
const retrievedDate = snapshotDate
/** Page descriptor "when": stock is a snapshot, flows follow the date filter. */
const periodText = computed(() => {
  const p = inventoryData.value?.period
  const flows = p?.start ? `${p.start}..${p.end}` : `to ${p?.end ?? snapshotDate.value}`
  return `Snapshot ${snapshotDate.value}, flows ${flows}, AC`
})

/** Age class widths in days. The 365+ class has no upper bound, so it gets no fixed width (see `openEndWidth`). */
const AGE_WIDTH: Record<string, number> = {
  '0-30 days': 30, '31-60 days': 30, '61-90 days': 30, '91-180 days': 90, '181-365 days': 185,
}
const OPEN_CLASS = '365+ days'
const OPEN_END_MIN_WIDTH = 30
/** Right edge cut as a zigzag: the class continues past the drawn end. */
const OPEN_END_CLIP = 'polygon(0 0, 100% 0, 90% 12%, 100% 25%, 90% 38%, 100% 50%, 90% 62%, 100% 75%, 90% 88%, 100% 100%, 0 100%)'
/** Average age of the oldest item: the observed extent of the open class (payload lists the oldest first). */
const oldestAgeDays = computed(() =>
  asNumber((agingAnalysis.value.oldest_items as Record<string, unknown>[] | undefined)?.[0]?.avg_age_days),
)
/** Days past 365 up to the oldest item's average age, never narrower than one short class. */
const openEndWidth = computed(() => Math.max(OPEN_END_MIN_WIDTH, Math.round((oldestAgeDays.value ?? 0) - 365)))
/** Variable-width columns: height is value per day of the class, so the area is the value. */
const agingColumns = computed(() => {
  const cols = Object.entries(agingBuckets.value ?? {}).map(([name, v]) => {
    const open = name === OPEN_CLASS
    const width = open ? openEndWidth.value : AGE_WIDTH[name] ?? 30
    const value = Number(v.value) || 0
    return { name, width, open, value, count: v.count, density: value / width, severity: ageBucketSeverity(name) }
  })
  const max = Math.max(0, ...cols.map(c => c.density))
  return cols.map(c => ({ ...c, heightPct: max > 0 ? Math.round((c.density / max) * 85) : 0 }))
})
const agingHint = computed(() => {
  const oldest = oldestAgeDays.value === undefined ? '' : ` (${formatCount(Math.round(oldestAgeDays.value))} days)`
  return `FIFO snapshot ${snapshotDate.value}, ${baseCurrency.value ?? ''}, positive-stock items only. Column width is the age class in days and height is value per day, so area is value. The 365+ class has no upper bound: its column runs to the average age of the oldest item${oldest}, at least ${OPEN_END_MIN_WIDTH} days wide, and its broken end marks it as open.`
})
const agingAria = computed(() => `Stock value by age class: ${agingColumns.value.map(c => `${c.name} ${money(c.value)}`).join(', ')}`)

/** Fill is actual units, tick is break-even units; both on one 0 to max(actual, break-even) scale. */
function bulletBar(item: unknown): { bar: number; mark: number } | null {
  const r = item as Record<string, unknown>
  const be = asNumber(r.be_qty)
  const actual = asNumber(r.actual_qty)
  if (be === undefined || actual === undefined || be <= 0) return null
  const top = Math.max(be, actual)
  return { bar: (actual / top) * 100, mark: (be / top) * 100 }
}

const paretoConfig = computed<AxisChartConfig>(() => {
  let cum = 0
  return {
    title: '',
    data: abcPareto.value.map(p => {
      cum += p.pct ?? 0
      return { cls: `Class ${p.cls}`, 'Share of sales': p.pct ?? 0, 'Cumulative share': Math.min(100, cum) }
    }),
    xAxis: { key: 'cls', type: 'category' as const },
    yAxis: { title: 'Share of sales value, %', yMin: 0 },
    series: [
      { name: 'Share of sales', type: 'bar' as const, scenario: 'AC' as const, showDataLabels: true },
      { name: 'Cumulative share', type: 'line' as const, color: themeColor('--app-accent'), showDataPoints: true },
    ],
    reference: [{ value: 100, label: '100%' }],
    // Each class's share of items: the finding that sat as a sentence under the chart.
    annotations: abcPareto.value.map(p => ({
      x: `Class ${p.cls}`,
      series: 'Share of sales',
      text: `Class ${p.cls} is ${p.itemPct === null ? NO_VALUE : formatPercent(p.itemPct)} of items`,
    })),
  }
})

interface StockPoint { month: string; value: number | null; py_value: number | null }
interface TurnPoint { month: string; itr: number | null; py_itr: number | null; partial: boolean }
const stockPoints = computed(() => (turnoverAnalysis.value.stock_value_series as StockPoint[] | undefined) ?? [])
/** The running month's COGS covers fewer days than its stock base, so its turns are left out. */
const turnPoints = computed(() => ((turnoverAnalysis.value.turnover_series as TurnPoint[] | undefined) ?? []).filter(p => !p.partial))
const hasPy = (rows: (number | null)[]) => rows.some(v => v !== null && v !== undefined)

/** Month-end stock value: prior year as the wide light column, actual overlaid in front (IBCS overlapped columns). */
const stockValueConfig = computed<AxisChartConfig | null>(() => {
  const rows = stockPoints.value
  if (rows.length < 2) return null
  const py = hasPy(rows.map(r => r.py_value))
  const last = rows[rows.length - 1]
  return {
    title: '',
    data: rows.map(r => ({ month: r.month, 'Prior year': r.py_value, Actual: r.value })),
    xAxis: { key: 'month', type: 'category' as const },
    yAxis: { title: `Stock value at month end, ${baseCurrency.value ?? ''}`, yMin: 0 },
    series: [
      ...(py ? [{ name: 'Prior year', type: 'bar' as const, scenario: 'PY' as const }] : []),
      { name: 'Actual', type: 'bar' as const, scenario: 'AC' as const, overlay: py },
    ],
    annotations: last.value !== null && last.py_value !== null
      ? [{ x: last.month, series: 'Actual', text: `${last.month}: ${money(last.value)} against ${money(last.py_value)} a year earlier` }]
      : [],
  }
})

/** Annualised stock turns per month: actual line against the same month a year earlier. */
const turnsConfig = computed<AxisChartConfig | null>(() => {
  const rows = turnPoints.value
  if (rows.length < 2 || !hasPy(rows.map(r => r.itr))) return null
  const py = hasPy(rows.map(r => r.py_itr))
  const last = [...rows].reverse().find(r => r.itr !== null)
  return {
    title: '',
    data: rows.map(r => ({ month: r.month, 'Prior year': r.py_itr, Actual: r.itr })),
    xAxis: { key: 'month', type: 'category' as const },
    yAxis: { title: 'Stock turns, annualised ×', yMin: 0 },
    series: [
      ...(py ? [{ name: 'Prior year', type: 'line' as const, scenario: 'PY' as const }] : []),
      { name: 'Actual', type: 'line' as const, scenario: 'AC' as const },
    ],
    annotations: last && last.py_itr !== null
      ? [{ x: last.month, series: 'Actual', text: `${last.month}: ${formatCount(last.itr as number, { decimals: 1 })}× against ${formatCount(last.py_itr, { decimals: 1 })}× a year earlier` }]
      : [],
  }
})

/** Matrix cell shade grows with the cell's sales value. */
const abcCellMax = computed(() => Math.max(0, ...((abcXyz.value?.matrix ?? []) as { total_value?: number }[]).map(r => Number(r.total_value) || 0)))
const abcCellFill = (value: unknown): string | undefined => {
  const v = asNumber(value)
  if (v === undefined || abcCellMax.value <= 0) return undefined
  return `color-mix(in srgb, var(--app-accent) ${Math.round(4 + (v / abcCellMax.value) * 36)}%, transparent)`
}

// Load itemwise break-even data
async function loadItemwiseBe() {
  if (itemwiseBeData.value) return

  itemwiseBeLoading.value = true
  itemwiseBeError.value = null

  try {
    const result = await apiCall('nakhoda.api.intelligence.inventory.item_breakeven', {
      period: 'Quarterly',
    })
    itemwiseBeData.value = result as Record<string, unknown>
  } catch (e: unknown) {
    itemwiseBeError.value = (e instanceof Error ? e.message : String(e)) || 'Failed to load itemwise break-even data'
  } finally {
    itemwiseBeLoading.value = false
  }
}

// Watch tab changes to lazy-load itemwise BE
watch(activeTab, (tab) => {
  if (tab === 'itemwise-be') {
    loadItemwiseBe()
  }
})


</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <IntelligenceDashboardShell
      :title="dashboardTitle(route.name)"
      :unit="inventoryData?.company"
      :measure="`Stock value in ${baseCurrency ?? ''}`"
      :period="periodText"
      :updated-at="inventoryData?.generated_at"
      :loading="loading"
      :refreshing="refreshing"
      :error="error"
      :is-permission-error="isPermissionError"
      :has-data="hasData"
      :warming="warming"
      :not-implemented="notImplemented"
      :not-implemented-message="notImplementedMessage"
      subject="inventory data"
      permission-hint="Ask an administrator for inventory read access."
      :kpi-count="4"
      @retry="retry"
    >
      <template #actions>
        <IntelligenceDateFilter v-model="dateFilter" />
        <RefreshButton :loading="refreshing" @click="reload" />
      </template>

      <div class="flex min-w-0 flex-col gap-6 p-4 md:p-6">
        <div
          v-if="trainingStatus"
          class="flex items-center gap-2 rounded-lg border border-outline-gray-1 bg-card px-4 py-2 text-sm"
        >
          <StatusDot :severity="trainingSuccess ? 'low' : 'high'" :label="trainingSuccess ? 'Success' : 'Error'" />
          <span class="text-ink-gray-7">{{ trainingStatus }}</span>
        </div>

        <Tabs v-model="tabIndex" :tabs="tabDefs" />

          <!-- Stock overview -->
          <OverviewTemplate
            v-if="activeTab === 'overview'"
            :brief="overviewBrief"
            :as-of="inventoryData?.generated_at"
            :kpis="overviewStrip"
            :currency="baseCurrency"
            :chart-title="heroTitle"
            :chart-hint="`Stock value in ${baseCurrency ?? ''}, snapshot ${snapshotDate}. Bar spans 0 to 100% of total stock value`"
            :sources="SOURCES"
            :footnote="FOOTNOTE"
            :retrieved="retrievedDate"
            :exceptions="attentionItems"
            :empty="!overviewBrief"
          >
            <template #hero>
              <div v-if="(asNumber(stockOverview.out_of_stock_count) ?? 0) > 0" class="flex flex-wrap items-center gap-x-4 gap-y-2">
                <span v-if="oosDescription">{{ oosDescription }}</span>
                <Button size="sm" variant="subtle" @click="openDetail('Items with no projected stock', 'out_of_stock_items')">View items with no projected stock</Button>
              </div>
            </template>

            <template #empty>
              <OverviewEmptyState
                :icon="Layers"
                title="No stock on record yet"
                text="Stock levels, turns and ageing appear here once items have stock ledger entries."
                :steps="['Stock value', 'Turnover', 'Age of stock', 'Reorders']"
              />
            </template>

            <template #chart-actions>
              <Button size="sm" variant="ghost" @click="openDetail('Active SKUs', 'total_skus')">View all rows</Button>
            </template>

            <template #chart>
              <p class="text-sm text-ink-gray-7">{{ formatCount(heroInStockCount) }} items in stock, {{ money(asNumber(stockOverview.total_value)) }} in total. {{ heroLead }}</p>
              <div class="flex flex-col gap-2" role="list" aria-label="Stock value by item group">
                <div
                  v-for="(group, idx) in capRows('hero', heroGroups, 5)"
                  :key="idx"
                  class="flex items-center gap-3"
                  role="listitem"
                >
                  <div class="w-44 shrink-0 text-right">
                    <p class="break-words text-sm font-medium text-ink-gray-8">{{ tidyName(group.item_group) }}</p>
                    <p class="text-sm text-ink-gray-7">{{ itemsLabel(group.item_count) }} · {{ formatCount(group.total_qty as number) }} units</p>
                  </div>
                  <div
                    class="h-7 min-w-0 flex-1 overflow-hidden rounded bg-surface-gray-2"
                    role="img"
                    :aria-label="`${String(group.item_group)}: ${money(group.stock_value as number)}`"
                  >
                    <div
                      v-if="heroSharePct(group.stock_value as number) != null"
                      class="h-full rounded bg-accent"
                      :style="{ width: `${Math.min(100, heroSharePct(group.stock_value as number) as number)}%` }"
                    ></div>
                  </div>
                  <div class="w-28 shrink-0 text-right">
                    <p class="tnum text-sm font-semibold text-ink-gray-9">{{ money(group.stock_value as number) }}</p>
                    <p class="tnum text-sm text-ink-gray-7">{{ formatPercent(heroSharePct(group.stock_value as number)) }}</p>
                  </div>
                </div>
                <p v-if="!heroGroups.length" class="py-4 text-center text-sm text-ink-gray-7">No in-stock items</p>
              </div>
              <ShowAllRow v-model="expanded.hero" :total="heroGroups.length" :limit="5" class="-mx-4 -mb-4 md:-mx-6 md:-mb-6" />
            </template>
          </OverviewTemplate>

          <!-- Warehouses & Transfers -->
          <div v-if="activeTab === 'warehouses'">
            <InsightBanner class="mb-6" :brief="tabBriefs.warehouses" />
            <StatStrip class="mb-6" :items="warehouseStrip" :currency="baseCurrency" />
            <AttentionList class="mb-6" v-if="briefActionItems(tabBriefs.warehouses).length" :items="briefActionItems(tabBriefs.warehouses)" title="Next steps" :level="2" />
          <div>
            <div class="flex flex-col gap-6">
              <!-- Transfer Recommendations -->
              <section class="order-2 min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="Transfer recommendations" :level="2"
                               :hint="`Suggested transfers to balance inventory, snapshot ${snapshotDate}`" />
                <div v-if="(transferRecommendations as unknown[]).length > 0" class="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                  <div
                    v-for="(rec, idx) in (transferRecommendations as unknown[]).slice(0, 8)"
                    :key="idx"
                    class="rounded-lg border border-outline-gray-1 bg-surface-gray-1 p-4 transition-shadow motion-reduce:transition-none"
                  >
                    <div class="flex items-center justify-between mb-2">
                      <span class="font-medium text-ink-gray-9 truncate max-w-[200px]"
                            :title="(rec as Record<string, unknown>).item_name as string">
                        {{ (rec as Record<string, unknown>).item_code }}
                      </span>
                      <StatusDot :severity="prioritySeverity((rec as Record<string, unknown>).priority as string)"
                                 :label="String((rec as Record<string, unknown>).priority ?? '')" />
                    </div>
                    <div class="flex items-center gap-2 text-sm text-ink-gray-7">
                      <span class="truncate max-w-[100px]"
                            :title="(rec as Record<string, unknown>).from_warehouse as string">
                        {{ (rec as Record<string, unknown>).from_warehouse }}
                      </span>
                      <ArrowRight class="w-4 h-4 text-ink-gray-5 flex-shrink-0" aria-hidden="true" />
                      <span class="truncate max-w-[100px]"
                            :title="(rec as Record<string, unknown>).to_warehouse as string">
                        {{ (rec as Record<string, unknown>).to_warehouse }}
                      </span>
                    </div>
                    <div class="mt-2 flex justify-between items-center">
                      <span class="text-sm text-ink-gray-7">{{ (rec as Record<string, unknown>).reason }}</span>
                      <span class="text-sm font-bold text-ink-gray-9">{{ formatCount((rec as Record<string, unknown>).recommended_qty as number) }} units</span>
                    </div>
                  </div>
                </div>
                <div v-else class="mt-4 text-center py-8 bg-surface-gray-1 rounded-lg border border-outline-gray-1">
                  <ArrowRightLeft class="w-8 h-8 mx-auto text-ink-gray-5" aria-hidden="true" />
                  <p class="mt-2 text-ink-gray-7">No transfer recommendations</p>
                  <p class="text-sm text-ink-gray-7">No transfer is recommended for the snapshot of {{ snapshotDate }}</p>
                </div>
              </section>
              <!-- Warehouse Stock -->
              <section class="order-1 min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="Stock by warehouse" :hint="`Snapshot ${snapshotDate}, ${baseCurrency ?? ''}. Bar spans 0 to 100% of total stock value`" :level="2" />
                <div class="mt-4 overflow-hidden">
                  <List aria-label="Stock by warehouse" class="list-row-px-4 text-sm" :columns="['minmax(0,1.6fr)', 'minmax(0,0.7fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1.1fr)', '11rem']">
                    <ListHeader class="bg-surface-gray-1">
                      <ListHeaderCell class="text-ink-gray-7">Warehouse</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Items</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">On hand, units</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Reserved, units</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">On order, units</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Stock value</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Share of stock value, %</ListHeaderCell>
                    </ListHeader>
                    <ListRows :items="capRows('warehouses', warehouseAnalysis.by_warehouse as unknown[])" :row-key="(_, i) => i" v-slot="{ item: wh }">
                      <ListRow class="py-2" @click="openWarehouse(wh)">
                        <ListCell class="font-medium text-ink-gray-9"><span class="truncate">{{ (wh as Record<string, unknown>).warehouse }}</span></ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount((wh as Record<string, unknown>).item_count as number) }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount(Number((wh as Record<string, unknown>).total_qty)) }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount(Number((wh as Record<string, unknown>).reserved_qty)) }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount(Number((wh as Record<string, unknown>).ordered_qty)) }}</ListCell>
                        <ListCell class="tnum justify-end font-bold text-ink-gray-9">{{ money((wh as Record<string, unknown>).stock_value as number) }}</ListCell>
                        <ListCell class="justify-end">
                          <div class="flex items-center justify-end gap-2">
                            <div class="w-24 bg-surface-gray-2 h-2">
                              <div class="bg-accent h-2"
                                   :style="{ width: `${(wh as Record<string, unknown>).pct_of_total}%` }"
                                   role="img"
                                   :aria-label="`${formatPercent((wh as Record<string, unknown>).pct_of_total as number)} of total`"></div>
                            </div>
                            <span class="tnum text-sm text-ink-gray-7">{{ formatPercent((wh as Record<string, unknown>).pct_of_total as number) }}</span>
                          </div>
                        </ListCell>
                      </ListRow>
                    </ListRows>
                  </List>
                  <ShowAllRow v-model="expanded.warehouses" :total="(warehouseAnalysis.by_warehouse as unknown[] | undefined)?.length ?? 0" />
                </div>

              </section>

            </div>

            <!-- Multi-Warehouse Items -->
            <section class="mt-6 min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Items held in more than one warehouse" :hint="`Snapshot ${snapshotDate}, 10 items with the most warehouses`" :level="2" />
              <div class="mt-4 overflow-hidden">
                <List aria-label="Items held in more than one warehouse" class="list-row-px-4 text-sm" :columns="['minmax(0,1fr)', 'minmax(0,1.4fr)', 'minmax(0,0.8fr)', 'minmax(0,0.8fr)', 'minmax(0,2.4fr)']">
                  <ListHeader class="bg-surface-gray-1">
                    <ListHeaderCell class="text-ink-gray-7">Item code</ListHeaderCell>
                    <ListHeaderCell class="text-ink-gray-7">Item name</ListHeaderCell>
                    <ListHeaderCell class="justify-end text-ink-gray-7">Warehouses</ListHeaderCell>
                    <ListHeaderCell class="justify-end text-ink-gray-7">Total, units</ListHeaderCell>
                    <ListHeaderCell class="text-ink-gray-7">Distribution</ListHeaderCell>
                  </ListHeader>
                  <ListRows :items="(warehouseAnalysis.multi_warehouse_items as unknown[])?.slice(0, 10) ?? []" :row-key="(_, i) => i" v-slot="{ item }">
                    <ListRow class="py-2">
                      <ListCell class="font-medium text-ink-gray-9"><span class="truncate">{{ (item as Record<string, unknown>).item_code }}</span></ListCell>
                      <ListCell class="text-ink-gray-7"><span class="truncate">{{ (item as Record<string, unknown>).item_name }}</span></ListCell>
                      <ListCell class="tnum justify-end text-ink-gray-7">
                        {{ formatCount((item as Record<string, unknown>).warehouse_count as number) }}
                      </ListCell>
                      <ListCell class="tnum justify-end font-bold text-ink-gray-9">{{ formatCount((item as Record<string, unknown>).total_qty as number) }}</ListCell>
                      <ListCell class="text-sm text-ink-gray-7"
                                :title="((item as Record<string, unknown>).distribution as string) || undefined">
                        <span class="truncate">{{ (item as Record<string, unknown>).distribution || NO_VALUE }}</span>
                      </ListCell>
                    </ListRow>
                  </ListRows>
                </List>
              </div>
            </section>
          </div>

          </div>

          <!-- Turnover Tab -->
          <div v-if="activeTab === 'turnover'">
            <InsightBanner class="mb-6" :brief="tabBriefs.turnover" />
            <StatStrip class="mb-6" :items="turnoverStrip" :currency="baseCurrency" />
            <AttentionList class="mb-6" v-if="briefActionItems(tabBriefs.turnover).length" :items="briefActionItems(tabBriefs.turnover)" title="Next steps" :level="2" />

            <div v-if="stockValueConfig || turnsConfig" class="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
              <section v-if="stockValueConfig" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader title="Stock value by month" :hint="`Month-end value in ${baseCurrency ?? ''}, actual in front of the same month a year earlier where the ledger reaches back`" :level="2" class="mb-3" />
                <div>
                  <IntelligenceChart class="h-60" :config="stockValueConfig" :value-format="(v) => money(v)" />
                </div>
              </section>
              <section v-if="turnsConfig" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader title="Stock turns by month" hint="Month COGS ÷ average of opening and closing stock value, annualised. The running month is left out; the strip above uses a daily average over the whole window" :level="2" class="mb-3" />
                <div>
                  <IntelligenceChart class="h-60" :config="turnsConfig" :value-format="(v) => `${formatCount(v, { decimals: 1 })}×`" />
                </div>
              </section>
            </div>

            <!-- Turnover by Product Group -->
            <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Stock turns by item group" :hint="`Sales and COGS over the last ${windowText}, stock value at period end, ${baseCurrency ?? ''}`" :level="2" />
            <div class="mt-4 overflow-x-auto">
              <List aria-label="Stock turns by item group" class="list-row-px-4 min-w-[860px] text-sm" :columns="['minmax(0,2fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,0.9fr)', 'minmax(0,1.4fr)', 'minmax(0,1.1fr)']">
                <ListHeader class="bg-surface-gray-1">
                  <ListHeaderCell class="text-ink-gray-7">Item group</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-ink-gray-7">Sales</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-ink-gray-7">COGS</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-ink-gray-7">Stock value</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-ink-gray-7">Stock turns, ×</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-ink-gray-7">Days of sales in stock</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-ink-gray-7">Gross margin, %</ListHeaderCell>
                </ListHeader>
                <ListRows :items="capRows('turnover', turnoverRows)" row-key="group" v-slot="{ item: row }">
                  <ListRow class="py-2">
                    <ListCell class="font-medium text-ink-gray-9"><span class="truncate" :title="row.group">{{ row.group }}</span></ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ money(row.sales) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ money(row.cogs) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ money(row.stock) }}</ListCell>
                    <ListCell class="tnum justify-end font-bold text-ink-gray-9">{{ suffixed(row.itr, '×') }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ fmtDays(row.dsi) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ suffixed(row.gm, '%') }}</ListCell>
                  </ListRow>
                </ListRows>
                <ListRow class="bg-surface-gray-1 py-2 font-semibold text-ink-gray-9">
                  <ListCell>{{ turnoverTotal.group }}</ListCell>
                  <ListCell class="tnum justify-end">{{ money(turnoverTotal.sales) }}</ListCell>
                  <ListCell class="tnum justify-end">{{ money(turnoverTotal.cogs) }}</ListCell>
                  <ListCell class="tnum justify-end">{{ money(turnoverTotal.stock) }}</ListCell>
                  <ListCell class="tnum justify-end">{{ suffixed(turnoverTotal.itr, '×') }}</ListCell>
                  <ListCell class="tnum justify-end">{{ fmtDays(turnoverTotal.dsi) }}</ListCell>
                  <ListCell class="tnum justify-end">{{ suffixed(turnoverTotal.gm, '%') }}</ListCell>
                </ListRow>
              </List>
              <ShowAllRow v-model="expanded.turnover" :total="turnoverRows.length" />
            </div>
            </section>

            <div class="mt-6 grid grid-cols-1 gap-6">
              <!-- Fast Moving -->
              <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="Fast moving items" :hint="`Last ${windowText}, ${baseCurrency ?? ''}`" :level="2" />
                <div class="mt-4 overflow-x-auto">
                  <List aria-label="Fast moving items" class="list-row-px-4 min-w-[420px] text-sm" :columns="['minmax(0,1.6fr)', 'minmax(0,0.8fr)', 'minmax(0,1fr)', 'minmax(0,0.9fr)']">
                    <ListHeader class="bg-surface-gray-1">
                      <ListHeaderCell class="text-ink-gray-7">Item</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Sold, units</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Sales value</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Stock now, units</ListHeaderCell>
                    </ListHeader>
                    <ListRows :items="(turnoverAnalysis.fast_moving ?? []) as Record<string, unknown>[]" :row-key="(_, i) => i" v-slot="{ item }">
                      <ListRow class="py-2">
                        <ListCell>
                          <div class="min-w-0">
                            <p class="font-medium text-ink-gray-9">{{ item.item_code }}</p>
                            <p class="truncate text-sm text-ink-gray-7">{{ item.item_name }}</p>
                          </div>
                        </ListCell>
                        <ListCell class="tnum justify-end font-bold text-ink-gray-9">{{ formatCount(item.qty_sold as number) }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ money(item.sales_value as number) }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount(item.current_stock as number) }}</ListCell>
                      </ListRow>
                    </ListRows>
                  </List>
                </div>
              </section>

              <!-- Slow Moving -->
              <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="Slow moving items" :hint="`Last ${windowText}, ${baseCurrency ?? ''}`" :level="2" />
                <div class="mt-4 overflow-x-auto">
                  <List aria-label="Slow moving items" class="list-row-px-4 min-w-[420px] text-sm" :columns="['minmax(0,1.6fr)', 'minmax(0,0.8fr)', 'minmax(0,1fr)', 'minmax(0,1fr)']">
                    <ListHeader class="bg-surface-gray-1">
                      <ListHeaderCell class="text-ink-gray-7">Item</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">On hand, units</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Valuation rate per unit</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Stock value</ListHeaderCell>
                    </ListHeader>
                    <ListRows :items="(turnoverAnalysis.slow_moving ?? []) as Record<string, unknown>[]" :row-key="(_, i) => i" v-slot="{ item }">
                      <ListRow class="py-2">
                        <ListCell>
                          <div class="min-w-0">
                            <p class="font-medium text-ink-gray-9">{{ item.item_code }}</p>
                            <p class="truncate text-sm text-ink-gray-7">{{ item.item_name }}</p>
                          </div>
                        </ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount(item.current_stock as number) }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ money(item.valuation_rate as number) }}</ListCell>
                        <ListCell class="tnum justify-end font-bold text-ink-gray-9">{{ money(item.stock_value as number) }}</ListCell>
                      </ListRow>
                    </ListRows>
                  </List>
                </div>
              </section>
            </div>
          </div>

          <!-- ABC/XYZ Tab -->
          <div v-if="activeTab === 'abc-xyz'" class="flex min-w-0 flex-col gap-6">
            <InsightBanner :brief="tabBriefs['abc-xyz']" />
            <AttentionList v-if="briefActionItems(tabBriefs['abc-xyz']).length" :items="briefActionItems(tabBriefs['abc-xyz'])" title="Next steps" :level="2" />
            <div v-if="abcXyz" class="flex min-w-0 flex-col gap-6">
              <div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
                <!-- ABC/XYZ Matrix -->
                <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                  <SectionHeader variant="caption" title="ABC/XYZ classification matrix" :level="2"
                                 :hint="`${formatCount(abcXyz.total_items as number)} items, classified ${formatDate(abcXyz.classification_date as string)}. Sales value and stock value in ${baseCurrency ?? ''}; darker cells hold more sales`" />
                  <div class="mt-4 grid grid-cols-[auto_repeat(3,minmax(0,1fr))] gap-px overflow-hidden rounded-lg border border-outline-gray-1 bg-surface-gray-3 text-sm">
                    <div class="bg-surface-gray-1 px-3 py-2" />
                    <div v-for="h in ['X: stable demand', 'Y: variable demand', 'Z: irregular demand']" :key="h" class="bg-surface-gray-1 px-3 py-2 text-sm font-medium text-ink-gray-7">{{ h }}</div>
                    <template v-for="r in abcGrid" :key="r.abc">
                      <div class="bg-surface-gray-1 px-3 py-2 text-sm font-medium text-ink-gray-7">{{ r.abc }}</div>
                      <div v-for="c in r.cells" :key="c.cls" class="bg-card px-3 py-2" :style="{ backgroundColor: abcCellFill(c.row?.total_value) }">
                        <p class="font-semibold text-ink-gray-9">{{ c.cls }}</p>
                        <p class="text-ink-gray-7">{{ itemsLabel(c.row?.item_count) }}</p>
                        <p class="tnum text-ink-gray-8">{{ money(c.row?.total_value as number) }} sales</p>
                        <p class="tnum text-sm text-ink-gray-7">{{ money(c.row?.stock_value as number) }} stock</p>
                      </div>
                    </template>
                  </div>
                </section>

                <!-- Pareto and strategy guide -->
                <div class="flex min-w-0 flex-col gap-6">
                  <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                    <SectionHeader :title="paretoTitle" hint="Share of sales value by class, %. The line is the cumulative share and ends at 100%" :level="2" class="mb-3" />
                    <div>
                      <IntelligenceChart v-if="abcPareto.length" class="h-48" :config="paretoConfig" :value-format="(v) => formatPercent(v)" />
                      <!-- Share of items is carried by the numbered annotations under the chart. -->
                    </div>
                  </section>

                  <!-- Strategy legend, collapsed: reference text, not a finding -->
                  <details class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                    <summary class="cursor-pointer text-sm font-medium text-ink-gray-8">Strategy guide by class</summary>
                    <div class="mt-3 grid grid-cols-1 gap-2 text-sm text-ink-gray-7 sm:grid-cols-3">
                      <div><span class="font-semibold text-ink-gray-8">AX:</span> JIT inventory, tight control</div>
                      <div><span class="font-semibold text-ink-gray-8">AY:</span> Safety stock, close monitoring</div>
                      <div><span class="font-semibold text-ink-gray-8">AZ:</span> Make-to-order preferred</div>
                      <div><span class="font-semibold text-ink-gray-8">BX:</span> Moderate stock levels</div>
                      <div><span class="font-semibold text-ink-gray-8">BY:</span> Regular review cycles</div>
                      <div><span class="font-semibold text-ink-gray-8">BZ:</span> Buffer safety stock</div>
                      <div><span class="font-semibold text-ink-gray-8">CX:</span> Simple reorder rules</div>
                      <div><span class="font-semibold text-ink-gray-8">CY:</span> Periodic review</div>
                      <div><span class="font-semibold text-ink-gray-8">CZ:</span> Consider discontinuing</div>
                    </div>
                  </details>
                </div>
              </div>

              <!-- Top items with strategy -->
              <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="Top items with strategy recommendations" :hint="`Top ${formatCount(Math.min(20, (abcXyz.top_items as unknown[] | undefined)?.length ?? 0))} of ${formatCount(abcXyz.total_items as number)} items`" :level="2" />
                <div class="mt-4 overflow-x-auto">
                  <List aria-label="Top items with strategy recommendations" class="list-row-px-3 min-w-[760px] text-sm" :columns="['minmax(0,1.9fr)', '5rem', 'minmax(0,1fr)', 'minmax(0,0.9fr)', 'minmax(0,0.7fr)', 'minmax(0,2fr)']">
                    <ListHeader class="bg-surface-gray-1">
                      <ListHeaderCell class="text-ink-gray-7">Item</ListHeaderCell>
                      <ListHeaderCell class="justify-center text-ink-gray-7">Class</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Sales value</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Demand variation</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Stock</ListHeaderCell>
                      <ListHeaderCell class="text-ink-gray-7">Strategy</ListHeaderCell>
                    </ListHeader>
                    <ListRows :items="capRows('abc', (abcXyz.top_items as unknown[] | undefined)?.slice(0, 20))" :row-key="(_, i) => i" v-slot="{ item }">
                      <ListRow class="py-2">
                        <ListCell>
                          <div class="min-w-0">
                            <div class="truncate font-medium text-ink-gray-9"
                                 :title="(item as Record<string, unknown>).item_name as string">
                              {{ (item as Record<string, unknown>).item_code }}
                            </div>
                            <div class="truncate text-sm text-ink-gray-7"
                                 :title="(item as Record<string, unknown>).item_name as string">
                              {{ (item as Record<string, unknown>).item_name }}
                            </div>
                          </div>
                        </ListCell>
                        <ListCell class="justify-center font-medium text-ink-gray-9">
                          {{ (item as Record<string, unknown>).abc_class }}{{ (item as Record<string, unknown>).xyz_class }}
                        </ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ money((item as Record<string, unknown>).total_value as number) }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ itemCv((item as Record<string, unknown>).cv) }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount((item as Record<string, unknown>).stock_qty as number) }}</ListCell>
                        <ListCell class="text-ink-gray-7"><span class="whitespace-normal break-words">{{ (item as Record<string, unknown>).strategy || NO_VALUE }}</span></ListCell>
                      </ListRow>
                    </ListRows>
                  </List>
                  <ShowAllRow v-model="expanded.abc" :total="Math.min(20, (abcXyz.top_items as unknown[] | undefined)?.length ?? 0)" />
                </div>
              </section>
            </div>
            <div v-else class="py-12 text-center">
              <Layers class="mx-auto h-12 w-12 text-ink-gray-5" aria-hidden="true" />
              <p class="mt-4 text-ink-gray-7">ABC/XYZ classification not available</p>
              <p class="mb-4 text-sm text-ink-gray-7">Run ABC/XYZ analysis to see classification data</p>
              <Button variant="solid" :loading="isTrainingAbcXyz" @click="trainAbcXyz">
                {{ isTrainingAbcXyz ? 'Running analysis...' : 'Run ABC/XYZ classification' }}
              </Button>
            </div>
          </div>

          <!-- Itemwise BE Tab -->
          <div v-if="activeTab === 'itemwise-be'">
            <InsightBanner class="mb-6" :brief="itemwiseBeBrief" />
            <AttentionList class="mb-6" v-if="briefActionItems(itemwiseBeBrief).length" :items="briefActionItems(itemwiseBeBrief)" title="Next steps" :level="2" />
            <div v-if="itemwiseBeLoading" class="flex items-center justify-center py-12">
              <Spinner class="w-8 h-8" />
            </div>
            <div v-else-if="itemwiseBeError" class="text-center py-12 text-ink-gray-7">{{ itemwiseBeError }}</div>
            <div v-else-if="itemwiseHasCoverage" class="min-w-0 overflow-x-auto rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <p class="mb-3 text-sm text-ink-gray-7">
                Break-even is computed per quarter and ignores the date filter. In the coverage bar the fill is actual units and the tick is the break-even quantity.
              </p>
              <List aria-label="Itemwise break-even by item" class="list-row-px-4 min-w-[960px] text-sm" :columns="['minmax(0,1.6fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,0.8fr)', 'minmax(0,0.8fr)', 'minmax(0,1.5fr)', '5rem']">
                <ListHeader class="bg-surface-gray-1">
                  <ListHeaderCell class="text-ink-gray-7">Item</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-ink-gray-7">Selling price per unit</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-ink-gray-7">Variable cost per unit</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-ink-gray-7">Contribution margin per unit</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-ink-gray-7">Break-even, units</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-ink-gray-7">Actual, units</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-ink-gray-7">Actual as % of break-even</ListHeaderCell>
                  <ListHeaderCell class="justify-center text-ink-gray-7">Status</ListHeaderCell>
                </ListHeader>
                <ListRows :items="capRows('itemwise', itemwiseItems, 20)" row-key="item_code" v-slot="{ item }">
                  <ListRow class="py-3">
                    <ListCell>
                      <div class="min-w-0 text-sm font-medium text-ink-gray-9">
                        <div class="truncate">{{ (item as Record<string, unknown>).item_code }}</div>
                        <div class="truncate text-sm font-normal text-ink-gray-7">{{ (item as Record<string, unknown>).item_name }}</div>
                      </div>
                    </ListCell>
                    <ListCell class="tnum justify-end text-sm text-ink-gray-7">{{ money((item as Record<string, unknown>).selling_price as number) }}</ListCell>
                    <ListCell class="tnum justify-end text-sm text-ink-gray-7">{{ money((item as Record<string, unknown>).variable_cost as number) }}</ListCell>
                    <ListCell class="tnum justify-end text-sm font-medium text-ink-gray-9">{{ money((item as Record<string, unknown>).contribution_margin as number) }}</ListCell>
                    <ListCell class="tnum justify-end text-sm text-ink-gray-7">{{ formatCount(asNumber((item as Record<string, unknown>).be_qty)) }}</ListCell>
                    <ListCell class="tnum justify-end text-sm text-ink-gray-7">{{ formatCount(asNumber((item as Record<string, unknown>).actual_qty)) }}</ListCell>
                    <ListCell class="justify-end">
                      <div class="flex items-center justify-end gap-2">
                        <div v-if="bulletBar(item)" class="relative h-2 w-24 bg-surface-gray-2" role="img"
                             :aria-label="`Actual ${formatCount(asNumber((item as Record<string, unknown>).actual_qty))} units against break-even ${formatCount(asNumber((item as Record<string, unknown>).be_qty))} units`">
                          <div class="h-full bg-accent" :style="{ width: `${bulletBar(item)?.bar}%` }"></div>
                          <div class="absolute top-[-2px] h-3 w-px bg-ink-gray-9" :style="{ left: `${bulletBar(item)?.mark}%` }"></div>
                        </div>
                        <span class="tnum text-sm font-medium text-ink-gray-9">{{ formatPercent(coveragePct(item)) }}</span>
                      </div>
                    </ListCell>
                    <ListCell class="justify-center">
                      <StatusDot v-if="ragSeverity((item as Record<string, unknown>).rag as string) !== 'none'"
                                 :severity="ragSeverity((item as Record<string, unknown>).rag as string)"
                                 :label="ragLabel((item as Record<string, unknown>).rag)" />
                      <template v-else>{{ NO_VALUE }}</template>
                    </ListCell>
                  </ListRow>
                </ListRows>
              </List>
              <ShowAllRow v-model="expanded.itemwise" :total="itemwiseItems.length" :limit="20" />
            </div>
            <div v-else class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 text-sm text-ink-gray-7 md:p-6">
              <p>{{ itemwiseItems.length ? `Break-even is not configured for any of the ${fmtInt(itemwiseItems.length)} items.` : 'No item break-even data available.' }}</p>
              <p class="mt-1">Set fixed cost centres in Nakhoda Intelligence Settings to compute break-even quantities.</p>
            </div>
          </div>

          <!-- Aging (FIFO) Tab -->
          <div v-if="activeTab === 'aging'">
            <InsightBanner class="mb-6" :brief="tabBriefs.aging" />
            <StatStrip v-if="hasAgingData" class="mb-6" :items="agingStrip" :currency="baseCurrency" />
            <AttentionList class="mb-6" v-if="briefActionItems(tabBriefs.aging).length" :items="briefActionItems(tabBriefs.aging)" title="Next steps" :level="2" />
            <div class="grid grid-cols-1 gap-6">
              <!-- Age Buckets Visual -->
              <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader :title="agingTitle" :hint="agingHint" :level="2" />
                <div class="mt-4 flex h-52 gap-px" role="img" :aria-label="agingAria">
                  <div
                    v-for="col in agingColumns"
                    :key="col.name"
                    class="flex h-full min-w-0 flex-col justify-end"
                    :style="{ flexGrow: col.width, flexBasis: 0 }"
                  >
                    <span class="tnum mb-1 truncate text-center text-sm text-ink-gray-8" :title="money(col.value)">{{ money(col.value) }}</span>
                    <div :class="['w-full', severityFill(col.severity)]" :style="{ height: `${col.heightPct}%`, clipPath: col.open ? OPEN_END_CLIP : undefined }"></div>
                  </div>
                </div>
                <div class="mt-1 flex gap-px">
                  <div
                    v-for="col in agingColumns"
                    :key="col.name"
                    class="min-w-0 text-center text-sm text-ink-gray-7"
                    :style="{ flexGrow: col.width, flexBasis: 0 }"
                    :title="`${col.name}, ${itemsLabel(col.count)}`"
                  >
                    <div class="break-words font-medium">{{ col.open ? '365+, open ended' : col.name.replace(' days', '') }}</div>
                    <div class="tnum">{{ itemsLabel(col.count) }}</div>
                  </div>
                </div>
                <table class="sr-only">
                  <caption>{{ agingTitle }}</caption>
                  <thead><tr><th scope="col">Age class</th><th scope="col">Stock value</th><th scope="col">Items</th></tr></thead>
                  <tbody>
                    <tr v-for="col in agingColumns" :key="col.name">
                      <th scope="row">{{ col.name }}</th>
                      <td>{{ money(col.value) }}</td>
                      <td>{{ itemsLabel(col.count) }}</td>
                    </tr>
                  </tbody>
                </table>

              </section>

              <!-- Aging by Product Group -->
              <details class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <summary class="cursor-pointer text-sm font-medium text-ink-gray-9">More detail: average age by item group</summary>
                <SectionHeader class="mt-4" variant="caption" title="Average age of stock by item group" hint="Red beyond 180 days, a default of this dashboard" :level="3" />
                <div v-if="(agingAnalysis.by_product_group as unknown[] | undefined)?.length" class="mt-4 overflow-hidden">
                  <List aria-label="Average age of stock by item group" class="list-row-px-4 text-sm" :columns="['minmax(0,1.4fr)', 'minmax(0,0.7fr)', 'minmax(0,1fr)', 'minmax(0,1fr)']">
                    <ListHeader class="bg-surface-gray-1">
                      <ListHeaderCell class="text-ink-gray-7">Item group</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Items</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Stock value</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Average age, days (red beyond 180)</ListHeaderCell>
                    </ListHeader>
                    <ListRows :items="capRows('agingGroups', agingAnalysis.by_product_group as unknown[])" :row-key="(_, i) => i" v-slot="{ item: group }">
                      <ListRow class="py-2">
                        <ListCell class="font-medium text-ink-gray-9"><span class="truncate">{{ tidyName((group as Record<string, unknown>).item_group) }}</span></ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount((group as Record<string, unknown>).item_count as number) }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ money((group as Record<string, unknown>).total_value as number) }}</ListCell>
                        <ListCell class="tnum justify-end">
                          <span :class="['font-medium', ageInk((group as Record<string, unknown>).avg_age_days)]" title="Red beyond 180 days, a default of this dashboard">
                            {{ fmtDays((group as Record<string, unknown>).avg_age_days as number) }}
                          </span>
                        </ListCell>
                      </ListRow>
                    </ListRows>
                  </List>
                  <ShowAllRow v-model="expanded.agingGroups" :total="(agingAnalysis.by_product_group as unknown[] | undefined)?.length ?? 0" />
                </div>
                <p v-else class="mt-4 text-sm text-ink-gray-7">No item groups to show: no items with positive stock were aged in this snapshot.</p>
              </details>
            </div>

            <!-- Oldest Items -->
            <section class="mt-6 min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Oldest stock items" :level="2" />
              <div class="mt-4 overflow-x-auto">
                <List aria-label="Oldest stock items" class="list-row-px-4 min-w-[860px] text-sm" :columns="['minmax(0,1fr)', 'minmax(0,1.8fr)', 'minmax(0,1.5fr)', 'minmax(0,0.7fr)', 'minmax(0,1fr)', 'minmax(0,1.1fr)', 'minmax(0,1.2fr)']">
                  <ListHeader class="bg-surface-gray-1">
                    <ListHeaderCell class="text-ink-gray-7">Item code</ListHeaderCell>
                    <ListHeaderCell class="text-ink-gray-7">Item name</ListHeaderCell>
                    <ListHeaderCell class="text-ink-gray-7">Item group</ListHeaderCell>
                    <ListHeaderCell class="justify-end text-ink-gray-7">Qty, units</ListHeaderCell>
                    <ListHeaderCell class="justify-end text-ink-gray-7">Stock value</ListHeaderCell>
                    <ListHeaderCell class="justify-end text-ink-gray-7">Average age, days</ListHeaderCell>
                    <ListHeaderCell class="justify-end text-ink-gray-7">Days left before 365+</ListHeaderCell>
                  </ListHeader>
                  <ListRows :items="agingAnalysis.oldest_items as unknown[]" :row-key="(_, i) => i" v-slot="{ item }">
                    <ListRow class="py-2">
                      <ListCell class="font-medium text-ink-gray-9"><span class="truncate">{{ (item as Record<string, unknown>).item_code }}</span></ListCell>
                      <ListCell class="text-ink-gray-7"><span class="truncate">{{ (item as Record<string, unknown>).item_name }}</span></ListCell>
                      <ListCell class="text-ink-gray-7"><span class="truncate">{{ tidyName((item as Record<string, unknown>).item_group) }}</span></ListCell>
                      <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount((item as Record<string, unknown>).total_qty as number) }}</ListCell>
                      <ListCell class="tnum justify-end text-ink-gray-7">{{ money((item as Record<string, unknown>).total_value as number) }}</ListCell>
                      <ListCell class="tnum justify-end font-medium text-ink-gray-9">
                        {{ fmtDays(asNumber((item as Record<string, unknown>).avg_age_days)) }}
                      </ListCell>
                      <ListCell class="tnum justify-end text-ink-gray-7">
                        {{ fmtDays(Math.max(0, 365 - Number((item as Record<string, unknown>).avg_age_days))) }}
                      </ListCell>
                    </ListRow>
                  </ListRows>
                </List>
              </div>
            </section>
          </div>

          <!-- Procurement Tab -->
          <div v-if="activeTab === 'procurement'">
            <InsightBanner class="mb-6" :brief="tabBriefs.procurement" />
            <StatStrip class="mb-6" :items="procurementStrip" :currency="baseCurrency" />
            <AttentionList class="mb-6" v-if="briefActionItems(tabBriefs.procurement).length" :items="briefActionItems(tabBriefs.procurement)" title="Next steps" :level="2" />
            <div>
              <!-- Reorder Needed -->
              <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" :title="reorderTotal != null ? `Items needing reorder (${formatCount(reorderTotal)})` : 'Items needing reorder'" :level="2">
                  <template #actions>
                    <Button size="sm" variant="subtle" @click="openDetail('Items needing reorder', 'reorder_items')">View all</Button>
                  </template>
                </SectionHeader>
                <div class="mt-4 overflow-hidden">
                  <List aria-label="Items needing reorder" class="list-row-px-4 text-sm" :columns="['minmax(0,1.4fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)']">
                    <ListHeader class="bg-surface-gray-1">
                      <ListHeaderCell class="text-ink-gray-7">Item</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Stock</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Reorder level, units</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Demand, units per day</ListHeaderCell>
                    </ListHeader>
                    <ListRows :items="capRows('reorder', reorderRows)" :row-key="(_, i) => i" v-slot="{ item }">
                      <ListRow class="py-2">
                        <ListCell>
                          <div class="min-w-0">
                            <p class="truncate font-medium text-ink-gray-9">{{ (item as Record<string, unknown>).item_code }}</p>
                            <p v-if="(item as Record<string, unknown>).item_name" class="truncate text-sm text-ink-gray-7">{{ (item as Record<string, unknown>).item_name }}</p>
                          </div>
                        </ListCell>
                        <ListCell class="tnum justify-end font-medium text-ink-gray-9">
                          {{ formatCount((item as Record<string, unknown>).current_stock as number) }}
                        </ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount((item as Record<string, unknown>).reorder_level as number) }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount(asNumber(item.avg_daily_demand), { decimals: 1 }) }}</ListCell>
                      </ListRow>
                    </ListRows>
                  </List>
                  <ShowAllRow v-model="expanded.reorder" :total="reorderRows.length" />
                </div>
                <p v-if="reorderTotal !== undefined && reorderRows.length < reorderTotal" class="mt-2 text-sm text-ink-gray-7">
                  Showing {{ reorderRows.length }} of {{ formatCount(reorderTotal) }} items needing reorder
                </p>
              </section>
            </div>

            <!-- Pending orders live on the Procurement dashboard -->
            <p class="mt-6 text-sm text-ink-gray-7">
              {{ formatCount(pendingTotal) }} purchase orders are pending.
              <router-link :to="{ name: 'ProcurementIntelligence' }" class="font-medium text-ink-gray-9 underline">Open the Procurement dashboard</router-link>
              for the order list and supplier lead times.
            </p>

            <!-- Demand Planning Integration -->
            <section class="mt-6 min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Demand planning summary" :level="2">
                <template #actions>
                  <Button size="sm" variant="subtle" :loading="isTraining" @click="trainInventoryIntelligence">
                    {{ isTraining ? 'Retraining...' : 'Retrain forecast model' }}
                  </Button>
                </template>
              </SectionHeader>
              <p v-if="!demandPlanning" class="mt-4 text-sm text-ink-gray-7">Demand planning not available</p>
              <template v-else>
                <div v-if="demandAlerts.length" class="mt-4 overflow-hidden">
                  <List aria-label="Demand planning alerts" class="list-row-px-4 text-sm" :columns="['minmax(0,1.4fr)', 'minmax(0,0.8fr)', 'minmax(0,1.6fr)', 'minmax(0,0.9fr)', 'minmax(0,1fr)']">
                    <ListHeader class="bg-surface-gray-1">
                      <ListHeaderCell class="text-ink-gray-7">Item</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Stock</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Forecast, units per month</ListHeaderCell>
                      <ListHeaderCell class="justify-end text-ink-gray-7">Cover, months</ListHeaderCell>
                      <ListHeaderCell class="justify-center text-ink-gray-7">Status</ListHeaderCell>
                    </ListHeader>
                    <ListRows :items="capRows('demand', demandAlerts)" :row-key="(_, i) => i" v-slot="{ item: alert }">
                      <ListRow class="py-2">
                        <ListCell class="font-medium text-ink-gray-9">{{ alert.item_code }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount(asNumber(alert.current_stock)) }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount(asNumber(alert.monthly_forecast), { decimals: 1 }) }}</ListCell>
                        <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCount(asNumber(alert.months_cover), { decimals: 1 }) }}</ListCell>
                        <ListCell class="justify-center">
                          <StatusDot :severity="alert.status === 'reorder_now' ? 'high' : alert.status === 'monitor' ? 'medium' : 'none'"
                                     :label="String(alert.status ?? NO_VALUE).replace('_', ' ')" />
                        </ListCell>
                      </ListRow>
                    </ListRows>
                  </List>
                  <ShowAllRow v-model="expanded.demand" :total="demandAlerts.length" />
                </div>
                <p v-if="demandAlerts.length && (demandTotal == null || demandAlerts.length < demandTotal)" class="mt-2 text-sm text-ink-gray-7">
                  Showing {{ demandAlerts.length }}{{ demandTotal != null ? ` of ${formatCount(demandTotal)}` : '' }} items analyzed
                </p>
              </template>
            </section>
          </div>
          <p v-if="activeTab !== 'overview'" class="mt-8 text-sm text-ink-gray-7">
            Source: {{ SOURCES.join('; ') }}. {{ FOOTNOTE }} Retrieved {{ retrievedDate }}.
          </p>
      </div>
    </IntelligenceDashboardShell>

    <!-- AI Chat Button -->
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
