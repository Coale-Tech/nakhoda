<script setup lang="ts">
import IntelligenceChart from '../components/IntelligenceChart.vue'
defineOptions({ name: 'TaxIntelligence' })
import { Button, Tabs } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { ChevronDown } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useQueryIndex, useQueryParam } from '../composables/useQueryParam'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import { scoreSeverity, prioritySeverity, type Severity } from '../utils/status'
import { gstr3bDots as buildGstr3bDots, legalDeadline, legalSeverity, sortLegalRows } from './taxLogic'
import { asNumber, fmtDays, fmtInt, fmtPct, fmtSigned, formatCount, formatDate, formatMoney, formatMonth, formatPercent as sharedPercent, NO_VALUE } from '../utils/format'
import IntelligenceDateFilter from '../components/IntelligenceDateFilter.vue'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import SectionHeader from '../components/SectionHeader.vue'
import type { Brief } from '../components/TabBrief.vue'
import InsightBanner from '../components/InsightBanner.vue'
import RefreshButton from '../components/RefreshButton.vue'
import AttentionList, { type AttentionItem } from '../components/AttentionList.vue'
import StatusDot from '../components/StatusDot.vue'
import { dashboardTitle } from '../helpers/dashboards'
import StatStrip, { type StatItem } from '../components/StatStrip.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'
import OverviewEmptyState from '../components/OverviewEmptyState.vue'
import type { AxisChartConfig, ChartAnnotation } from '../utils/chartConfig'
import { useDrillDown } from '../composables/useDrillDown'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import { scenarioInks, themeColor } from '../utils/chartTheme'
import LaneTrack from '../components/LaneTrack.vue'
import WaterfallRows from '../components/WaterfallRows.vue'
import DateCalendar from '../components/DateCalendar.vue'
import {
  einvoiceStatus as rateEinvoice,
  EINVOICE_COVERAGE_TARGET,
  NOT_MEASURED,
  returnStatus,
  variancePct,
} from '../components/taxRiskStatus'

/**
 * One open action on the tax control board (`JKM Action`, surfaced by
 * `insights.ml.india_tax_intelligence.control.get_action_queue`).
 *
 * `exposure` is the rupee figure the finding put at stake, not a provision.
 * `area` carries the *finding code* (`tax.missing_irn`), not a display name --
 * the same string the detector emits, which is why the matrix maps codes to
 * areas rather than comparing labels.
 */
interface QueueRow {
  name: string
  title: string
  action_key: string
  area: string
  area_label?: string
  severity?: string
  priority: string
  status: string
  plan_state?: string
  owner_role?: string
  owner_type?: string
  exposure?: number
  due_date?: string
  due_in_days?: number
  overdue?: boolean
  age_days?: number
  assigned_to?: string
  rationale?: string
  steps?: string
}

/**
 * A matrix cell. `value` is `null` when the area has no data source on this
 * site, which the table renders as "not available" rather than as a zero --
 * an unmeasured reconciliation rate and a 0% one are opposite findings.
 */
interface MatrixCell {
  value: number | string | null
  note: string
  /** Which formatter the number needs. Absent on older payloads. */
  unit?: 'percent' | 'count' | 'currency' | 'text'
}

interface MatrixRow {
  area: string
  status: string
  reconciliation: MatrixCell
  filing: MatrixCell
  evidence: MatrixCell
  escalation: MatrixCell
  open_actions: number
  exposure: number | null
}

/** One matrix cell of `compliance_matrix_by_unit`; a null value is an area with no data source. */
interface MatrixUnitRow {
  area: string
  measure: string
  measure_label: string
  value: number | string | null
  note: string
}

/** Matrix cells of one unit (percent, count, currency or text), so a column never mixes units. */
interface MatrixUnitGroup {
  unit: 'percent' | 'count' | 'currency' | 'text'
  label: string
  rows: MatrixUnitRow[]
}

/** A row of a money bridge, in the shape `WaterfallRows` takes. */
interface BridgeRow {
  label: string
  amount: number | null
  direction?: 'positive' | 'negative' | 'neutral'
  kind?: 'step' | 'total'
}

/** Rows from nakhoda.api.intelligence.tax.tax_intelligence gst_summary.
 * Only fields this view reads; the API may return more. */
interface GstSummaryRow {
  month: string
  cgst?: number
  sgst?: number
  igst?: number
  total_revenue?: number
  /** Same month one year earlier; null when the ledger holds no sales or purchases for it. */
  py_net_gst?: number | null
  py_revenue?: number | null
}

/** Rows from tds_summary.payable_by_section. Only fields this view reads. */
interface TdsSectionRow {
  section: string
  amount: number
}

/** Rows from tax_forecast.forecast. Only fields this view reads. */
interface TaxForecastRow {
  month_offset: number
  /** Calendar month (YYYY-MM) the point lands on. */
  month?: string
  projected_net_gst: number
  /** 95% prediction interval; null when the fit has too few months for a residual. */
  lower?: number | null
  upper?: number | null
}

/** Top-level shape of the tax_intelligence API response. */
interface TaxIntelligenceData {
  base_currency?: string
  generated_at?: string
  tab_briefs?: Record<string, Brief>
  net_gst?: number
  compliance_score?: number
  effective_tax_rate?: number
  total_tax?: number
  tax_revenue_ratio?: number
  itc_utilization?: number
  gst_summary?: GstSummaryRow[]
  itc_health?: Record<string, unknown>
  tds_summary?: { payable_by_section?: TdsSectionRow[]; total_payable?: number; receivable?: number; net_position?: number; [k: string]: unknown }
  einvoice_status?: Record<string, unknown>
  ewaybill_status?: Record<string, unknown>
  filing_compliance?: Record<string, unknown>
  reconciliation_score?: Record<string, unknown>
  hsn_summary?: Record<string, any>[]
  tax_forecast?: {
    forecast?: TaxForecastRow[]
    note?: string
    r_squared?: number | null
    months_used?: number
    residual_se?: number | null
    interval_level?: number
    /** Closed-month net GST, the prior-year window included. */
    history?: { month: string; net_gst: number }[]
    [k: string]: unknown
  }
  advance_tax_schedule?: Record<string, any>[]
  einvoice_compliance_info?: Record<string, unknown>
  counterparty_risk?: Record<string, unknown>
  action_queue?: Record<string, unknown>
  legal_register?: Record<string, unknown>
  tax_cash_outlook?: Record<string, unknown>
  rcm_summary?: Record<string, unknown>
  pan_exceptions?: Record<string, unknown>
  customs_summary?: Record<string, unknown>
  /** A bare list of area rows, not an envelope. */
  compliance_matrix?: MatrixRow[]
  /** The same cells regrouped by unit, one table each. */
  compliance_matrix_by_unit?: MatrixUnitGroup[]
  compliance_pulse?: Record<string, unknown>
  input_tax?: Record<string, unknown>[]
  [k: string]: unknown
}


const route = useRoute()
const drillDown = useDrillDown()
const TAX_ENDPOINT = 'nakhoda.api.intelligence.tax.get_tax_detail'

const activeTabIndex = useQueryIndex('tab', ['overview', 'gst', 'compliance', 'tds', 'planning', 'legal', 'customs', 'actions'])
const dateFilter = useQueryParam('range', 'fy')

const dateRangeOptions = [
  { value: '3m', label: 'Last 3 Months' },
  { value: '6m', label: 'Last 6 Months' },
  { value: '12m', label: 'Last 12 Months' },
  { value: 'fy', label: 'Current FY' },
]

const dateParams = computed(() => ({ period: dateFilter.value }))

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
  useIntelligenceDashboard<TaxIntelligenceData>({
    url: 'nakhoda.api.intelligence.tax.tax_intelligence',
    params: dateParams,
    cache: 'tax-intelligence',
  })

/**
 * Eight control-tower views, ordered by how a review actually runs: what is
 * at stake (Overview), then the four tax streams, then the two registers
 * that hold unresolved matters, then the queue that owns them.
 *
 * `planning` kept its id when it became "Income Tax" so a bookmarked or
 * chat-linked tab index does not silently land somewhere else.
 */
const tabs = [
  { label: 'Overview', value: 0 },
  { label: 'GST', value: 1 },
  { label: 'Compliance', value: 2 },
  { label: 'TDS & TCS', value: 3 },
  { label: 'Income tax', value: 4 },
  { label: 'Notices & Legal', value: 5 },
  { label: 'Customs', value: 6 },
  { label: 'Action queue', value: 7 },
]

const TAB_IDS = [
  'overview', 'gst', 'compliance', 'tds', 'planning', 'legal', 'customs', 'actions',
] as const
const activeTab = computed(() => TAB_IDS[activeTabIndex.value] ?? 'overview')

const gstSummary = computed((): GstSummaryRow[] =>
  (data.value?.gst_summary ?? []) as unknown as GstSummaryRow[]
)
/** Output GST by month with its total and effective rate; the last row is the year to date. */
const gstTable = computed(() => {
  const row = (month: string, d: { cgst?: number | null; sgst?: number | null; igst?: number | null; total_revenue?: number | null }) => {
    const cgst = asNumber(d.cgst) ?? null
    const sgst = asNumber(d.sgst) ?? null
    const igst = asNumber(d.igst) ?? null
    const total = sumPresent(cgst, sgst, igst)
    const revenue = asNumber(d.total_revenue) ?? null
    return { month, cgst, sgst, igst, total, rate: total != null && revenue != null && revenue > 0 ? (total / revenue) * 100 : null, revenue }
  }
  const rows = gstSummary.value.map((d) => row(d.month, d))
  const sum = (k: 'cgst' | 'sgst' | 'igst' | 'revenue') => sumPresent(...rows.map((r) => r[k]))
  return { rows, ytd: row('YTD', { cgst: sum('cgst'), sgst: sum('sgst'), igst: sum('igst'), total_revenue: sum('revenue') }) }
})
/** Sum of the figures that are present; null when none is, so an absent value never prints as 0. */
const sumPresent = (...v: (number | null | undefined)[]): number | null =>
  v.every((x) => x == null) ? null : v.reduce<number>((s, x) => s + (x ?? 0), 0)
/** Names how many of the open actions the list shows, when the queue holds more. */
const queueHint = computed(() => {
  const open = asNumber(queueSummary.value.open)
  const shown = queueRows.value.length
  return open != null && open > shown ? `Largest first, ${shown} of ${open} open actions` : 'Largest first'
})
const itcHealth = computed((): Record<string, any> => (data.value?.itc_health ?? {}) as Record<string, any>)
const tdsSummary = computed((): Record<string, any> => (data.value?.tds_summary ?? {}) as Record<string, any>)
/**
 * Section attribution is only possible when the GL account heads carry a
 * section number for `_TDS_SECTIONS` to match on. On a chart of accounts with
 * one undifferentiated `TDS Payable` head there is nothing to attribute, and
 * the Section / Rate columns rendered the account head a second time next to
 * a `-` rate. Drop those columns rather than print two empty ones; they come
 * back on their own the moment the heads are named per section.
 */
const tdsHasSections = computed(() =>
  ((tdsSummary.value.payable_by_section ?? []) as Record<string, any>[]).some((r) => !!r.section_code),
)
const einvoiceStatus = computed((): Record<string, any> => (data.value?.einvoice_status ?? {}) as Record<string, any>)
const ewaybillStatus = computed((): Record<string, any> => (data.value?.ewaybill_status ?? {}) as Record<string, any>)
const filingCompliance = computed((): Record<string, any> => (data.value?.filing_compliance ?? {}) as Record<string, any>)
const reconciliationScore = computed((): Record<string, any> => (data.value?.reconciliation_score ?? {}) as Record<string, any>)
const hsnSummary = computed((): Record<string, any>[] => (data.value?.hsn_summary ?? []) as Record<string, any>[])
const taxForecast = computed((): Record<string, any> => (data.value?.tax_forecast ?? {}) as Record<string, any>)
const advanceTaxSchedule = computed((): Record<string, any>[] => (data.value?.advance_tax_schedule ?? []) as Record<string, any>[])
const einvoiceInfo = computed((): Record<string, any> => (data.value?.einvoice_compliance_info ?? {}) as Record<string, any>)
const counterpartyRisk = computed((): Record<string, any> => (data.value?.counterparty_risk ?? {}) as Record<string, any>)

// --- control layer (see insights/ml/india_tax_intelligence/control.py) -------
// These answer "what do we owe, who owns it, and what closes it", as opposed
// to the measurement sections above.
const actionQueue = computed((): Record<string, any> => (data.value?.action_queue ?? {}) as Record<string, any>)
const queueRows = computed((): QueueRow[] => (actionQueue.value.rows ?? []) as QueueRow[])
const queueSummary = computed((): Record<string, any> => (actionQueue.value.summary ?? {}) as Record<string, any>)
const legalRegister = computed((): Record<string, any> => (data.value?.legal_register ?? {}) as Record<string, any>)
const legalRows = computed((): Record<string, any>[] => sortLegalRows((legalRegister.value.rows ?? []) as Record<string, any>[]))
const legalSummary = computed((): Record<string, any> => (legalRegister.value.summary ?? {}) as Record<string, any>)
const cashOutlook = computed((): Record<string, any> => (data.value?.tax_cash_outlook ?? {}) as Record<string, any>)
const rcmSummary = computed((): Record<string, any> => (data.value?.rcm_summary ?? {}) as Record<string, any>)
/** Monthly TDS challans from the cash outlook; total is arithmetic on the rows. */
const tdsChallans = computed(() => {
  const rows = ((cashOutlook.value.tds_periods ?? []) as Record<string, any>[])
  return { rows, total: rows.reduce((s, r) => s + (asNumber(r.amount) ?? 0), 0) }
})
const panExceptions = computed((): Record<string, any> => (data.value?.pan_exceptions ?? {}) as Record<string, any>)
const panSummary = computed((): Record<string, any> => (panExceptions.value.summary ?? {}) as Record<string, any>)
const customsSummary = computed((): Record<string, any> => (data.value?.customs_summary ?? {}) as Record<string, any>)
const complianceMatrix = computed((): MatrixRow[] => (data.value?.compliance_matrix ?? []) as MatrixRow[])
/** The matrix regrouped by unit; `id` keys a row because an area repeats within a unit. */
const complianceMatrixGroups = computed(() =>
  (data.value?.compliance_matrix_by_unit ?? []).map((g) => ({ ...g, rows: g.rows.map((r) => ({ ...r, id: `${r.area}-${r.measure}` })) })),
)
const compliancePulse = computed((): Record<string, any> => (data.value?.compliance_pulse ?? {}) as Record<string, any>)

/** Drill-downs read their own DocType, so the panel and the row it came from cannot disagree. */

function openLegalDrillDown() {
  drillDown.open(TAX_ENDPOINT, 'Notice, demand and legal cases', {
    metric: 'legal_cases',
    period: dateFilter.value,
  })
}

function openPanDrillDown() {
  drillDown.open(TAX_ENDPOINT, 'TDS suppliers with no PAN on file', {
    metric: 'tds_suppliers_no_pan',
    period: dateFilter.value,
  })
}

/**
 * Open the invoice drill-down scoped to one HSN code.
 *
 * The HSN has to go into the filters, not just the title. Passing only the
 * title listed all 825 taxed invoices under a heading naming a single HSN, so
 * the panel described something other than its contents.
 */
function openHsnDrillDown(hsn: { hsn_code?: string }) {
  const code = hsn.hsn_code || ''
  drillDown.open(TAX_ENDPOINT, code ? `Tax invoices, HSN ${code}` : 'Tax invoices', {
    metric: 'tax_invoices',
    hsn_code: code || undefined,
    // Same window as the dashboard, so the panel and the row it came from agree.
    period: dateFilter.value,
  })
}

// Status helpers routing through status vocabulary.
//
// Server vocabulary (`get_filing_compliance._status`): No Data | Not Due |
// Compliant | Overdue. `Filed` / `Pending` / `Not Tracked` are the older
// spellings from before the denominator became due-date aware, and still
// arrive here from payloads written by `cached_run` before that change.
function filingSeverity(status: string | undefined | null): Severity {
  return returnStatus(status).severity
}

/** Nothing is owed to the portal right now: filed, or not yet due. */
function filingClear(status: string | undefined | null): boolean {
  const { label } = returnStatus(status)
  return label === 'Filed' || label === 'Not due'
}

function complianceSeverity(score: number | undefined | null): Severity {
  return scoreSeverity(score, { good: 80, warn: 60, higherIsBetter: true })
}


/**
 * Currency and grouping come from the payload.
 *
 * This hardcoded `en-IN` + `INR` and returned the literal `₹0` for a missing
 * value, left over from before this surface was retargeted. The endpoint sends
 * `base_currency` (tax_intelligence.py:119), and the company on this site
 * reports in a currency the page never consulted, so every tax figure was
 * labelled by a constant rather than by the ledger.
 */
const baseCurrency = computed<string | null>(() => data.value?.base_currency ?? null)

function formatCurrency(value: number | null | undefined): string {
  return formatMoney(value, baseCurrency.value)
}
function formatNumber(value: number | null | undefined): string { return formatCount(value) }
function formatPercent(value: number | null | undefined): string { return sharedPercent(value) }

/**
 * GST return periods arrive as the portal's `MMYYYY` (`122026`), which is
 * what GSTR-1 and GSTR-3B are keyed by. Rendered verbatim it read "Latest
 * period on record: 122026" -- a six-digit number that looks like an ID, or
 * worse like a year. Anything that is not exactly `MMYYYY` is passed through
 * untouched rather than guessed at.
 */
function formatReturnPeriod(period: string | null | undefined): string {
  const s = String(period ?? '')
  let month = 0
  let year = 0
  if (/^\d{6}$/.test(s)) {
    // The portal's own spelling, as stored on GST Return Log.
    month = Number(s.slice(0, 2))
    year = Number(s.slice(2))
  } else if (/^\d{4}-\d{2}$/.test(s)) {
    // `due_through`, derived server-side from the statutory due day.
    year = Number(s.slice(0, 4))
    month = Number(s.slice(5))
  } else {
    return s
  }
  if (month < 1 || month > 12) return s
  return formatMonth(`${year}-${String(month).padStart(2, '0')}`)
}

/**
 * Coverage-matrix status vocabulary, mapped to the shared severity scale.
 *
 * `No Activity` and `Not Available` are deliberately `none`, not `low`: an
 * area with nothing in it is neither healthy nor failing, and colouring it
 * green would tell a reviewer that import tax is under control on a site
 * that has never recorded a Bill of Entry.
 */
const MATRIX_SEVERITY: Record<string, Severity> = {
  Clear: 'low',
  Healthy: 'low',
  'On Track': 'low',
  'Under Control': 'medium',
  Pending: 'medium',
  'Action Required': 'high',
  'At Risk': 'critical',
  'No Activity': 'none',
  'Not Available': 'none',
  Unknown: 'medium', // unconfirmed is never a clean bill; the tab brief rates it the same
}

/** Display wording only: the server's Title Case status words stay the keys above. */
function matrixStatusLabel(status: string | undefined | null): string {
  const s = String(status ?? '').trim()
  return s ? s.charAt(0).toUpperCase() + s.slice(1).toLowerCase() : NO_VALUE
}

function matrixSeverity(status: string | undefined | null): Severity {
  return MATRIX_SEVERITY[String(status ?? '')] ?? 'none'
}

/** One matrix cell. The server sends `{ value, note, unit }`, `value: null`
 * meaning "no measurement", which the template renders as text rather than a
 * zero. */
function matrixCell(row: MatrixRow, key: string): MatrixCell {
  const cell = (row as unknown as Record<string, MatrixCell>)[key]
  return cell ?? { value: null, note: '' }
}

/**
 * Cell text. The columns are deliberately heterogeneous -- the reconciliation
 * column is a match-rate percentage for GST, a row count for ITC and a rupee
 * amount for TDS -- so the unit travels with the value. Formatting every
 * number as a percentage read 1,838 unactioned rows as `1,838.0%`.
 *
 * Strings carry their own unit already (`3/12 GSTR-3B`, an owner role), so
 * they are passed through untouched.
 *
 * An unknown or missing unit falls back to a plain number, not a percentage:
 * a cached payload written before `unit` existed still has to render, and a
 * bare figure is merely less informative where a `%` on a rupee amount is
 * false.
 */
function matrixCellText(row: MatrixRow, key: string): string {
  const cell = matrixCell(row, key)
  if (typeof cell.value !== 'number') return String(cell.value ?? '')
  switch (cell.unit) {
    case 'percent':
      return formatPercent(cell.value)
    case 'currency':
      return formatCurrency(cell.value)
    default:
      return formatNumber(cell.value)
  }
}

/** A by-unit matrix cell: "Not measured" for a null, the group's unit for a number, a string as sent. */
function matrixUnitText(group: MatrixUnitGroup, row: MatrixUnitRow): string {
  if (row.value === null) return 'Not measured'
  if (typeof row.value !== 'number') return String(row.value)
  switch (group.unit) {
    case 'percent':
      return formatPercent(row.value)
    case 'currency':
      return formatCurrency(row.value)
    default:
      return formatNumber(row.value)
  }
}

/**
 * The GST cash bridge: output tax, the input credit that reduces it, net
 * payable, and the credit at risk drawn inside the credit step. Running total
 * on every row, so the bridge can be read without a calculator.
 */
const gstBridgeRows = computed<BridgeRow[] | null>(() => {
  const [output, itc, net] = gstWaterfall.value
  if (output.amount == null && net.amount == null) return null
  // The closing total is summed from the steps, so a bridge with a leg missing would print a partial as the total.
  if (output.amount == null || itc.amount == null) return null
  const rows: BridgeRow[] = [{ label: 'Output GST', kind: 'total', amount: output.amount }]
  // Neutral and signed: a credit is welcome but lowers what is payable, which positive/negative cannot say.
  rows.push({ label: 'Less input credit', kind: 'step', direction: 'neutral', amount: -itc.amount })
  return rows
})
/** Names the leg that keeps the bridge from being drawn, or null when it can be. */
const gstBridgeGap = computed(() => {
  const [output, itc, net] = gstWaterfall.value
  if (output.amount == null && net.amount == null) return null
  if (output.amount == null) return 'output GST'
  if (itc.amount == null) return 'net GST payable, which gives the input credit'
  return null
})

/** TDS by section as ranked horizontal bars: the six largest, the rest pooled as "Other sections". */
const tdsBarConfig = computed<AxisChartConfig | null>(() => {
  // Cast once: payable_by_section is an untyped API payload array.
  const all = ((tdsSummary.value.payable_by_section ?? []) as unknown as (TdsSectionRow & { section_code?: string; description?: string })[])
    .filter((s) => (s.amount ?? 0) > 0)
    .sort((a, b) => b.amount - a.amount)
  // One head would restate the TDS Payable figure at chart size.
  if (all.length < 2) return null
  const TOP = 6
  const rows = all.slice(0, TOP).map((s) => ({
    section: s.section_code ? `${s.section_code} ${s.description ?? ''}`.trim() : (s.description || s.section),
    TDS: s.amount,
  }))
  if (all.length > TOP) rows.push({ section: 'Other sections', TDS: all.slice(TOP).reduce((t, s) => t + s.amount, 0) })
  return {
    data: rows,
    title: '',
    xAxis: { key: 'section', type: 'category' },
    yAxis: { title: `TDS deducted, ${baseCurrency.value ?? ''}`.trim() },
    swapXY: true,
    series: [{ name: 'TDS', type: 'bar', scenario: 'AC', showDataLabels: true }],
  }
})

/** Effective GST rate = output GST / revenue before GST. A month with no revenue has no rate (gap, not zero). */
const effectiveRateTrendConfig = computed<AxisChartConfig | null>(() => {
  if (!gstSummary.value.length) return null
  return {
    data: gstSummary.value.map((d: GstSummaryRow) => {
      const totalTax = (d.cgst ?? 0) + (d.sgst ?? 0) + (d.igst ?? 0)
      return {
        month: formatMonth(d.month),
        'Effective GST rate': (d.total_revenue ?? 0) > 0 ? Math.round((totalTax / d.total_revenue!) * 10000) / 100 : null,
      }
    }),
    title: '',
    xAxis: { key: 'month', type: 'category' },
    yAxis: { title: 'Effective GST rate, %', yMin: 0 },
    series: [{ name: 'Effective GST rate', type: 'line', scenario: 'AC', annotate: ['latest'] }],
  }
})

/** Calendar month a forecast point lands on: the server's `month`, else counted on from the last closed month. */
function forecastMonth(f: TaxForecastRow): string {
  if (f.month) return f.month
  const last = monthlyGst.value[monthlyGst.value.length - 1]
  if (!last) return `+${f.month_offset}`
  const [y, mo] = last.month.split('-').map(Number)
  const d = new Date(y, mo - 1 + f.month_offset, 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

/**
 * What the forecast line is worth, as numbered notes on the chart. Three things a
 * dotted line through three future points does not say on its own:
 *
 * - How well the fit describes the months it was built from. `r_squared` is
 *   the share of month-to-month variance the straight line accounts for; at
 *   0.4 the line is a shrug, and the reader should be told so rather than
 *   left to assume a trend exists.
 * - How wide the 95% prediction interval is, from the fit's own residual error.
 * - What a projection below zero means. Net GST is output tax less input
 *   credit, so a negative figure is credit carried forward, not a refund
 *   cheque. Left unexplained it reads as money coming back.
 */
const taxForecastNotes = computed((): ChartAnnotation[] => {
  const forecast = (taxForecast.value.forecast ?? []) as unknown as TaxForecastRow[]
  const lastClosed = monthlyGst.value[monthlyGst.value.length - 1]
  if (!forecast.length || !lastClosed) return []
  const notes: ChartAnnotation[] = []
  const r2 = taxForecast.value.r_squared
  if (Number.isFinite(r2)) {
    notes.push({
      x: formatMonth(forecastMonth(forecast[0])),
      series: 'Forecast',
      text: `The line accounts for ${sharedPercent((r2 as number) * 100, 0)} of the month-to-month variation in the closed months.`,
    })
  }
  const se = asNumber(taxForecast.value.residual_se)
  if (se != null && forecast.every((f) => f.lower != null && f.upper != null)) {
    notes.push({
      x: formatMonth(forecastMonth(forecast[forecast.length - 1])),
      series: 'Forecast',
      text: `The shaded band is the 95% prediction interval, from a typical miss of ${formatMoney(se, baseCurrency.value)} a month.`,
    })
  }
  const below = forecast.find((f) => f.projected_net_gst < 0)
  if (below) {
    notes.push({
      x: formatMonth(forecastMonth(below)),
      series: 'Forecast',
      text: 'A projection below zero is an expected net credit position (input credit above output tax), carried forward, not a refund.',
    })
  }
  return notes
})

/** Output GST over the months in the payload; null when no month carries a figure. */
const ytdOutputGst = computed(() => sumPresent(...gstSummary.value.map((d: GstSummaryRow) => sumPresent(d.cgst, d.sgst, d.igst))))

const outlookOverdue = computed((): Record<string, any> => (cashOutlook.value.overdue ?? {}) as Record<string, any>)

/**
 * Readiness breakdown beside the pulse ring.
 *
 * Percentages are of `open_items`, so the four rows describe the same
 * denominator the ring's score is about. `on_track` is what is neither
 * overdue nor due within the week -- the server's own split, not a
 * subtraction done here.
 */
const pulseBreakdown = computed(() => {
  const p = compliancePulse.value
  const open = asNumber(p.open_items) ?? 0
  const pct = (n: number | undefined) => (open > 0 && n != null ? (n / open) * 100 : undefined)
  const overdue = asNumber(p.overdue)
  const dueSoon = asNumber(p.due_soon)
  const onTrack = asNumber(p.on_track)
  const unassigned = asNumber(p.unassigned)
  return [
    { label: 'On track', value: formatNumber(onTrack), severity: ((onTrack ?? 0) > 0 ? 'low' : 'none') as Severity, pct: pct(onTrack) },
    { label: 'Due within 7 days', value: formatNumber(dueSoon), severity: ((dueSoon ?? 0) > 0 ? 'medium' : 'none') as Severity, pct: pct(dueSoon) },
    { label: 'Overdue', value: formatNumber(overdue), severity: ((overdue ?? 0) > 0 ? 'critical' : 'none') as Severity, pct: pct(overdue) },
    { label: 'No owner assigned', value: formatNumber(unassigned), severity: ((unassigned ?? 0) > 0 ? 'high' : 'none') as Severity, pct: pct(unassigned) },
  ]
})

/**
 * How the net GST cash number is arrived at.
 *
 * Input tax is derived as output minus the headline `net_gst` rather than
 * summed from `input_tax` independently. Two additions of the same ledger
 * that round differently would put a waterfall on screen that does not add
 * up to the KPI directly above it, and the reader has no way to tell which
 * of the two is the real number.
 */
const gstWaterfall = computed(() => {
  const output = ytdOutputGst.value
  const net = asNumber(data.value?.net_gst)
  const input = net === undefined || output == null ? null : output - net
  const atRisk = asNumber(itcHealth.value.at_risk_supplier_unfiled) ?? null
  return [
    { label: 'Output tax on sales', amount: output, direction: 'neutral' as const },
    { label: 'Less: input tax credit', amount: input, direction: 'negative' as const },
    { label: 'Net GST payable', amount: net ?? null, direction: 'neutral' as const },
    {
      label: 'Of which ITC is at risk (supplier unfiled)',
      amount: atRisk,
      direction: 'negative' as const,
    },
  ]
})

/**
 * Reconciliation lanes, all four on counts rather than amounts.
 *
 * `LaneTrack` legends its segments as row counts, so feeding it rupees would
 * print an unlabelled bare number where the reader expects a quantity. The
 * amounts for these same streams are on the tiles above and in the
 * waterfall.
 *
 * Denominators are passed explicitly where the stream has rows outside the
 * three states: e-Waybill counts 455 `Not Applicable` invoices below the
 * movement threshold, and including them would report coverage of 39% for a
 * stream that is actually 99% covered on the invoices that need one. Filing
 * is the same shape -- the window logs 12 GSTR-1 periods but only 4 have
 * reached their statutory due date, and the other 8 are not yet owed. Both
 * lanes must use the same denominator the compliance score uses, or the
 * track and the headline disagree on the same page.
 */
const reconciliationLanes = computed(() => {
  const g1 = (filingCompliance.value.gstr1 ?? {}) as Record<string, any>
  const r = reconciliationScore.value
  const ei = einvoiceStatus.value
  const ew = ewaybillStatus.value
  const ewTotal = asNumber(ew.total)
  const ewApplicable = ewTotal == null ? null : ewTotal - (asNumber(ew.not_applicable) ?? 0)
  return [
    {
      key: 'gstr1',
      label: 'GSTR-1 return periods filed',
      matched: asNumber(g1.filed_due),
      pending: asNumber(g1.pending),
      issue: asNumber(g1.overdue),
      total: asNumber(g1.due),
      note: g1.due_through
        ? `Periods due through ${formatReturnPeriod(g1.due_through)}; latest logged ${formatReturnPeriod(g1.latest_period)}`
        : undefined,
    },
    {
      key: 'recon',
      label: 'Purchase rows vs GSTR-2A/2B',
      matched: asNumber(r.matched_count),
      pending: asNumber(r.unactioned_count),
      issue: asNumber(r.mismatch_count),
      total: asNumber(r.total_count),
      note: r.data_through
        ? `Portal data imported through ${formatDate(r.data_through)}`
        : 'No 2A/2B data imported',
    },
    {
      key: 'irn',
      label: 'e-Invoice IRN, invoices that need one',
      matched: asNumber(ei.filed),
      pending: asNumber(ei.pending),
      issue: asNumber(ei.failed),
      total: asNumber(ei.total),
      note: `${formatNumber(ei.exempt)} exempt invoices excluded from the denominator`,
    },
    {
      key: 'ewaybill',
      label: 'e-Waybill, invoices above the movement threshold',
      matched: asNumber(ew.active),
      pending: asNumber(ew.pending),
      issue: asNumber(ew.failed),
      total: ewApplicable == null ? undefined : ewApplicable > 0 ? ewApplicable : 0,
      note: `${formatNumber(ew.not_applicable)} below-threshold invoices excluded`,
    },
  ]
})

/**
 * The statutory calendar: filing dates, challan dates and planning markers
 * on one timeline, sorted by date.
 *
 * A filed period stays on the calendar rather than being filtered out. The
 * question this screen answers is "is the period closed", and a filed
 * GSTR-3B with unreconciled credit is not closed -- dropping it would make
 * the gap invisible exactly where it is being looked for.
 */
const complianceCalendar = computed(() => {
  const gst = (cashOutlook.value.gst_periods ?? []) as Record<string, any>[]
  const tds = (cashOutlook.value.tds_periods ?? []) as Record<string, any>[]
  const markers = (cashOutlook.value.markers ?? []) as Record<string, any>[]
  const rows: {
    date: string
    title: string
    meta?: string
    status?: string
    severity?: Severity
  }[] = []

  for (const p of gst) {
    const filed = String(p.filing_state ?? '') === 'filed'
    rows.push({
      date: String(p.due_date ?? ''),
      title: `GSTR-3B ${p.period}`,
      meta: `Net payable ${formatCurrency(asNumber(p.net_payable))}`,
      status: p.overdue ? 'Overdue' : filed ? 'Filed' : 'Due',
      severity: p.overdue ? 'critical' : filed ? 'low' : 'medium',
    })
  }
  for (const p of tds) {
    rows.push({
      date: String(p.due_date ?? ''),
      title: `TDS challan ${p.period}`,
      meta: `Deducted ${formatCurrency(asNumber(p.amount))}`,
      status: p.overdue ? 'Overdue' : 'Due',
      severity: p.overdue ? 'critical' : 'medium',
    })
  }
  for (const m of markers) {
    const amount = asNumber(m.amount)
    rows.push({
      date: String(m.due_date ?? ''),
      title: String(m.label ?? ''),
      // The server sends `reason` precisely when it could not price the
      // instalment. Showing the reason instead of a zero is the difference
      // between "nothing due" and "nobody has estimated it yet".
      meta: amount === undefined ? String(m.reason ?? 'Not estimated') : formatCurrency(amount),
      status: `${m.cumulative_pct}% cumulative`,
      severity: 'none',
    })
  }
  return rows.sort((a, b) => a.date.localeCompare(b.date))
})

/** Statutory reply and hearing dates from the legal register. */
const legalCalendar = computed(() =>
  legalRows.value
    .map((c) => ({
      date: String(c.next_date ?? c.internal_target_date ?? ''),
      title: String(c.title ?? c.name ?? ''),
      meta: [c.case_type, c.authority, formatCurrency(asNumber(c.exposure))]
        .filter(Boolean)
        .join(' · '),
      status: String(c.status ?? ''),
      severity: legalSeverity(c),
    }))
    .filter((r) => r.date)
    .sort((a, b) => a.date.localeCompare(b.date)),
)

/**
 * The Overview verdict. The control board has no server-written brief, so the
 * sentence is built from the queue summary the page already holds. It states
 * the count only: the money at stake sits on each action below it.
 */
const overviewBrief = computed<Brief | null>(() => {
  if (!hasData.value || overviewEmpty.value) return null
  const open = asNumber(queueSummary.value.open) ?? 0
  const overdue = asNumber(queueSummary.value.overdue) ?? 0
  const actions = open === 1 ? 'action' : 'actions'
  return {
    severity: overdue > 0 ? 'high' : open > 0 ? 'medium' : 'none',
    headline: open === 0
      ? 'No open tax exception on the control board'
      : overdue > 0
        ? `${fmtInt(overdue)} of ${fmtInt(open)} open tax ${actions} ${overdue === 1 ? 'is' : 'are'} overdue`
        : `${fmtInt(open)} open tax ${actions}, none overdue`,
  }
})

/** Nothing to report on: no GST month, no open action, no legal matter, no filing period. */
const overviewEmpty = computed(
  () =>
    !gstSummary.value.length &&
    !queueRows.value.length &&
    !legalRows.value.length &&
    !((cashOutlook.value.gst_periods ?? []) as unknown[]).length,
)

/** The Action Queue tab, keeping the selected range. */
const queueTabLink = computed(() => {
  const q = new URLSearchParams({ tab: 'actions' })
  if (dateFilter.value !== 'fy') q.set('range', dateFilter.value)
  return `${route.path}?${q.toString()}`
})

/**
 * Detector text carries its own lakh-grouped rupee figures. Re-render them in
 * the page's one money format.
 * shortcut: matches the rupee sign only, extend if detectors ever name another currency.
 */
const tidyMoney = (text: string | null | undefined): string =>
  String(text ?? '').replace(/₹\s*([\d,]+(?:\.\d+)?)/g, (_, n: string) => formatCurrency(Number(n.replace(/,/g, ''))))

/** Agent hand-off lines ("Sourced from the ... agent", "mark the action plan item ...") are for the bot, not the reader. */
const AGENT_LINE = /intelligence agent|action plan item|findings panel/i
const readerText = (text: string | null | undefined): string =>
  tidyMoney(text).split('\n').filter((l) => !AGENT_LINE.test(l)).join('\n').trim()

/** Show-all state per list; lists longer than the cap show the first rows and a toggle. */
const LIST_CAP = 5
const expanded = ref<Record<string, boolean>>({})
const capped = <T,>(rows: T[], key: string): T[] => (expanded.value[key] ? rows : rows.slice(0, LIST_CAP))
const toggleExpanded = (key: string) => { expanded.value = { ...expanded.value, [key]: !expanded.value[key] } }

/** The IRN window the in-period figures cover, from the payload. */
const irnWindow = computed((): string | null => {
  const w = einvoiceStatus.value.window
  return w?.start && w?.end ? `${formatDate(w.start)} to ${formatDate(w.end)}` : null
})

/**
 * The live IRN backlog is the one figure the Overview shows (all time). The
 * GST tab's coverage counts the fiscal-year window only; this sentence is how
 * the two are told apart there.
 */
const irnBasisNote = computed((): string | null => {
  const ei = einvoiceStatus.value
  const backlog = asNumber(ei.backlog?.pending) ?? 0
  if (backlog <= 0) return null
  return `Coverage counts invoices in ${irnWindow.value ?? 'this period'} only. ${formatNumber(backlog)} sales invoices still have no IRN across all time (${formatCurrency(asNumber(ei.backlog?.pending_value))}); see Needs attention on the Overview.`
})

/** The Compliance tab, keeping the selected range. */
const complianceTabLink = computed(() => queueTabLink.value.replace('tab=actions', 'tab=compliance'))

/** Where an open action is worked: a drill-down for the ones that are a list of documents, the queue for the rest. */
const QUEUE_DRILL: Record<string, { label: string; metric: string; title: string }> = {
  'tax.missing_irn': { label: 'View invoices', metric: 'irn_missing', title: 'Sales invoices missing an IRN' },
  'tax.ewaybill_pending': { label: 'View invoices', metric: 'ewaybill_pending', title: 'Sales invoices pending an e-Waybill' },
  'tax.recon_unactioned': { label: 'View rows', metric: 'reconciliation_unactioned', title: '2A/2B rows awaiting action' },
}

/**
 * The Overview's exceptions: one line and one action per open action. The ITC
 * at risk action is left out because the strip carries that figure, and the
 * verdict already states how many are overdue.
 */
const overviewExceptions = computed<AttentionItem[]>(() =>
  queueRows.value
    .filter((r) => r.area !== 'tax.gstin_at_risk')
    .map((r) => {
      const late = r.overdue && r.due_in_days != null ? `, ${fmtDays(Math.abs(r.due_in_days))} late` : ''
      // The detector stores the count from its last run; the payload's live
      // all-time backlog replaces it so the Overview carries one IRN figure.
      const bl = r.area === 'tax.missing_irn' ? einvoiceStatus.value.backlog : null
      const live = bl && (asNumber(bl.pending) ?? 0) > 0
      const oldest = live && bl.oldest_posting_date ? `, oldest posted ${formatDate(bl.oldest_posting_date)}` : ''
      const consequence = [
        live ? `${formatCurrency(asNumber(bl.pending_value))} not e-invoiced, all time${oldest}` : `${formatCurrency(asNumber(r.exposure))} at stake`,
        r.due_date ? `due ${formatDate(r.due_date)}${late}` : null,
      ].filter(Boolean).join(', ')
      const drill = QUEUE_DRILL[r.area]
      const link = drill
        ? { label: drill.label, onClick: () => drillDown.open(TAX_ENDPOINT, drill.title, { metric: drill.metric, period: dateFilter.value }) }
        : r.area === 'tax.pan_missing'
          ? { label: 'View suppliers', onClick: openPanDrillDown }
          : { label: 'Open in queue', to: queueTabLink.value }
      return {
        severity: r.overdue ? 'critical' : prioritySeverity(r.priority),
        text: live ? `${formatNumber(asNumber(bl.pending) ?? 0)} sales invoices have no IRN` : tidyMoney(r.title),
        consequence,
        link,
      }
    }),
)

// A rate over nothing is not measured. The server sends 0.0 when the denominator is 0, which would read as 0% and raise a false alert.
const einvoiceCoveragePct = computed(() => (asNumber(einvoiceStatus.value.total) ? (asNumber(einvoiceStatus.value.coverage_pct) ?? null) : null))
const reconMatchPct = computed(() => (asNumber(reconciliationScore.value.total_count) ? (asNumber(reconciliationScore.value.match_rate_pct) ?? null) : null))
const itcUsedPct = computed(() => (asNumber(itcHealth.value.accrued) ? (asNumber(itcHealth.value.utilization_pct) ?? null) : null))
/** Compliance exceptions that need a person, in one list instead of four cards. */
const complianceAlerts = computed<AttentionItem[]>(() => {
  const items: AttentionItem[] = []
  for (const [name, f] of [['GSTR-1', filingCompliance.value.gstr1], ['GSTR-3B', filingCompliance.value.gstr3b]] as const) {
    if (f && (asNumber(f.due) ?? 0) > 0 && !filingClear(f.status)) {
      items.push({
        severity: 'high',
        text: `${name}: ${formatNumber(f.overdue ?? 0)} of ${formatNumber(f.due ?? 0)} periods due through ${formatReturnPeriod(f.due_through)} not filed.`,
      })
    }
  }
  const coverage = einvoiceCoveragePct.value
  if (coverage != null && rateEinvoice(coverage, einvoiceTarget.value).severity !== 'none') {
    items.push({
      severity: 'medium',
      text: `e-Invoice coverage is ${formatPercent(coverage)}, below the ${formatPercent(einvoiceTarget.value)} target.`,
      consequence: 'Enable e-Invoicing for B2B invoices above the threshold.',
    })
  }
  const mismatches = reconciliationScore.value.mismatch_count || 0
  if (mismatches > 0) {
    items.push({ severity: 'high', text: `${formatNumber(mismatches)} invoices have GST mismatches with GSTR-2A/2B.` })
  }
  const balance = itcHealth.value.balance || 0
  if (balance > 0 && (itcHealth.value.utilization_pct || 0) < 70) {
    items.push({
      severity: 'medium',
      text: `${formatCurrency(balance)} of input credit is accrued but not set off.`,
      consequence: 'Review blocked or ineligible credits.',
    })
  }
  return items
})

/** Compliance health as a whole number: a one-decimal score over 100 is false precision. */
const complianceScore = computed(() => {
  const score = data.value?.compliance_score
  return score == null ? null : Math.round(score)
})

/** "FY 2026-27 · Apr to Sep closed" context label for the header. */
const fyContextLabel = computed((): string => {
  const fy = (data.value as Record<string, any>)?.fiscal_year as Record<string, any> | undefined
  const fyName = fy?.start_date && fy?.end_date
    ? `FY ${String(fy.start_date).slice(0, 4)}-${String(fy.end_date).slice(2, 4)}`
    : fy?.name ? String(fy.name) : ''
  const months = gstSummary.value
  if (!months.length) return fyName
  const ABBR = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  const fmt = (m: string) => { const [, mo] = m.split('-'); return ABBR[Number(mo) - 1] ?? '' }
  const first = months[0].month
  const last = months[months.length - 1].month
  const range = first === last ? fmt(first) : `${fmt(first)} to ${fmt(last)}`
  return [fyName, `${range} closed`].filter(Boolean).join(' · ')
})

/** Month abbreviations (zero-indexed). */
const _MONTH_ABBR = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
/** Local year-month of today: a GSTR-3B for this month or later is not yet due. */
const RUNNING_MONTH = (() => {
  const n = new Date()
  return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}`
})()

/** GSTR-3B 12-month dot calendar derived from gst_periods + FY start. */
const gstr3bDots = computed(() => {
  const fy = (data.value as Record<string, any>)?.fiscal_year as Record<string, any> | undefined
  return buildGstr3bDots((cashOutlook.value.gst_periods ?? []) as Record<string, any>[], fy?.start_date ?? fy?.year_start_date, RUNNING_MONTH, _MONTH_ABBR)
})

/**
 * CSS class for a GSTR-3B dot. Filed is dark grey, overdue the one status hue,
 * pending mid grey, not due an empty outline. Static strings so Tailwind sees them.
 */
function dotStatusClass(status: string): string {
  if (status === 'filed') return 'bg-surface-gray-7'
  if (status === 'overdue') return 'bg-neg-fill'
  if (status === 'pending') return 'bg-surface-gray-4'
  if (status === 'notdue') return 'border border-outline-gray-3 bg-transparent'
  return 'border border-dashed border-outline-gray-2 bg-transparent'
}

interface FilingStatusRow { label: string; value: string; status: string; severity: Severity }

/** Compact filing status rows for the Overview control-room panel (col 1). */
const overviewFilingRows = computed<FilingStatusRow[]>(() => {
  const g1 = (filingCompliance.value.gstr1 ?? {}) as Record<string, any>
  const g3 = (filingCompliance.value.gstr3b ?? {}) as Record<string, any>
  const loggedAll = (filingCompliance.value.logged_all_time ?? []) as Record<string, any>[]
  const gstr2b = loggedAll.find((r) => r.return_type === 'GSTR2b')
  const rows: FilingStatusRow[] = [
    {
      label: 'GSTR-1',
      value: `${g1.filed_due ?? '-'}/${g1.due ?? '-'}`,
      status: (g1.overdue ?? 0) > 0 ? `${g1.overdue} overdue` : returnStatus(g1.status).label,
      severity: filingSeverity(g1.status),
    },
    {
      label: 'GSTR-3B',
      value: `${g3.filed_due ?? '-'}/${g3.due ?? '-'}`,
      status: (g3.overdue ?? 0) > 0 ? `${g3.overdue} overdue` : returnStatus(g3.status).label,
      severity: filingSeverity(g3.status),
    },
  ]
  if (gstr2b) {
    rows.push({ label: 'GSTR-2B', value: `${gstr2b.count ?? '-'} logged`, status: returnStatus(gstr2b.status).label, severity: filingSeverity(gstr2b.status) })
  }
  rows.push(
    {
      label: 'e-Waybill',
      value: asNumber(ewaybillStatus.value.active) == null ? NO_VALUE : `${formatNumber(ewaybillStatus.value.active)} active`,
      status: asNumber(ewaybillStatus.value.pending) == null ? NO_VALUE : (ewaybillStatus.value.pending ?? 0) > 0 ? `${ewaybillStatus.value.pending} pending` : 'Active',
      severity: (ewaybillStatus.value.pending ?? 0) > 0 ? 'medium' : 'none',
    },
    {
      label: 'TDS challan',
      value: tdsChallans.value.rows.length ? formatCurrency(tdsChallans.value.total) : NO_VALUE,
      status: !tdsChallans.value.rows.length ? NO_VALUE : tdsChallans.value.total > 0 ? 'Payable' : 'Settled',
      severity: 'none',
    },
  )
  return rows
})

/** 2A/2B reconciliation table for the GST tab; counts and amounts straight from the payload. */
const reconTable = computed(() => {
  const r = reconciliationScore.value
  const row = (label: string, k: string) => ({ label, count: asNumber(r[`${k}_count`]), amount: asNumber(r[`${k}_amount`]) })
  return [
    { ...row('Matched', 'matched'), severity: 'low' as Severity },
    { ...row('Suggested', 'suggested'), severity: 'medium' as Severity },
    { ...row('Mismatch', 'mismatch'), severity: 'high' as Severity },
    { ...row('Unmatched', 'unmatched'), severity: 'none' as Severity },
    {
      label: 'Manual / amended',
      count: sumPresent(asNumber(r.manual_match_count), asNumber(r.amended_count)),
      amount: sumPresent(asNumber(r.manual_match_amount), asNumber(r.amended_amount)),
      severity: 'none' as Severity,
    },
  ]
})

/** ITC utilisation rows. The amount at risk is the ITC at risk tile, so it is not repeated here. */
const itcRows = computed(() => [
  { label: 'Accrued', amount: asNumber(itcHealth.value.accrued) },
  { label: 'Utilised', amount: asNumber(itcHealth.value.utilised) },
  { label: 'Balance', amount: asNumber(itcHealth.value.balance) },
  { label: 'Of which at risk (supplier has not filed)', amount: asNumber(itcHealth.value.at_risk_supplier_unfiled) },
])

const tabBriefs = computed(() => data.value?.tab_briefs ?? {})
const withCount = (n: unknown, text: string) => (typeof n === 'number' ? `${fmtInt(n)} ${text}` : undefined)
const monthLabel = formatMonth
/** Months the Output GST table covers, straight from the payload rows. */
const gstPeriod = computed(() => {
  const r = gstSummary.value
  return r.length ? `${monthLabel(r[0].month)} to ${monthLabel(r[r.length - 1].month)}` : null
})

/** Latest month's revenue against the first month's, so a short final month is read as such. */
const gstRevenueTrend = computed(() => {
  const r = gstTable.value.rows
  if (r.length < 2 || !((r[0].revenue ?? 0) > 0)) return null
  const [first, last] = [r[0], r[r.length - 1]]
  return `${monthLabel(last.month)} revenue ${formatCurrency(last.revenue)} against ${monthLabel(first.month)} ${formatCurrency(first.revenue)} (${fmtSigned(variancePct(last.revenue, first.revenue), { unit: '%' })}).`
})

/** GSTR-1, GSTR-3B, e-Invoice IRN and e-Waybill as one progress list; every figure is a payload field or a ratio of two. */
const gstFilingRows = computed(() => {
  const returnRow = (key: string, name: string, r: Record<string, any> = {}, owed: { label: string; amount: number }[] = []) => {
    const due = asNumber(r.due) ?? 0
    const filed = asNumber(r.filed_due) ?? 0
    const overdue = asNumber(r.overdue) ?? 0
    const owedTotal = owed.reduce((s, o) => s + o.amount, 0)
    return {
      key,
      title: `${name} (periods due through ${r.due_through ? monthLabel(String(r.due_through)) : NO_VALUE})`,
      chip: overdue > 0 ? `${overdue} overdue${owed.length ? ` · ${formatCurrency(owedTotal)}` : ''}` : returnStatus(r.status).label,
      severity: filingSeverity(r.status),
      pct: due > 0 ? (filed / due) * 100 : null,
      note: (due > 0 ? `${filed} of ${due} filed.` : 'No periods due in this window.')
        + (owed.length ? ` ${owed.map((o) => `${o.label} (${formatCurrency(o.amount)})`).join(' and ')} overdue.` : ''),
    }
  }
  // The cash outlook already lists each overdue GSTR-3B with the tax accrued for its period.
  const gstr3bOwed = ((cashOutlook.value.overdue?.events ?? []) as Record<string, any>[])
    .filter((e) => e.stream === 'gst' && String(e.label).startsWith('GSTR-3B '))
    .map((e) => ({ label: monthLabel(String(e.label).slice(8)), amount: Number(e.amount) }))
  const ei = einvoiceStatus.value
  const ew = ewaybillStatus.value
  const applicable = (asNumber(ew.total) ?? 0) - (asNumber(ew.not_applicable) ?? 0)
  const issues = (asNumber(ew.pending) ?? 0) + (asNumber(ew.failed) ?? 0)
  return [
    returnRow('gstr1', 'GSTR-1', filingCompliance.value.gstr1),
    returnRow('gstr3b', 'GSTR-3B', filingCompliance.value.gstr3b, gstr3bOwed),
    {
      key: 'einvoice',
      title: `e-Invoice IRN (${formatNumber(ei.total)} eligible invoices)`,
      chip: rateEinvoice(einvoiceCoveragePct.value, einvoiceTarget.value).label,
      severity: rateEinvoice(einvoiceCoveragePct.value, einvoiceTarget.value).severity,
      pct: einvoiceCoveragePct.value,
      note: `${formatNumber(ei.exempt)} exempt invoices excluded. ${formatNumber(ei.pending)} pending, ${formatNumber(ei.failed)} failed.`,
    },
    {
      key: 'ewaybill',
      title: `e-Waybill (${formatNumber(applicable)} applicable)`,
      chip: issues > 0 ? `${issues} to resolve` : 'Clear',
      severity: (issues > 0 ? 'medium' : 'none') as Severity,
      pct: applicable > 0 ? ((asNumber(ew.active) ?? 0) / applicable) * 100 : null,
      note: `${formatNumber(ew.not_applicable)} not applicable. ${formatNumber(ew.pending)} pending, ${formatNumber(ew.failed)} failed.`,
    },
  ]
})

const SCORE_TONE: Record<string, StatItem['tone']> = { none: 'pos', low: 'pos', medium: 'warn', high: 'neg', critical: 'neg' }
const scoreTone = (score: number | null | undefined): StatItem['tone'] =>
  score == null ? undefined : SCORE_TONE[complianceSeverity(score)]
const gstStrip = computed<StatItem[]>(() => [
  { label: 'Net GST', amount: data.value?.net_gst ?? null, sublabel: gstPeriod.value ? `Net payable, ${gstPeriod.value}, closed and running months` : undefined },
  { label: 'Input credit used', percent: itcUsedPct.value, sublabel: 'Of credit accrued' },
  { label: 'FY e-Invoice coverage', percent: einvoiceCoveragePct.value, sublabel: `${einvoiceStatus.value.filed ?? '-'} of ${einvoiceStatus.value.total ?? '-'} with IRN, ${irnWindow.value ?? 'this period'}`, target: `${einvoiceTarget.value}%`, tone: einvoiceTone(einvoiceCoveragePct.value) },
  { label: 'Reconciliation match rate', percent: reconMatchPct.value, sublabel: ['Matched of all 2A/2B rows', withCount(reconciliationScore.value.unactioned_count, 'unactioned')].filter(Boolean).join(', '), tone: scoreTone(reconMatchPct.value) },
])
const nextInstalment = computed(() => {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  for (const s of advanceTaxSchedule.value) {
    const d = new Date(s.due_date)
    if (d >= today) return { s, days: Math.round((d.getTime() - today.getTime()) / 86400000) }
  }
  return null
})
const planningStrip = computed<StatItem[]>(() => {
  const n = nextInstalment.value
  const f0 = ((taxForecast.value.forecast ?? []) as TaxForecastRow[])[0]
  return [
    { label: 'Next instalment', value: n ? formatDate(n.s.due_date) : null, sublabel: n?.s.label },
    { label: 'Time remaining', value: n ? fmtDays(n.days) : null, sublabel: n ? 'From today to the due date' : undefined },
    { label: 'Cumulative due by then', percent: n ? asNumber(n.s.cumulative_pct) ?? null : null, sublabel: 'Of the year\'s advance tax, Sec 207' },
    { label: 'Forecast net GST, next month', amount: f0 ? f0.projected_net_gst : null, sublabel: 'Projected from closed months' },
  ]
})

const tdsStrip = computed<StatItem[]>(() => {
  const s = tdsSummary.value
  return [
    { label: 'TDS we owe on supplier bills', amount: asNumber(s.total_payable) ?? null, sublabel: 'Deducted in the selected period, by section' },
    { label: 'Deducted by customers', amount: asNumber(s.receivable) ?? null, sublabel: 'Recoverable with the deductor certificate' },
    { label: 'Net position', amount: asNumber(s.net_position) ?? null, sublabel: 'TDS deducted by customers set against TDS we owe' },
    { label: 'Challans on the calendar', amount: tdsChallans.value.rows.length ? tdsChallans.value.total : null, sublabel: withCount(tdsChallans.value.rows.length, 'periods') },
  ]
})

const customsStrip = computed<StatItem[]>(() => {
  const c = customsSummary.value
  const unlinked = asNumber(c.unreconciled)
  return [
    { label: 'Customs duty paid', amount: asNumber(c.documents) ? asNumber(c.customs_duty) ?? null : null, sublabel: 'On Bills of Entry in the selected period' },
    { label: 'Bills of Entry', value: asNumber(c.documents) ?? null },
    { label: 'Not linked to a purchase invoice', value: unlinked ?? null, tone: (unlinked ?? 0) > 0 ? 'warn' : undefined },
    { label: 'RCM, books against suppliers', amount: asNumber(rcmSummary.value.gap) ?? null, sublabel: 'Their filing, not our liability' },
  ]
})

const actionsStrip = computed<StatItem[]>(() => {
  const s = queueSummary.value
  const overdue = asNumber(s.overdue)
  const unassigned = asNumber(s.unassigned)
  return [
    { label: 'Open actions', value: asNumber(s.open) ?? null, sublabel: 'Open now, not limited to the selected period' },
    { label: 'At stake', amount: asNumber(s.exposure) ?? null, sublabel: 'Total exposure on the open actions' },
    { label: 'Overdue', value: overdue ?? null, sublabel: (overdue ?? 0) > 0 ? `${formatCurrency(asNumber(s.overdue_exposure))} at stake` : undefined },
    { label: 'Not yet assigned', value: unassigned ?? null },
  ]
})

/** Per-tab exceptions that need a person, stated in words; the strip above gives the figures. */
const tabAttention = computed<Record<string, AttentionItem[]>>(() => {
  const overdueChallans = tdsChallans.value.rows.filter((r) => r.overdue)
  const legalOverdue = asNumber(legalSummary.value.overdue) ?? 0
  const unlinked = asNumber(customsSummary.value.unreconciled) ?? 0
  const noPan = asNumber(panSummary.value.suppliers_missing_pan) ?? 0
  return {
    tds: overdueChallans.length
      ? [{
        severity: 'critical',
        text: `${fmtInt(overdueChallans.length)} TDS ${overdueChallans.length === 1 ? 'challan is' : 'challans are'} overdue`,
        consequence: `${formatCurrency(overdueChallans.reduce((s, r) => s + (asNumber(r.amount) ?? 0), 0))} deducted and not yet paid in. Interest accrues monthly.`,
      }]
      : [],
    legal: legalOverdue > 0
      ? [{ severity: 'critical', text: `${fmtInt(legalOverdue)} ${legalOverdue === 1 ? 'matter is' : 'matters are'} past the statutory reply date`, consequence: 'Reply or seek an extension before the authority decides ex parte.' }]
      : [],
    customs: unlinked > 0
      ? [{ severity: 'medium', text: `${fmtInt(unlinked)} Bills of Entry are not linked to a purchase invoice`, consequence: 'Import IGST credit cannot be reconciled until each is linked.' }]
      : [],
    actions: noPan > 0
      ? [{
        severity: 'high',
        text: `${fmtInt(noPan)} suppliers we deduct TDS from have no PAN on file`,
        consequence: `${formatCurrency(asNumber(panSummary.value.exposure))} already deducted at the ordinary rate. Collect the PAN before the next challan.`,
        link: { label: 'View suppliers', onClick: openPanDrillDown },
      }]
      : [],
  }
})

/** The next five statutory dates still ahead, from the compliance calendar. */
const upcomingDue = computed(() =>
  complianceCalendar.value.filter((r) => r.status !== 'Filed' && r.status !== 'Overdue').slice(0, 5),
)

/** Percentages with an optional precision; a missing rate is a dash. */
const rateText = (v: number | null | undefined, decimals = 1) => fmtPct(v, decimals)

/** Closed months only, as the forecast does: the running month holds a part-month of invoices and would read as a collapse. */
const monthlyGst = computed(() => {
  const now = new Date()
  const running = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
  const inputByMonth = new Map(
    ((data.value?.input_tax ?? []) as { month: string; cgst?: number; sgst?: number; igst?: number }[]).map((r) => [
      r.month,
      sumPresent(r.cgst, r.sgst, r.igst),
    ]),
  )
  return gstSummary.value
    .filter((d) => d.month < running)
    .map((d) => {
      // A month missing either leg has no net: a missing input credit is not a credit of 0.
      const output = sumPresent(d.cgst, d.sgst, d.igst)
      const input = inputByMonth.get(d.month) ?? null
      return { month: d.month, output, input, net: output != null && input != null ? output - input : null, pyNet: d.py_net_gst ?? null }
    })
})

/** Signed change against a prior figure; null when there is nothing to divide by. */
const pctChange = variancePct

/**
 * The Overview's figures. Money still owed and credit at risk are judged
 * against zero, the compliance score against the 80 this page already calls
 * good, and net GST against the same month last year when the ledger reaches
 * back that far (the month before otherwise, and labelled so). The verdict
 * states the action count, so none of these repeat it.
 */
const overviewStrip = computed<StatItem[]>(() => {
  const od = outlookOverdue.value
  const overdue = asNumber(od.total)
  const atRisk = asNumber(itcHealth.value.at_risk_supplier_unfiled)
  const [prev, last] = monthlyGst.value.slice(-2)
  const month = last && prev ? formatMonth(last.month) : ''
  const vsPrev = prev ? `vs ${formatMonth(prev.month)}` : undefined
  const pyNet = last?.pyNet ?? null
  return [
    {
      label: 'Overdue tax',
      amount: overdue ?? null,
      target: 0,
      sublabel: (overdue ?? 0) > 0
        ? `GST ${formatCurrency(asNumber(od.gst))}, TDS ${formatCurrency(asNumber(od.tds))}, interest accruing`
        : 'GST and TDS past their due date, as retrieved',
      tone: (overdue ?? 0) > 0 ? 'neg' : undefined,
    },
    {
      label: 'ITC at risk',
      amount: atRisk ?? null,
      target: 0,
      sublabel: withCount(itcHealth.value.at_risk_invoice_count, 'invoices, supplier has not filed'),
      tone: (atRisk ?? 0) > 0 ? 'neg' : undefined,
    },
    {
      label: `Net GST, ${month} (closed month)`,
      amount: last?.net ?? null,
      delta: last && pyNet != null ? pctChange(last.net, pyNet) : last && prev ? pctChange(last.net, prev.net) : null,
      deltaBasis: pyNet != null ? 'PY' : undefined,
      deltaLabel: last && pyNet != null ? `vs ${formatMonth(priorYearMonth(last.month))}` : vsPrev,
      higherIsBetter: false,
    },
    {
      label: `Input credit, ${month} (closed month)`,
      amount: last?.input ?? null,
      delta: last && prev ? pctChange(last.input, prev.input) : null,
      deltaLabel: vsPrev,
      neutral: true,
    },
    { label: 'Compliance health', value: complianceScore.value, unit: '/100', sublabel: 'Score out of 100, 80 or more is good', target: '80/100', tone: scoreTone(complianceScore.value) },
  ]
})

/** Figures the template will actually show; it sizes the loading skeleton. */
const overviewKpiCount = computed(() => overviewStrip.value.filter((k) => Number.isFinite(k.delta) || k.target != null).length)

const priorYearMonth = (m: string) => `${Number(m.slice(0, 4)) - 1}${m.slice(4)}`

/**
 * Net GST by month (actual, solid) against the same month a year earlier (PY), with the next
 * three months continuing as forecast (dotted) inside its 95% prediction interval.
 *
 * The interval is two stacked areas: an invisible one up to the lower limit and a shaded one
 * as wide as the interval. It fans out from the last actual month, where the uncertainty is zero.
 */
function netGstChart(actual: { month: string; net: number | null; pyNet?: number | null }[]): AxisChartConfig | null {
  if (actual.length < 2) return null
  const forecast = (taxForecast.value.forecast ?? []) as unknown as TaxForecastRow[]
  const pyByMonth = new Map(((taxForecast.value.history ?? []) as { month: string; net_gst: number }[]).map((h) => [h.month, h.net_gst]))
  const hasPy = actual.some((m) => m.pyNet != null)
  const band = forecast.length > 0 && forecast.every((f) => f.lower != null && f.upper != null)
  const rows: Record<string, unknown>[] = actual.map((m) => ({
    month: formatMonth(m.month),
    'Net GST': m.net,
    ...(hasPy ? { 'Prior year': m.pyNet ?? null } : {}),
    Forecast: null,
    'Lower limit': null,
    '95% range': null,
  }))
  if (forecast.length) {
    const last = actual[actual.length - 1]
    Object.assign(rows[rows.length - 1], { Forecast: last.net, ...(band ? { 'Lower limit': last.net, '95% range': 0 } : {}) })
    for (const f of forecast) {
      const m = forecastMonth(f)
      rows.push({
        month: formatMonth(m),
        'Net GST': null,
        ...(hasPy ? { 'Prior year': pyByMonth.get(priorYearMonth(m)) ?? null } : {}),
        Forecast: f.projected_net_gst,
        'Lower limit': band ? f.lower : null,
        '95% range': band ? (f.upper ?? 0) - (f.lower ?? 0) : null,
      })
    }
  }
  // No scenario on the band: the forecast look hatches an area, which would stripe the interval.
  const ink = scenarioInks()
  const edge = { symbol: 'none', lineStyle: { width: 1, type: 'dotted', color: ink.lightLine } }
  return {
    data: rows,
    title: '',
    xAxis: { key: 'month', type: 'category' },
    yAxis: { title: `Net GST, ${baseCurrency.value ?? ''}`.trim() },
    annotations: taxForecastNotes.value,
    series: [
      { name: 'Net GST', type: 'line', scenario: 'AC', annotate: ['peak', 'low', 'latest'] },
      ...(hasPy ? [{ name: 'Prior year', type: 'line' as const, scenario: 'PY' as const }] : []),
      ...(forecast.length ? [{ name: 'Forecast', type: 'line' as const, scenario: 'FC' as const }] : []),
      ...(band
        ? [
            { name: 'Lower limit', type: 'area' as const, color: ink.dark, fillOpacity: 0, showDataPoints: false, echartOptions: { stack: 'band', stackStrategy: 'all', areaStyle: { opacity: 0 }, ...edge } },
            { name: '95% range', type: 'area' as const, color: ink.dark, fillOpacity: 0.1, showDataPoints: false, echartOptions: { stack: 'band', stackStrategy: 'all', areaStyle: { color: ink.dark, opacity: 0.1 }, ...edge } },
          ]
        : []),
    ],
  }
}

const overviewChartConfig = computed(() => netGstChart(monthlyGst.value))

/** The planning tab's chart: the longer closed-month history the fit was built on, when the payload carries it. */
const forecastChartConfig = computed(() => {
  const history = (taxForecast.value.history ?? []) as { month: string; net_gst: number }[]
  if (history.length < 2) return overviewChartConfig.value
  const pyByMonth = new Map(history.map((h) => [h.month, h.net_gst]))
  return netGstChart(history.map((h) => ({ month: h.month, net: h.net_gst, pyNet: pyByMonth.get(priorYearMonth(h.month)) ?? null })))
})

const overviewChartHint = computed(
  () => 'Closed months against the same month a year earlier. The dotted line and band are the forecast for the next three. The running month is left out.',
)

const legalStrip = computed<StatItem[]>(() => {
  const s = legalSummary.value
  const overdue = asNumber(s.overdue) ?? 0
  return [
    { label: 'Open matters', value: asNumber(s.open) ?? null, sublabel: 'On the legal case register' },
    { label: 'Demand under review', amount: asNumber(s.exposure) ?? null, sublabel: 'Exposure on the open matters' },
    { label: 'Provision held', amount: asNumber(s.provision) ?? null },
    { label: 'Paid under protest', amount: asNumber(s.paid_under_protest) ?? null },
    {
      label: 'Replies due soon',
      value: asNumber(s.due_soon) ?? null,
      sublabel: `${formatNumber(s.overdue)} past the statutory date`,
      tone: overdue > 0 ? 'neg' : undefined,
    },
  ]
})

const counterpartyFacts = computed(() => {
  const c = counterpartyRisk.value
  const row = (label: string, v: unknown, flag: boolean) => ({ label, value: formatNumber(asNumber(v)), alert: flag && (asNumber(v) ?? 0) > 0 })
  return [row('Active', c.active, false), row('Cancelled', c.cancelled, true), row('Suspended', c.suspended, true), row('Blocked', c.blocked, true)]
})

interface ExposureRow { label: string; figure: string; detail?: string; basis?: string; metric?: string; alert?: boolean }

/**
 * Amounts at stake. The IRN figure is given twice on purpose, each with the
 * label the payload supplies: the in-window count can be clean while older
 * invoices are still without one.
 */
const exposureRows = computed<ExposureRow[]>(() => {
  const ei = einvoiceStatus.value
  const ew = ewaybillStatus.value
  const win = ei.window?.start && ei.window?.end ? `${formatDate(ei.window.start)} to ${formatDate(ei.window.end)}` : null
  const pending = asNumber(ei.pending)
  const rows: ExposureRow[] = [
    {
      label: win ? `e-Invoices missing an IRN, ${win}` : 'e-Invoices missing an IRN',
      figure: pending == null ? NO_VALUE : `${formatNumber(pending)} of ${formatNumber(ei.total)}`,
      detail: `${formatCurrency(asNumber(ei.pending_value))}, Sec 122(1)`,
      metric: 'irn_missing',
      alert: (pending ?? 0) > 0,
    },
  ]
  const bl = ei.backlog
  if (bl) {
    const oldest = bl.oldest_posting_date ? `oldest posted ${formatDate(bl.oldest_posting_date)}` : null
    rows.push({
      label: 'IRN backlog (all time)',
      basis: bl.basis,
      figure: formatNumber(asNumber(bl.pending)),
      detail: [formatCurrency(asNumber(bl.pending_value)), oldest].filter(Boolean).join(', '),
      alert: (asNumber(bl.pending) ?? 0) > 0,
    })
  }
  const ewPending = asNumber(ew.pending)
  rows.push({
    label: `e-Waybills pending, invoices above ${formatCurrency(asNumber(einvoiceInfo.value.eway_bill_threshold_inr) ?? 50000)}`,
    figure: formatNumber(ewPending),
    metric: 'ewaybill_pending',
    alert: (ewPending ?? 0) > 0,
  })
  const atRisk = asNumber(itcHealth.value.at_risk_supplier_unfiled)
  rows.push({
    label: 'ITC at risk, supplier has not filed',
    figure: formatCurrency(atRisk),
    detail: `${formatNumber(itcHealth.value.at_risk_invoice_count)} invoices, Sec 16(2)(aa)`,
    metric: 'itc_at_risk',
    alert: (atRisk ?? 0) > 0,
  })
  rows.push({
    label: '2A/2B rows awaiting action',
    figure: formatNumber(asNumber(reconciliationScore.value.unactioned_count)),
    detail: reconciliationScore.value.data_through ? `Reconciled only to ${formatDate(reconciliationScore.value.data_through)}` : 'No 2A/2B data imported',
    metric: 'reconciliation_unactioned',
    alert: (asNumber(reconciliationScore.value.unactioned_count) ?? 0) > 0,
  })
  return rows
})

/** Every tab but Overview shows the server's brief in a banner; Overview carries its verdict in the hero. */
const currentBrief = computed<Brief | null>(() => {
  const brief = (tabBriefs.value as Record<string, Brief>)[activeTab.value] ?? null
  // The GST strip states the same figures the brief's detail lines list.
  return brief && activeTab.value === 'gst' ? { ...brief, details: undefined } : brief
})

const MATRIX_COLUMNS = ['reconciliation', 'filing', 'evidence', 'escalation'] as const

const DOT_LABELS: Record<string, string> = { filed: 'Filed', overdue: 'Overdue', pending: 'Not filed yet', notdue: 'Not due', unknown: NOT_MEASURED }

/** The e-invoice coverage target: the server's, else the 95% the Risk page also uses. */
const einvoiceTarget = computed(() => asNumber(einvoiceInfo.value.coverage_target_pct) ?? EINVOICE_COVERAGE_TARGET)
const einvoiceTone = (pct: number | null | undefined): StatItem['tone'] => {
  const r = rateEinvoice(pct, einvoiceTarget.value)
  return r.label === NOT_MEASURED ? undefined : r.severity === 'none' ? 'pos' : 'warn'
}

/** Where each tab's figures come from, and what they measure, for the IBCS page descriptor and source line. */
const TAB_SOURCES: Record<string, string[]> = {
  overview: ['ERPNext Sales Invoice', 'Purchase Invoice', 'GST Return Log', 'Tax action queue'],
  gst: ['ERPNext Sales Invoice', 'Purchase Invoice', 'GST Return Log', 'GSTR-2A/2B reconciliation'],
  compliance: ['GST Return Log', 'e-Invoice and e-Waybill records', 'GSTR-2A/2B reconciliation'],
  tds: ['ERPNext TDS entries', 'TDS challan register'],
  planning: ['ERPNext Sales Invoice', 'Purchase Invoice', 'Advance tax schedule (Income Tax Act, Sec 207)'],
  legal: ['JKM Tax Legal Case register'],
  customs: ['Bill of Entry', 'Purchase Invoice', 'GSTR-2A/2B reconciliation'],
  actions: ['Tax action queue'],
}
const shellMeasure = computed(() => {
  const cur = baseCurrency.value ?? ''
  const by: Record<string, string> = {
    overview: `Tax position in ${cur}`,
    gst: `Output GST, input credit and net GST in ${cur}`,
    compliance: 'Compliance coverage in % of eligible items',
    tds: `TDS deducted in ${cur}`,
    planning: `Effective GST rate in % and net GST in ${cur}`,
    legal: `Exposure in ${cur}`,
    customs: `Customs duty and reverse charge in ${cur}`,
    actions: `Exposure at stake in ${cur}`,
  }
  return (by[activeTab.value] ?? '').trim()
})
const shellPeriod = computed(() => {
  const p = fyContextLabel.value || gstPeriod.value || ''
  if (!p) return undefined
  return ['overview', 'planning'].includes(activeTab.value) ? `${p}, AC and FC` : `${p}, AC`
})
const sourceLine = computed(() => `Source: ${(TAB_SOURCES[activeTab.value] ?? []).join('; ')}. Retrieved ${formatDate(data.value?.generated_at)}.`)

const shellUnit = computed(() => `Company ledger, ${dateRangeOptions.find((o) => o.value === dateFilter.value)?.label ?? dateFilter.value}`)

/** Definitions printed under each tab, so a composite figure is never shown without its rule. */
const COMPLIANCE_RULE = 'Compliance health is a weighted score: e-invoice coverage 25, e-Waybill 15, filing 35, reconciliation 25.'
const EFFECTIVE_RATE_RULE = 'Effective rate is output GST divided by revenue before GST.'
const TAB_NOTES: Record<string, string> = {
  overview: `${COMPLIANCE_RULE} Net GST is output GST less input credit, closed months only.`,
  gst: `${EFFECTIVE_RATE_RULE} The latest month is to date.`,
  compliance: COMPLIANCE_RULE,
  planning: `${EFFECTIVE_RATE_RULE} The forecast is a straight-line trend on closed months, not a plan.`,
  tds: 'Share is a section\'s TDS divided by total TDS deducted.',
}

/** CGST and SGST (intra-state) against IGST (inter-state), closed months, stacked. */
const gstTaxMixConfig = computed<AxisChartConfig | null>(() => {
  const rows = gstSummary.value.filter((d: GstSummaryRow) => d.month < RUNNING_MONTH)
  if (rows.length < 2) return null
  return {
    data: rows.map((d: GstSummaryRow) => ({ month: formatMonth(d.month), 'CGST and SGST': (d.cgst ?? 0) + (d.sgst ?? 0), IGST: d.igst ?? 0 })),
    title: '',
    xAxis: { key: 'month', type: 'category' },
    yAxis: { title: `Output GST, ${baseCurrency.value ?? ''}`.trim() },
    stacked: true,
    series: [
      { name: 'CGST and SGST', type: 'bar', color: themeColor('--app-accent') },
      { name: 'IGST', type: 'bar', color: themeColor('--app-muted-fill') },
    ],
  }
})

/** Closed months that have a revenue figure for the same month a year earlier. */
const gstRevenueRows = computed(() =>
  gstSummary.value.filter((d: GstSummaryRow) => d.month < RUNNING_MONTH && d.total_revenue != null && d.py_revenue != null),
)

/** Revenue before GST: this year in front of the same month last year (IBCS overlapped columns). */
const gstRevenuePyConfig = computed<AxisChartConfig | null>(() => {
  const rows = gstRevenueRows.value
  if (rows.length < 2) return null
  return {
    data: rows.map((d: GstSummaryRow) => ({ month: formatMonth(d.month), 'Prior year': d.py_revenue, Revenue: d.total_revenue })),
    title: '',
    xAxis: { key: 'month', type: 'category' },
    yAxis: { title: `Revenue before GST, ${baseCurrency.value ?? ''}`.trim() },
    series: [
      { name: 'Prior year', type: 'bar', scenario: 'PY' },
      { name: 'Revenue', type: 'bar', scenario: 'AC', overlay: true },
    ],
  }
})

/** The signed gap to the same month last year, one bar a month: green above it, red below. */
const gstRevenueVarianceConfig = computed<AxisChartConfig | null>(() => {
  const rows = gstRevenueRows.value
  if (rows.length < 2) return null
  return {
    data: rows.map((d: GstSummaryRow) => ({ month: formatMonth(d.month), 'Change on prior year': (d.total_revenue ?? 0) - (d.py_revenue ?? 0) })),
    title: '',
    xAxis: { key: 'month', type: 'category' },
    yAxis: {},
    series: [{ name: 'Change on prior year', type: 'bar', variance: 'up-good' }],
  }
})

/** Reverse charge as a bridge: liability, the credit claimed against it, net cash, then the supplier-reported figure to compare. */
const rcmBridgeRows = computed<BridgeRow[]>(() => {
  const books = (rcmSummary.value.books ?? {}) as Record<string, unknown>
  const liability = asNumber(books.liability)
  const credit = asNumber(books.credit)
  const rows: BridgeRow[] = []
  if (liability != null) rows.push({ label: `Self-assessed liability, ${formatNumber(asNumber(books.invoices))} invoices`, kind: 'total', amount: liability })
  if (credit != null) rows.push({ label: 'Less matching input credit claimed', kind: 'step', direction: 'neutral', amount: -credit })
  return rows
})
/** The supplier-reported figure the books are compared with; it is a second total, not a step. */
const rcmReportedRows = computed<BridgeRow[]>(() => {
  const portal = (rcmSummary.value.portal ?? {}) as Record<string, unknown>
  const reported = portal.available ? asNumber(portal.tax) : undefined
  return reported != null ? [{ label: 'Reported as RCM by suppliers (GSTR-2A/2B)', kind: 'total', amount: reported }] : []
})
/** Both RCM panels measure against the larger of the two so lengths compare across them. */
const rcmScaleMax = computed(() =>
  Math.max(0, ...rcmBridgeRows.value.concat(rcmReportedRows.value).map((r) => Math.abs(r.amount ?? 0))),
)
</script>

<template>
  <IntelligenceDashboardShell
    :title="dashboardTitle(route.name)"
    :subtitle="fyContextLabel || 'GST, TDS, input credit, compliance and tax planning'"
    :unit="shellUnit"
    :measure="shellMeasure"
    :period="shellPeriod"
    :updated-at="data?.generated_at || ''"
    subject="tax data"
    permission-hint="Ask an administrator for tax dashboard access."
    :loading="loading"
    :refreshing="refreshing"
    :error="error"
    :is-permission-error="isPermissionError"
    :warming="warming"
    :not-implemented="notImplemented"
    :not-implemented-message="notImplementedMessage"
    :has-data="hasData"
    :kpi-count="activeTab === 'overview' ? overviewKpiCount : 4"
    @retry="retry"
  >
    <template #actions>
      <IntelligenceDateFilter v-model="dateFilter" :options="dateRangeOptions" />
      <RefreshButton :loading="refreshing" @click="reload" />
    </template>

    <div class="space-y-6 p-4 md:p-6">
      <div class="min-w-0 overflow-x-auto"><Tabs v-model="activeTabIndex" :tabs="tabs" /></div>

      <InsightBanner v-if="activeTab !== 'overview'" :brief="currentBrief" />

      <!-- Overview: what is owed, what is late, what a person must do first. -->
      <template v-if="activeTab === 'overview'">
        <OverviewTemplate
          :brief="overviewBrief"
          :as-of="data?.generated_at"
          :kpis="overviewStrip"
          :currency="baseCurrency"
          chart-title="Net GST by month"
          :chart-hint="overviewChartHint"
          :exceptions="overviewExceptions"
          :empty="overviewEmpty"
          :sources="TAB_SOURCES.overview"
          :footnote="TAB_NOTES.overview"
          :retrieved="data?.generated_at"
        >
          <template #empty>
            <OverviewEmptyState
              title="No tax activity in this range"
              text="There are no GST invoices, filing records or open tax actions to show. Choose a longer range, or check that returns are being logged."
              :steps="['Net GST by month', 'Filing status', 'Next due dates']"
            />
          </template>

          <template v-if="overviewChartConfig" #chart>
            <IntelligenceChart :config="overviewChartConfig" :value-format="(v) => formatMoney(v, baseCurrency, { compact: true })" class="h-64 lg:h-72" />
          </template>

          <template #panels>
            <section class="flex min-w-0 flex-col gap-3">
              <SectionHeader title="Filing status" variant="caption" :level="3" />
              <div class="min-w-0 flex-1 space-y-4 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <ul class="divide-y divide-outline-gray-1" aria-label="Current filing status by return type">
                  <li v-for="row in overviewFilingRows" :key="row.label" class="flex min-w-0 items-baseline gap-3 py-2 first:pt-0 last:pb-0">
                    <span class="w-24 shrink-0 text-sm font-medium text-ink-gray-8">{{ row.label }}</span>
                    <span class="tnum min-w-0 flex-1 text-sm text-ink-gray-8">{{ row.value }}</span>
                    <StatusDot :severity="row.severity" :label="row.status" class="shrink-0 text-sm" />
                  </li>
                </ul>

                <div v-if="gstr3bDots.length">
                  <h4 class="mb-2 text-sm font-medium text-ink-gray-8">GSTR-3B by month</h4>
                  <ul class="flex flex-wrap gap-1.5" aria-label="GSTR-3B filing status by month">
                    <li v-for="dot in gstr3bDots" :key="dot.key" class="flex flex-col items-center gap-1">
                      <span class="block h-4 w-7 rounded-sm" :class="dotStatusClass(dot.status)" aria-hidden="true" />
                      <span class="text-sm leading-none text-ink-gray-7" aria-hidden="true">{{ dot.label }}</span>
                      <span class="sr-only">{{ dot.label }}: {{ DOT_LABELS[dot.status] }}</span>
                    </li>
                  </ul>
                  <ul class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink-gray-7" aria-hidden="true">
                    <li v-for="(label, status) in DOT_LABELS" :key="status" class="flex items-center gap-1.5">
                      <span class="inline-block h-2 w-3 rounded-sm" :class="dotStatusClass(status)" />{{ label }}
                    </li>
                  </ul>
                </div>
              </div>
            </section>

            <section class="flex min-w-0 flex-col gap-3">
              <SectionHeader title="Next due dates" hint="Statutory dates not yet filed" variant="caption" :level="3" />
              <div class="min-w-0 flex-1 space-y-3 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <DateCalendar v-if="upcomingDue.length" :rows="upcomingDue" />
                <p v-else class="text-sm text-ink-gray-7">No statutory date is pending in this range.</p>
                <RouterLink :to="complianceTabLink" class="inline-flex min-h-6 items-center text-sm font-medium text-accent-strong underline underline-offset-2">Full calendar in Compliance</RouterLink>
              </div>
            </section>
          </template>
        </OverviewTemplate>
      </template>

      <!-- GST: what is owed, the credit that reduces it, and whether the returns support it. -->
      <template v-else-if="activeTab === 'gst'">
        <StatStrip :items="gstStrip" :currency="baseCurrency" />

        <p v-if="irnBasisNote" class="max-w-3xl text-sm text-ink-gray-7">{{ irnBasisNote }}</p>

        <section class="min-w-0 space-y-3">
          <SectionHeader :title="gstPeriod ? `Output GST by month, ${gstPeriod}` : 'Output GST by month'" variant="caption" :level="2" />
          <div v-if="gstSummary.length" class="space-y-2">
            <div class="min-w-0 overflow-x-auto rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <List
                :columns="['minmax(5.5rem,1fr)', 'minmax(6rem,1fr)', 'minmax(6rem,1fr)', 'minmax(6rem,1fr)', 'minmax(6.5rem,1fr)', '4.5rem']"
                class="min-w-[560px] whitespace-nowrap text-sm"
                aria-label="Monthly GST: CGST, SGST, IGST, total and effective rate on revenue"
              >
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Month</ListHeaderCell>
                  <ListHeaderCell class="justify-end">CGST</ListHeaderCell>
                  <ListHeaderCell class="justify-end">SGST</ListHeaderCell>
                  <ListHeaderCell class="justify-end">IGST</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Total</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Rate</ListHeaderCell>
                </ListHeader>
                <ListRows :items="gstTable.rows" row-key="month" v-slot="{ item: d, value }">
                  <ListRow :value="value" class="py-2">
                    <ListCell class="text-ink-gray-8">{{ monthLabel(d.month) }}<span v-if="d.month >= RUNNING_MONTH" class="text-ink-gray-6">, to date</span></ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCurrency(d.cgst) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCurrency(d.sgst) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCurrency(d.igst) }}</ListCell>
                    <ListCell class="tnum justify-end font-medium text-ink-gray-9">{{ formatCurrency(d.total) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ rateText(d.rate) }}</ListCell>
                  </ListRow>
                </ListRows>
                <ListRow class="bg-surface-gray-1 py-2 font-medium">
                  <ListCell class="text-ink-gray-9">{{ gstTable.ytd.month }}</ListCell>
                  <ListCell class="tnum justify-end text-ink-gray-9">{{ formatCurrency(gstTable.ytd.cgst) }}</ListCell>
                  <ListCell class="tnum justify-end text-ink-gray-9">{{ formatCurrency(gstTable.ytd.sgst) }}</ListCell>
                  <ListCell class="tnum justify-end text-ink-gray-9">{{ formatCurrency(gstTable.ytd.igst) }}</ListCell>
                  <ListCell class="tnum justify-end text-ink-gray-9">{{ formatCurrency(gstTable.ytd.total) }}</ListCell>
                  <ListCell class="tnum justify-end text-ink-gray-9">{{ rateText(gstTable.ytd.rate) }}</ListCell>
                </ListRow>
              </List>
            </div>
            <p class="text-sm text-ink-gray-7">
              {{ gstTable.ytd.rate == null ? 'Effective GST rate is not measured: there is no revenue before GST in this period.' : `Effective GST rate is ${rateText(gstTable.ytd.rate)} on revenue of ${formatCurrency(gstTable.ytd.revenue)}.` }}{{ gstRevenueTrend ? ` ${gstRevenueTrend}` : '' }}
            </p>
            <div v-if="gstTaxMixConfig || (gstRevenuePyConfig && gstRevenueVarianceConfig)" class="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div v-if="gstTaxMixConfig" class="min-w-0 space-y-2 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <h3 class="text-sm font-medium text-ink-gray-9">Output GST by month and tax type</h3>
                <IntelligenceChart :config="gstTaxMixConfig" :value-format="(v) => formatMoney(v, baseCurrency, { compact: true })" class="h-52 sm:h-64 lg:h-[26.5rem]" />
              </div>
              <div v-if="gstRevenuePyConfig && gstRevenueVarianceConfig" class="min-w-0 space-y-2 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <h3 class="text-sm font-medium text-ink-gray-9">Revenue before GST against the same month last year</h3>
                <IntelligenceChart :config="gstRevenuePyConfig" :value-format="(v) => formatMoney(v, baseCurrency, { compact: true })" class="h-52 sm:h-64" />
                <IntelligenceChart :config="gstRevenueVarianceConfig" :value-format="(v) => formatMoney(v, baseCurrency, { compact: true })" class="h-32 sm:h-40" />
              </div>
            </div>
          </div>
          <p v-else class="text-sm text-ink-gray-7">No GST data in this period.</p>
        </section>

        <div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section v-if="gstBridgeRows || gstBridgeGap" class="min-w-0 space-y-3">
            <SectionHeader title="Output GST to net GST payable" hint="At risk: input credit whose supplier has not filed" variant="caption" :level="2" />
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <WaterfallRows v-if="gstBridgeRows" :rows="gstBridgeRows" :currency="baseCurrency" total="Net GST payable" aria-label="Output GST to net GST payable" />
              <p v-else class="text-sm text-ink-gray-7">Net GST payable {{ NO_VALUE }}: the bridge is not drawn because {{ gstBridgeGap }} is missing from the payload.</p>
              <dl class="mt-3 space-y-1.5 border-t border-outline-gray-1 pt-3 text-sm">
                <div v-for="row in itcRows" :key="row.label" class="flex items-baseline justify-between gap-3">
                  <dt class="text-ink-gray-7">{{ row.label }}</dt>
                  <dd class="tnum font-medium text-ink-gray-9">{{ row.amount === undefined ? NO_VALUE : formatCurrency(row.amount) }}</dd>
                </div>
              </dl>
            </div>
          </section>

          <section class="min-w-0 space-y-3">
            <SectionHeader title="Returns and e-documents" hint="Share of each obligation completed" variant="caption" :level="2" />
            <ul class="min-w-0 space-y-4 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <li v-for="f in gstFilingRows" :key="f.key">
                <div class="flex items-center justify-between gap-3">
                  <h3 class="min-w-0 text-sm font-medium text-ink-gray-9">{{ f.title }}</h3>
                  <StatusDot :severity="f.severity" :label="f.chip" class="shrink-0 text-sm" />
                </div>
                <div
                  v-if="f.pct != null"
                  class="mt-2 h-2 overflow-hidden rounded-full bg-surface-gray-2"
                  role="img"
                  :aria-label="`${f.title}: ${formatPercent(f.pct)}`"
                >
                  <div class="h-2 bg-accent-strong" :style="{ width: `${Math.min(100, Math.max(0, f.pct))}%` }" />
                </div>
                <p class="mt-1 flex justify-between gap-3 text-sm text-ink-gray-7">
                  <span class="min-w-0">{{ f.note }}</span>
                  <span class="tnum shrink-0">{{ f.pct == null ? NO_VALUE : formatPercent(f.pct) }}</span>
                </p>
              </li>
            </ul>
          </section>
        </div>

        <div class="space-y-4">
          <details v-if="asNumber(reconciliationScore.total_count)" open class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <summary class="flex cursor-pointer list-none items-center justify-between gap-3">
              <h2 class="subhead">2A/2B reconciliation<span v-if="reconciliationScore.data_through" class="ml-2 text-sm font-normal text-ink-gray-7">Portal data through {{ formatDate(String(reconciliationScore.data_through)) }}</span></h2>
              <ChevronDown class="h-4 w-4 shrink-0 text-ink-gray-7 transition-transform [details[open]_&]:rotate-180" aria-hidden="true" />
            </summary>
            <div class="mt-4 min-w-0 space-y-3 border-t border-outline-gray-1 pt-4">
            <div class="overflow-x-auto">
              <List :columns="['minmax(0,1fr)', '5rem', '8rem']" class="min-w-[360px] text-sm" aria-label="2A/2B reconciliation by status">
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Status</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Rows</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Amount</ListHeaderCell>
                </ListHeader>
                <ListRows :items="reconTable" row-key="label" v-slot="{ item: r, value }">
                  <ListRow :value="value" class="py-2">
                    <ListCell><StatusDot :severity="(r.count ?? 0) > 0 ? r.severity : 'none'" :label="r.label" /></ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ formatNumber(r.count) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-8">{{ formatCurrency(r.amount) }}</ListCell>
                  </ListRow>
                </ListRows>
                <ListRow class="bg-surface-gray-1 py-2 font-medium">
                  <ListCell class="text-ink-gray-9">Total rows</ListCell>
                  <ListCell class="tnum justify-end text-ink-gray-9">{{ formatNumber(reconciliationScore.total_count) }}</ListCell>
                  <ListCell class="justify-end text-ink-gray-7">{{ NO_VALUE }}</ListCell>
                </ListRow>
              </List>
            </div>
            <p class="text-sm text-ink-gray-7">
              {{ formatNumber(reconciliationScore.unactioned_count) }} rows still need a decision.
            </p>
          </div>
        </details>

        <details open class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
          <summary class="flex cursor-pointer list-none items-center justify-between gap-3">
            <h2 class="subhead">{{ hsnSummary.length ? `HSN summary, top ${hsnSummary.length} by revenue` : 'HSN summary' }}</h2>
            <ChevronDown class="h-4 w-4 shrink-0 text-ink-gray-7 transition-transform [details[open]_&]:rotate-180" aria-hidden="true" />
          </summary>
          <div class="mt-4 min-w-0 space-y-3 border-t border-outline-gray-1 pt-4">
            <p v-if="!hsnSummary.length" class="text-sm text-ink-gray-7">No HSN data in this period.</p>
            <div v-else class="overflow-x-auto">
              <List
                :columns="['minmax(6rem,1fr)', 'minmax(7rem,1.2fr)', 'minmax(7rem,1fr)', '5rem', '5rem']"
                class="min-w-[520px] text-sm"
                aria-label="HSN summary by revenue. Select a row to list its invoices."
              >
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>HSN code</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Revenue before GST</ListHeaderCell>
                  <ListHeaderCell class="justify-end">GST charged</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Rate</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Invoices</ListHeaderCell>
                </ListHeader>
                <ListRows :items="hsnSummary" row-key="hsn_code" v-slot="{ item: hsn, value }">
                  <ListRow :value="value" class="py-2" @click="openHsnDrillDown(hsn)">
                    <ListCell>
                      <button type="button" class="font-medium text-ink-gray-8 underline underline-offset-2" @click.stop="openHsnDrillDown(hsn)">{{ hsn.hsn_code || NO_VALUE }}</button>
                    </ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCurrency(hsn.revenue) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ formatCurrency(hsn.actual_gst) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ formatPercent(hsn.effective_gst_rate) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">{{ formatNumber(hsn.invoice_count) }}</ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>
          </div>
        </details>
        </div>
      </template>

      <!-- Compliance: coverage per area, the exposures behind it, and what is still unmatched. -->
      <template v-else-if="activeTab === 'compliance'">
        <AttentionList
          v-if="complianceAlerts.length"
          :items="complianceAlerts"
          title="Compliance exceptions"
          :level="2"
        />

        <div v-if="complianceMatrixGroups.length" class="grid grid-cols-1 items-start gap-6 lg:grid-cols-2 lg:[&>section:last-child:nth-child(odd)]:col-span-2">
          <!-- One table per unit: a column of percentages, a column of counts and a column of
               rupees can never be read down, so each unit gets its own. -->
          <section class="min-w-0 space-y-3">
            <SectionHeader title="Status by tax area" hint="Open counts queued actions; a problem showing none has no owner yet" variant="caption" :level="2" />
            <div class="min-w-0 overflow-x-auto rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <List
                :columns="['minmax(5rem,1fr)', '8rem', '3.5rem', 'minmax(6rem,1fr)']"
                class="list-row-px-3 min-w-[400px] text-sm"
                aria-label="Control status by tax area"
              >
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Area</ListHeaderCell>
                  <ListHeaderCell>Status</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Open</ListHeaderCell>
                  <ListHeaderCell class="justify-end">At stake</ListHeaderCell>
                </ListHeader>
                <ListRows :items="complianceMatrix" row-key="area" v-slot="{ item: row, value }">
                  <ListRow :value="value" class="py-2">
                    <ListCell class="font-medium text-ink-gray-8">{{ row.area }}</ListCell>
                    <ListCell><StatusDot :severity="matrixSeverity(row.status)" :label="matrixStatusLabel(row.status)" /></ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-9">{{ formatNumber(row.open_actions) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-9">{{ asNumber(row.exposure) == null ? NO_VALUE : formatCurrency(asNumber(row.exposure)) }}</ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>
          </section>

          <section v-for="g in complianceMatrixGroups" :key="g.unit" class="min-w-0 space-y-3">
            <SectionHeader :title="g.label" variant="caption" :level="2" />
            <div class="min-w-0 overflow-x-auto rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <List
                :columns="['minmax(8rem,10rem)', 'minmax(5.5rem,9rem)', '7rem', 'minmax(7rem,1fr)']"
                class="list-row-px-3 min-w-[480px] text-sm"
                :aria-label="`Compliance measures reported as ${g.label.toLowerCase()}`"
              >
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Area</ListHeaderCell>
                  <ListHeaderCell>Measure</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Value</ListHeaderCell>
                  <ListHeaderCell>Note</ListHeaderCell>
                </ListHeader>
                <ListRows :items="g.rows" row-key="id" v-slot="{ item: r, value }">
                  <ListRow :value="value" class="items-start py-2">
                    <ListCell class="font-medium text-ink-gray-8">{{ r.area }}</ListCell>
                    <ListCell class="text-ink-gray-7">{{ r.measure_label }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-9">{{ matrixUnitText(g, r) }}</ListCell>
                    <ListCell class="text-ink-gray-7">{{ r.note }}</ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>
          </section>
        </div>

        <section v-else class="min-w-0 space-y-3">
          <SectionHeader title="Coverage by tax area" hint="Each cell states its own unit: percent, rows or amount" variant="caption" :level="2" />
          <div class="min-w-0 overflow-x-auto rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <List
              :columns="['minmax(7rem,1fr)', '9rem', 'repeat(4,minmax(8rem,1fr))', '5rem']"
              class="list-row-px-3 min-w-[1000px] text-sm"
              aria-label="Control status by tax area"
            >
              <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                <ListHeaderCell>Area</ListHeaderCell>
                <ListHeaderCell>Status</ListHeaderCell>
                <ListHeaderCell>Reconciliation</ListHeaderCell>
                <ListHeaderCell>Filing</ListHeaderCell>
                <ListHeaderCell>Evidence</ListHeaderCell>
                <ListHeaderCell>Escalates to</ListHeaderCell>
                <ListHeaderCell class="justify-end">Open</ListHeaderCell>
              </ListHeader>
              <ListRows :items="complianceMatrix" row-key="area" v-slot="{ item: row, value }">
                <ListRow :value="value" class="items-start py-2.5">
                  <ListCell class="font-medium text-ink-gray-8">{{ row.area }}</ListCell>
                  <ListCell><StatusDot :severity="matrixSeverity(row.status)" :label="matrixStatusLabel(row.status)" /></ListCell>
                  <ListCell v-for="cell in MATRIX_COLUMNS" :key="cell">
                    <div class="min-w-0 text-ink-gray-9">
                      {{ matrixCell(row, cell).value === null ? 'Not measured' : matrixCellText(row, cell) }}
                      <p v-if="matrixCell(row, cell).note" class="mt-0.5 text-sm text-ink-gray-7">{{ matrixCell(row, cell).note }}</p>
                    </div>
                  </ListCell>
                  <ListCell class="tnum justify-end text-ink-gray-9">
                    <div class="min-w-0 text-right">
                      {{ formatNumber(row.open_actions) }}
                      <p v-if="(asNumber(row.exposure) ?? 0) > 0" class="mt-0.5 text-sm text-ink-gray-7">{{ formatCurrency(asNumber(row.exposure)) }}</p>
                    </div>
                  </ListCell>
                </ListRow>
              </ListRows>
            </List>
          </div>
        </section>

        <!-- Amounts at stake and the provision each arises under. Both IRN
             windows appear: the period count can be clean while older
             invoices are still without one. -->
        <div class="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
        <div class="min-w-0 space-y-6">
        <section class="min-w-0 space-y-3">
          <SectionHeader title="Quantified exposure" hint="Amount at stake and the provision it arises under" variant="caption" :level="2" />
          <ul class="min-w-0 divide-y divide-outline-gray-1 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <li v-for="row in capped(exposureRows, 'exposure')" :key="row.label">
              <component
                :is="row.metric ? 'button' : 'div'"
                :type="row.metric ? 'button' : undefined"
                class="flex w-full min-w-0 items-start justify-between gap-4 py-3 text-left"
                :class="row.metric ? 'hover:bg-accent-soft' : ''"
                @click="row.metric && drillDown.open(TAX_ENDPOINT, row.label, { metric: row.metric, period: dateFilter })"
              >
                <span class="min-w-0">
                  <span class="block break-words text-sm font-medium text-ink-gray-9">{{ row.label }}</span>
                  <span v-if="row.basis" class="mt-0.5 block break-words text-sm text-ink-gray-7">{{ row.basis }}</span>
                </span>
                <span class="shrink-0 text-right">
                  <span class="tnum block text-sm font-semibold" :class="row.alert ? 'text-neg' : 'text-ink-gray-9'">{{ row.figure }}</span>
                  <span v-if="row.detail" class="tnum block text-sm text-ink-gray-7">{{ row.detail }}</span>
                </span>
              </component>
            </li>
          </ul>
          <button
            v-if="exposureRows.length > 5"
            type="button"
            class="text-sm font-medium text-accent-strong underline underline-offset-2"
            @click="toggleExpanded('exposure')"
          >{{ expanded.exposure ? 'Show fewer' : `Show all ${exposureRows.length}` }}</button>
        </section>

        <!-- The detail below is evidence for the rows above, so it starts open. -->
        <details open class="group min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
          <summary class="flex cursor-pointer list-none items-center justify-between gap-3">
            <h2 class="subhead">Counterparty GSTIN registry<span v-if="asNumber(counterpartyRisk.registry_total) != null" class="ml-2 text-sm font-normal text-ink-gray-7">{{ formatNumber(asNumber(counterpartyRisk.registry_total)) }} tracked</span></h2>
            <ChevronDown class="h-4 w-4 shrink-0 text-ink-gray-7 transition-transform [details[open]_&]:rotate-180" aria-hidden="true" />
          </summary>
          <div class="mt-4 border-t border-outline-gray-1 pt-4">
            <dl class="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <div v-for="r in counterpartyFacts" :key="r.label">
                <dt class="text-sm text-ink-gray-7">{{ r.label }}</dt>
                <dd class="tnum text-lg font-semibold" :class="r.alert ? 'text-neg' : 'text-ink-gray-9'">{{ r.value }}</dd>
              </div>
            </dl>
            <p class="mt-3 text-sm text-ink-gray-7">
              <template v-if="(counterpartyRisk.transacted_at_risk_parties ?? 0) > 0">
                {{ formatNumber(counterpartyRisk.transacted_at_risk_parties) }} of these were transacted with in this period, worth
                {{ formatCurrency(asNumber(counterpartyRisk.transacted_at_risk_value)) }}.
              </template>
              <template v-else>
                None of the cancelled, suspended or blocked registrations were transacted with in this period.
              </template>
            </p>
          </div>
        </details>
        <details v-if="compliancePulse.available" open class="group min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
          <summary class="flex cursor-pointer list-none items-center justify-between gap-3">
            <h2 class="subhead">Open action readiness<span class="ml-2 text-sm font-normal text-ink-gray-7">{{ formatNumber(compliancePulse.open_items) }} open items</span></h2>
            <ChevronDown class="h-4 w-4 shrink-0 text-ink-gray-7 transition-transform [details[open]_&]:rotate-180" aria-hidden="true" />
          </summary>
          <div class="mt-4 border-t border-outline-gray-1">
            <ul class="divide-y divide-outline-gray-1">
              <li v-for="p in pulseBreakdown" :key="p.label" class="flex items-baseline justify-between gap-3 py-2 text-sm">
                <StatusDot :severity="p.severity" :label="p.label" />
                <span class="tnum text-ink-gray-9">
                  <span class="font-semibold">{{ p.value }}</span>
                  <span v-if="p.pct !== undefined" class="ml-2 text-ink-gray-7">{{ formatPercent(p.pct) }}</span>
                </span>
              </li>
            </ul>
            <p v-if="(asNumber(compliancePulse.without_evidence) ?? 0) > 0" class="py-3 text-sm text-ink-gray-7">
              {{ formatNumber(compliancePulse.without_evidence) }} open items have no evidence attached.
            </p>
          </div>
        </details>
        </div>
        <details open class="group min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
          <summary class="flex cursor-pointer list-none items-center justify-between gap-3">
            <h2 class="subhead">Reconciliation control<span class="ml-2 text-sm font-normal text-ink-gray-7">Each stream matched before the period closes</span></h2>
            <ChevronDown class="h-4 w-4 shrink-0 text-ink-gray-7 transition-transform [details[open]_&]:rotate-180" aria-hidden="true" />
          </summary>
          <div class="mt-4 space-y-4 border-t border-outline-gray-1 pt-4">
            <LaneTrack
              v-for="lane in reconciliationLanes"
              :key="lane.key"
              :label="lane.label"
              :matched="lane.matched"
              :pending="lane.pending"
              :issue="lane.issue"
              :total="lane.total"
              :note="lane.note"
            />
            <p class="text-sm text-ink-gray-7">
              A GST period is closed when each stream is reconciled, the payment is made where one is due, and the evidence is attached. Filing the return alone does not close it.
            </p>
          </div>
        </details>
        </div>

        <details v-if="complianceCalendar.length" open class="group min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
          <summary class="flex cursor-pointer list-none items-center justify-between gap-3">
            <h2 class="subhead">Compliance calendar<span class="ml-2 text-sm font-normal text-ink-gray-7">{{ complianceCalendar.length }} statutory dates</span></h2>
            <ChevronDown class="h-4 w-4 shrink-0 text-ink-gray-7 transition-transform [details[open]_&]:rotate-180" aria-hidden="true" />
          </summary>
          <div class="mt-4 space-y-3 border-t border-outline-gray-1 pt-4">
            <DateCalendar :rows="capped(complianceCalendar, 'calendar')" />
            <button
              v-if="complianceCalendar.length > 5"
              type="button"
              class="text-sm font-medium text-accent-strong underline underline-offset-2"
              @click="toggleExpanded('calendar')"
            >{{ expanded.calendar ? 'Show fewer' : `Show all ${complianceCalendar.length}` }}</button>
          </div>
        </details>

      </template>

      <!-- TDS and TCS -->
      <template v-else-if="activeTab === 'tds'">
        <StatStrip :items="tdsStrip" :currency="baseCurrency" />

        <AttentionList v-if="tabAttention.tds.length" :items="tabAttention.tds" title="Needs attention" :level="2" />

        <div class="grid grid-cols-1 gap-6" :class="tdsBarConfig ? 'lg:grid-cols-2' : ''">
          <section class="min-w-0 space-y-3">
            <SectionHeader
              :title="tdsHasSections ? 'TDS deducted by section' : 'TDS deducted by account head'"
              :hint="tdsHasSections ? undefined : 'Name the GL heads per section (194C, 194J) to attribute rates and thresholds'"
              variant="caption"
              :level="2"
            />
            <p v-if="!(tdsSummary.payable_by_section || []).length" class="text-sm text-ink-gray-7">No TDS deducted in this period.</p>
            <div v-else class="min-w-0 overflow-x-auto rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <List
                :columns="tdsHasSections ? ['5rem', 'minmax(0,1fr)', '4.5rem', '8rem', '5rem'] : ['minmax(0,1fr)', '8rem', '5rem']"
                class="min-w-[420px] text-sm"
                :aria-label="tdsHasSections ? 'TDS deducted by section' : 'TDS deducted by account head'"
              >
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell v-if="tdsHasSections">Section</ListHeaderCell>
                  <ListHeaderCell>{{ tdsHasSections ? 'Nature of payment' : 'Account head' }}</ListHeaderCell>
                  <ListHeaderCell v-if="tdsHasSections" class="justify-end">Rate</ListHeaderCell>
                  <ListHeaderCell class="justify-end">TDS</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Share</ListHeaderCell>
                </ListHeader>
                <ListRows :items="(tdsSummary.payable_by_section || [])" row-key="section" v-slot="{ item: sec, value }">
                  <ListRow :value="value" class="py-2">
                    <ListCell v-if="tdsHasSections" class="font-medium text-ink-gray-8">{{ sec.section_code || NO_VALUE }}</ListCell>
                    <ListCell class="text-ink-gray-7">{{ sec.description || sec.section }}</ListCell>
                    <ListCell v-if="tdsHasSections" class="tnum justify-end text-ink-gray-7">{{ formatPercent(sec.rate_pct) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-8">{{ formatCurrency(sec.amount) }}</ListCell>
                    <ListCell class="tnum justify-end text-ink-gray-7">
                      {{ formatPercent(tdsSummary.total_payable > 0 ? (sec.amount / tdsSummary.total_payable) * 100 : null) }}
                    </ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>
          </section>

          <section v-if="tdsBarConfig" class="min-w-0 space-y-3">
            <SectionHeader title="TDS by section, largest first" variant="caption" :level="2" />
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <IntelligenceChart :config="tdsBarConfig" :value-format="(v) => formatMoney(v, baseCurrency, { compact: true })" class="h-52 sm:h-64 lg:h-72" />
            </div>
          </section>
        </div>

        <section v-if="tdsChallans.rows.length" class="min-w-0 space-y-3">
          <SectionHeader title="TDS challans by period" variant="caption" :level="2" />
          <div class="min-w-0 overflow-x-auto rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <List :columns="['9rem', '9rem', '9rem', 'minmax(0,1fr)']" class="min-w-[520px] text-sm" aria-label="TDS challans by period">
              <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                <ListHeaderCell>Period</ListHeaderCell>
                <ListHeaderCell>Due date</ListHeaderCell>
                <ListHeaderCell class="justify-end">Amount</ListHeaderCell>
                <ListHeaderCell>Status</ListHeaderCell>
              </ListHeader>
              <ListRows :items="tdsChallans.rows" row-key="period" v-slot="{ item: p, value }">
                <ListRow :value="value" class="py-2">
                  <ListCell class="text-ink-gray-8">{{ p.period }}</ListCell>
                  <ListCell class="text-ink-gray-7">{{ formatDate(p.due_date) }}</ListCell>
                  <ListCell class="tnum justify-end text-ink-gray-8">{{ formatCurrency(p.amount) }}</ListCell>
                  <ListCell>
                    <StatusDot v-if="p.overdue" severity="critical" label="Overdue" />
                    <span v-else class="text-ink-gray-7">Upcoming</span>
                  </ListCell>
                </ListRow>
              </ListRows>
              <ListRow class="bg-surface-gray-1 py-2 font-medium">
                <ListCell class="col-span-2 text-ink-gray-9">Total</ListCell>
                <ListCell class="tnum justify-end text-ink-gray-9">{{ formatCurrency(tdsChallans.total) }}</ListCell>
              </ListRow>
            </List>
          </div>
        </section>

      </template>

      <!-- Income tax planning -->
      <template v-else-if="activeTab === 'planning'">
        <StatStrip :items="planningStrip" :currency="baseCurrency" />

        <div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section class="min-w-0 space-y-3">
            <SectionHeader title="Effective GST rate by month" hint="Output GST divided by revenue before GST" variant="caption" :level="2" />
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <IntelligenceChart v-if="effectiveRateTrendConfig" :config="effectiveRateTrendConfig" :value-format="(v) => rateText(v, 2)" class="h-52 sm:h-64 lg:h-72" />
              <p v-else class="text-sm text-ink-gray-7">No monthly GST in this period.</p>
              <List
                v-if="effectiveRateTrendConfig"
                class="sr-only"
                :columns="['1fr', '1fr']"
                aria-label="Effective GST rate by month"
              >
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Month</ListHeaderCell>
                  <ListHeaderCell>Effective rate</ListHeaderCell>
                </ListHeader>
                <ListRows :items="gstTable.rows" row-key="month" v-slot="{ item: d, value }">
                  <ListRow :value="value">
                    <ListCell>{{ d.month }}</ListCell>
                    <ListCell>{{ rateText(d.rate, 2) }}</ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>
          </section>

          <section class="min-w-0 space-y-3">
            <SectionHeader title="Net GST: closed months and forecast for the next 3" variant="caption" :level="2" />
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <IntelligenceChart v-if="forecastChartConfig" :config="forecastChartConfig" :value-format="(v) => formatMoney(v, baseCurrency, { compact: true })" class="h-52 sm:h-64 lg:h-72" />
              <p v-else class="text-sm text-ink-gray-7">Not enough history to forecast.</p>
              <List
                v-if="forecastChartConfig"
                class="sr-only"
                :columns="['1fr', '1fr']"
                aria-label="GST forecast: predicted net GST by period"
              >
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Period</ListHeaderCell>
                  <ListHeaderCell>Predicted net GST</ListHeaderCell>
                </ListHeader>
                <ListRows :items="((taxForecast.forecast ?? []) as TaxForecastRow[])" row-key="month_offset" v-slot="{ item: f, value }">
                  <ListRow :value="value">
                    <ListCell>{{ formatMonth(forecastMonth(f)) }}</ListCell>
                    <ListCell>{{ formatCurrency(f.projected_net_gst) }}</ListCell>
                  </ListRow>
                </ListRows>
              </List>
              <p v-if="taxForecast.note" class="mt-2 text-sm text-ink-gray-7">{{ taxForecast.note }}</p>
            </div>
          </section>
        </div>

        <section class="min-w-0 space-y-3">
          <SectionHeader title="Advance tax schedule" hint="Sec 207/208: due when liability is Rs 10,000 or more" variant="caption" :level="2" />
          <p v-if="!advanceTaxSchedule.length" class="text-sm text-ink-gray-7">No schedule available.</p>
          <div v-else class="min-w-0 overflow-x-auto rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <List :columns="['9rem', '9rem', '8rem', 'minmax(0,1fr)']" class="min-w-[560px] text-sm" aria-label="Advance tax instalments">
              <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                <ListHeaderCell>Instalment</ListHeaderCell>
                <ListHeaderCell>Due date</ListHeaderCell>
                <ListHeaderCell class="justify-end">Cumulative</ListHeaderCell>
                <ListHeaderCell>Note</ListHeaderCell>
              </ListHeader>
              <ListRows :items="advanceTaxSchedule" row-key="label" v-slot="{ item: inst, value }">
                <ListRow :value="value" class="py-2">
                  <ListCell class="font-medium text-ink-gray-8">{{ inst.label }}</ListCell>
                  <ListCell class="text-ink-gray-7">{{ formatDate(inst.due_date) }}</ListCell>
                  <ListCell class="tnum justify-end text-ink-gray-8">{{ fmtPct(inst.cumulative_pct, 0) }}</ListCell>
                  <ListCell class="text-ink-gray-7">{{ inst.note }}</ListCell>
                </ListRow>
              </ListRows>
            </List>
          </div>
          <p class="text-sm text-ink-gray-7">
            Late payment carries 1% a month interest (Sec 234B/234C). Presumptive taxpayers (44AD/44ADA) pay the entire tax by 15 March.
          </p>
        </section>
      </template>

      <!-- Notices and legal: backed by the JKM Tax Legal Case register. An empty
           register is stated as such, never rendered as a healthy zero. -->
      <template v-else-if="activeTab === 'legal'">
        <StatStrip :items="legalStrip" :currency="baseCurrency" />

        <AttentionList v-if="tabAttention.legal.length" :items="tabAttention.legal" title="Needs attention" :level="2" />

        <section class="min-w-0 space-y-3">
          <SectionHeader title="Notice, demand and legal case register" hint="One record per matter, with authority, exposure and closure" variant="caption" :level="2">
            <template #actions>
              <Button v-if="legalRows.length" variant="subtle" size="sm" @click="openLegalDrillDown()">Open register</Button>
            </template>
          </SectionHeader>

          <div v-if="legalRows.length" class="min-w-0 overflow-x-auto rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <List
              :columns="['minmax(14rem,2fr)', 'minmax(8rem,1fr)', '8rem', 'minmax(8rem,1fr)', '7rem']"
              class="min-w-[720px] text-sm"
              aria-label="Legal and statutory matters on the register"
            >
              <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                <ListHeaderCell>Matter</ListHeaderCell>
                <ListHeaderCell>Authority</ListHeaderCell>
                <ListHeaderCell class="justify-end">Exposure</ListHeaderCell>
                <ListHeaderCell>Stage</ListHeaderCell>
                <ListHeaderCell>Next deadline</ListHeaderCell>
              </ListHeader>
              <ListRows :items="legalRows" row-key="name" v-slot="{ item: c, value }">
                <ListRow :value="value" class="py-3">
                  <ListCell>
                    <div class="min-w-0">
                      <p class="font-medium text-ink-gray-8">{{ c.title }}</p>
                      <p class="mt-0.5 text-sm text-ink-gray-7">{{ c.case_type }}</p>
                    </div>
                  </ListCell>
                  <ListCell class="text-ink-gray-7">{{ c.authority || NO_VALUE }}</ListCell>
                  <ListCell class="tnum justify-end text-ink-gray-8">{{ formatCurrency(asNumber(c.exposure)) }}</ListCell>
                  <ListCell><StatusDot :severity="legalSeverity(c)" :label="c.stage || c.status" /></ListCell>
                  <ListCell class="whitespace-nowrap text-ink-gray-7">
                    <template v-if="legalDeadline(c)">{{ legalDeadline(c)!.label }} {{ formatDate(legalDeadline(c)!.date) }}<span v-if="legalDeadline(c)!.note" :class="c.overdue ? 'font-medium text-neg' : ''">, {{ legalDeadline(c)!.note }}</span></template>
                    <template v-else>Not dated</template>
                  </ListCell>
                </ListRow>
              </ListRows>
            </List>
          </div>
          <div v-else class="min-w-0 space-y-1 rounded-lg border border-dashed border-outline-gray-2 p-4 md:p-6">
            <p class="text-sm font-medium text-ink-gray-9">No matter on the register</p>
            <p class="text-sm text-ink-gray-7">
              This reports the JKM Tax Legal Case register, not an absence of correspondence. A notice, demand, assessment or hearing appears here once it is entered with its authority reference, statutory reply date, exposure and owner.
            </p>
          </div>
        </section>

        <section v-if="legalCalendar.length" class="min-w-0 space-y-3">
          <SectionHeader title="Response and hearing calendar" variant="caption" :level="2" />
          <div class="min-w-0 space-y-3 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <DateCalendar :rows="capped(legalCalendar, 'legalCalendar')" />
            <button
              v-if="legalCalendar.length > 5"
              type="button"
              class="text-sm font-medium text-accent-strong underline underline-offset-2"
              @click="toggleExpanded('legalCalendar')"
            >{{ expanded.legalCalendar ? 'Show fewer' : `Show all ${legalCalendar.length}` }}</button>
          </div>
        </section>

        <p class="max-w-3xl text-sm text-ink-gray-7">
          A departmental demand does not become a payable here. Its amount, stage, advisor view, payment or stay status and the management decision are recorded separately, so a disputed claim is never silently booked as a liability.
        </p>
      </template>

      <!-- Customs: Bills of Entry and the reverse-charge comparison. -->
      <template v-else-if="activeTab === 'customs'">
        <StatStrip :items="customsStrip" :currency="baseCurrency" />

        <AttentionList v-if="tabAttention.customs.length" :items="tabAttention.customs" title="Needs attention" :level="2" />

        <!-- Liability and credit are two ledger facts: the bridge shows each step, so an
             ineligible self-assessment is not lost in a single net figure. -->
        <section class="min-w-0 space-y-3">
          <SectionHeader title="Reverse charge: books against portal" hint="What we self-assessed, against what suppliers reported" variant="caption" :level="2" />
          <div class="min-w-0 space-y-3 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <WaterfallRows v-if="rcmBridgeRows.length" :rows="rcmBridgeRows" :currency="baseCurrency" total="Net cash impact" :scale-max="rcmScaleMax" aria-label="Reverse charge liability, input credit and net cash impact" />
            <p v-else class="text-sm text-ink-gray-7">No reverse-charge activity in this period.</p>
            <WaterfallRows v-if="rcmBridgeRows.length && rcmReportedRows.length" :rows="rcmReportedRows" :currency="baseCurrency" :scale-max="rcmScaleMax" aria-label="Reverse charge reported by suppliers" />
            <p v-if="customsSummary.note" class="text-sm text-ink-gray-7">{{ customsSummary.note }}</p>
          </div>
        </section>
      </template>

      <!-- Action Queue: the one place the queue is shown in full. -->
      <template v-else-if="activeTab === 'actions'">
        <StatStrip :items="actionsStrip" :currency="baseCurrency" />

        <section v-if="queueRows.length" class="min-w-0 space-y-3">
          <SectionHeader
            title="Open actions"
            :hint="queueHint"
            variant="caption"
            :level="2"
          />
          <ul class="min-w-0 divide-y divide-outline-gray-1 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <li v-for="row in capped(queueRows, 'queue')" :key="row.name" class="space-y-2 py-4 first:pt-0 last:pb-0">
              <div class="flex flex-wrap items-start justify-between gap-3">
                <div class="min-w-0">
                  <p v-if="row.area_label" class="text-sm text-ink-gray-7">{{ row.area_label }}</p>
                  <h3 class="mt-0.5 flex items-start gap-2 text-base font-medium text-ink-gray-9">
                    <StatusDot :severity="row.overdue ? 'critical' : (row.severity || prioritySeverity(row.priority))" dot-only class="mt-2" />
                    <span class="min-w-0 break-words">{{ tidyMoney(row.title) }}</span>
                  </h3>
                </div>
                <p class="tnum shrink-0 text-right text-lg font-semibold text-ink-gray-9">
                  {{ formatCurrency(asNumber(row.exposure)) }}
                  <span class="block text-sm font-normal text-ink-gray-7">at stake</span>
                </p>
              </div>
              <p v-if="readerText(row.rationale)" class="max-w-3xl text-sm text-ink-gray-7">{{ readerText(row.rationale) }}</p>
              <p v-if="readerText(row.steps)" class="max-w-3xl whitespace-pre-line text-sm text-ink-gray-7">{{ readerText(row.steps) }}</p>
              <dl class="grid grid-cols-2 gap-x-6 gap-y-2 pt-1 text-sm sm:grid-cols-4">
                <div class="min-w-0">
                  <dt class="text-ink-gray-7">Owner function</dt>
                  <dd class="text-ink-gray-9">{{ row.owner_role || 'Not set' }}</dd>
                </div>
                <div class="min-w-0">
                  <dt class="text-ink-gray-7">Assigned to</dt>
                  <dd class="break-words text-ink-gray-9">{{ row.assigned_to || 'Not yet assigned' }}</dd>
                </div>
                <div class="min-w-0">
                  <dt class="text-ink-gray-7">Due</dt>
                  <dd class="tnum" :class="row.overdue ? 'text-neg' : 'text-ink-gray-9'">
                    {{ formatDate(row.due_date) }}<template v-if="row.overdue && row.due_in_days != null">, {{ fmtDays(Math.abs(row.due_in_days)) }} late</template>
                  </dd>
                </div>
                <div class="min-w-0">
                  <dt class="text-ink-gray-7">Open for</dt>
                  <dd class="tnum text-ink-gray-9">{{ fmtDays(row.age_days) }}</dd>
                </div>
              </dl>
            </li>
          </ul>
          <button
            v-if="queueRows.length > 5"
            type="button"
            class="text-sm font-medium text-accent-strong underline underline-offset-2"
            @click="toggleExpanded('queue')"
          >{{ expanded.queue ? 'Show fewer' : `Show all ${queueRows.length}` }}</button>
        </section>
        <section v-else class="min-w-0 rounded-lg border border-dashed border-outline-gray-2 p-4 md:p-6">
          <p class="text-sm font-medium text-ink-gray-9">No open tax exception</p>
          <p class="mt-1 text-sm text-ink-gray-7">The detectors scan the whole ledger weekly, so this is a clear board, not an empty window.</p>
        </section>

        <AttentionList v-if="tabAttention.actions.length" :items="tabAttention.actions" title="PAN exceptions on deducted suppliers" :level="2" />
      </template>
      <footer v-if="activeTab !== 'overview'" class="flex flex-col gap-1 text-sm text-ink-gray-7">
        <p class="tnum">{{ sourceLine }}</p>
        <p v-if="TAB_NOTES[activeTab]">{{ TAB_NOTES[activeTab] }}</p>
      </footer>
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
</template>
