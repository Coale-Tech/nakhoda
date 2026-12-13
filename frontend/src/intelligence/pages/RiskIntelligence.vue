<script setup lang="ts">
defineOptions({ name: 'RiskIntelligence' })
import { ref, computed } from 'vue'
import { useRoute } from 'vue-router'
import { Button, Tabs } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { useDrillDown } from '../composables/useDrillDown'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import { dashboardTitle } from '../helpers/dashboards'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import KpiCard from '../components/KpiCard.vue'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import LedgerAnomalies from '../components/LedgerAnomalies.vue'
import SectionHeader from '../components/SectionHeader.vue'
import InsightBanner from '../components/InsightBanner.vue'
import AttentionList, { type AttentionItem } from '../components/AttentionList.vue'
import StatusDot from '../components/StatusDot.vue'
import type { Brief } from '../components/TabBrief.vue'
import RefreshButton from '../components/RefreshButton.vue'
import StatStrip, { type StatItem } from '../components/StatStrip.vue'
import IntelligenceChart from '../components/IntelligenceChart.vue'
import ShowAllRow from '../components/ShowAllRow.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'
import OverviewEmptyState from '../components/OverviewEmptyState.vue'
import { themeColor } from '../utils/chartTheme'
import { severityAria, scoreSeverity, normaliseSeverity, severityTint, type Severity } from '../utils/status'
import { bandIndexOf, buildHeat, heatBandsFrom } from '../utils/riskHeat'
import {
  cashRunwayLabel, fmtDays, fmtInt, fmtMoney, fmtPct, formatCount, formatDate, formatMonth, NO_VALUE,
} from '../utils/format'
import type { AxisChartConfig } from '../utils/chartConfig'
import {
  einvoiceStatus as rateEinvoice,
  EINVOICE_COVERAGE_TARGET,
  NOT_MEASURED,
  returnStatus,
  variancePct,
} from '../components/taxRiskStatus'

// GST return periods are stored as MMYYYY (e.g. 102026); render as "Oct 2026".
function formatReturnPeriod(p: string): string {
  return /^(0[1-9]|1[0-2])\d{4}$/.test(p) ? formatMonth(`${p.slice(2)}-${p.slice(0, 2)}`) : p
}

const route = useRoute()
const drillDown = useDrillDown()
const RISK_ENDPOINT = 'nakhoda.api.intelligence.risk.get_risk_detail'

// Minimal shapes that keep templates type-safe without casts
interface RiskAlert {
  severity: string
  title: string
  description: string
  action: string
  /** Alert class, e.g. `credit_risk`. Decides whether rows exist behind it. */
  type?: string
  /** Present on credit alerts: the drill key, with its matching cut-off. */
  customer?: string
  overdue_days?: number
  /**
   * The figure already inside `description`, as a number. Null where the item
   * has no money dimension (a stock-out count).
   */
  amount?: number | null
}
interface RiskComponent { score: number | null; category: string | null; weight_pct?: number | null; contribution?: number | null; unmeasured_reason?: string | null }
interface RiskComponents { credit_risk?: RiskComponent; cashflow_risk?: RiskComponent; operational_risk?: RiskComponent; compliance_risk?: RiskComponent }

/** Receivables aging bucket. */
interface AgingBucket { aging_bucket: string; outstanding_amount?: number; invoice_count?: number }
/** Customer credit risk score row. */
interface CustomerRiskScore { customer: string; customer_name?: string; outstanding?: number; avg_overdue_days?: number; max_overdue_days?: number; risk_category?: string; risk_score?: number }
/** Supplier credit risk score row (payables side). */
interface SupplierRiskScore { supplier: string; supplier_name?: string; outstanding?: number; avg_overdue_days?: number; risk_category?: string; risk_score?: number }
/** Revenue concentration customer row. */
interface ConcentrationCustomer { customer: string; customer_name?: string; revenue?: number; revenue_share: number }
/** Overdue days trend period row. */
interface DSOPeriod { period: string; avg_days_overdue?: number | null }
/** Inventory risk by item group row. */
interface InventoryRiskRow { item_group: string; total_items?: number; stockout_items: number; stock_value?: number; risk_category?: string }
/** Supplier reliability row from operational risk. */
interface SupplierReliabilityRow { supplier: string; supplier_name?: string; total_orders?: number; total_value?: number; avg_delay_days?: number; cancelled_orders?: number; risk_category?: string }
/** GST compliance status block (GSTR-1/GSTR-3B filing, e-Invoice coverage). */
interface GstStatus {
  gstr1_status?: string; gstr1_latest_period?: string
  gstr3b_status?: string; gstr3b_latest_period?: string
  einvoice_coverage_pct?: number | null; einvoice_coverage_target_pct?: number; einvoice_pending_value?: number
}
/** Document completeness audit row. */
interface DocumentAuditRow { document_type: string; total_docs: number; incomplete_docs: number }
/** GST/PAN registration row. */
interface LicenseRow { license_type: string; reference?: string; status?: string; risk_level?: string }
/** Financial anomaly row. */
interface AnomalyRow { type: string; description?: string; date?: string; severity?: string; amount?: number | null }
/** Early warning alert row. */
interface EarlyWarningRow { title?: string; description?: string; timeframe?: string; severity?: string; amount?: number | null }
/** High-risk payment customer row. */
interface PaymentRiskCustomer { customer: string; customer_name?: string; avg_delay_days: number; risk_category?: string; risk_score?: number }

/** One row of the server's risk register: likelihood is a live score, impact a fixed severity weight. */
interface RiskRegisterEntry {
  name: string
  probability: number | null
  impact: number
  risk_score: number | null
  risk_category: string | null
}

/** Typed overview sub-section. */
interface OverviewSection {
  alerts?: RiskAlert[]
  risk_components?: RiskComponents
  aggregate_risk_score?: number
  aggregate_risk_category?: string
  risk_bands?: Record<string, { min: number; max: number }>
  /** Server-computed verdict: names the primary driver, overall category, and critical alert count. */
  risk_verdict?: string
  total_customers?: number
  total_suppliers?: number
  total_items?: number
  risk_matrix?: RiskRegisterEntry[]
}
/** Typed credit risk sub-section. */
interface CreditSection {
  total_outstanding?: number
  /** Customers rated High or Critical, over the whole scored population. */
  high_risk_customers?: number
  critical_customers?: number
  scored_customers?: number
  risk_category_counts?: Record<string, number>
  avg_days_overdue?: number | null
  avg_days_overdue_basis?: string
  aging_analysis?: AgingBucket[]
  customer_risk_scores?: CustomerRiskScore[]
  /** Names the rows in `customer_risk_scores`, e.g. "Top 50 of 523 scored customers, by amount owed". */
  customer_risk_scores_basis?: string
}
/** Typed payables risk sub-section (AP mirror of CreditSection). */
interface PayablesSection {
  total_outstanding?: number
  high_risk_suppliers?: number
  avg_days_overdue?: number | null
  avg_days_overdue_basis?: string
  aging_analysis?: AgingBucket[]
  supplier_risk_scores?: SupplierRiskScore[]
  /** True number of scored suppliers; the list above is cut to the largest balances. */
  supplier_risk_scores_total?: number
}
/** One month-end GL balance pair from `_exposure_trend`, with the pair 12 months earlier (null when the ledger starts later). */
interface ExposurePeriod {
  period: string
  receivables: number
  payables: number
  py_receivables?: number | null
  py_payables?: number | null
}
/** The one cash rating on this page (liquid cash against spend). */
interface CashRisk {
  severity: string
  basis?: string
  liquid_cash?: number
  fd_balance?: number
  total_cash?: number
  runway_months?: number
  runway_basis?: string
  /** Liquid cash against the close of last month, in percent, both counted to today. Null when last month closed at about zero. */
  liquid_cash_change_pct?: number | null
  liquid_cash_change_basis?: string
}
/** Typed cashflow risk sub-section. */
interface CashflowSection {
  current_working_capital?: number
  working_capital_ratio?: number
  top_customer_share?: number
  concentration_limit_pct?: number
  customer_concentration?: ConcentrationCustomer[]
  /** True number of customers with revenue in the window; the list above is the top of it. */
  customer_concentration_total?: number
  overdue_days_trend?: DSOPeriod[]
  exposure_trend?: ExposurePeriod[]
  cash_risk?: CashRisk
  /** Prophet-style daily series from the cash model; the tab shows one row a week. */
  cash_forecast?: {
    forecast?: Array<{ ds: string; yhat: number; yhat_lower: number; yhat_upper: number }>
    history?: Array<{ ds: string; balance: number }>
  } | null
}
/** Typed operational risk sub-section. */
interface OperationalSection {
  process_risks?: {
    invoice_error_rate?: number | null
    /** Days; the seconds below are the same mean without the rounding to days. */
    average_approval_time?: number | null
    average_approval_seconds?: number | null
    approval_sample?: number
    approval_basis?: string | null
    system_downtime_incidents?: number | null
  }
  inventory_risks?: InventoryRiskRow[]
  supplier_performance?: SupplierReliabilityRow[]
}
/** Typed compliance risk sub-section. */
interface ComplianceSection {
  gst_status?: GstStatus
  document_audit?: DocumentAuditRow[]
  licenses?: LicenseRow[]
  score_rule?: string
}
/** Typed predictive analytics sub-section. */
interface PredictiveSection {
  cash_flow_forecast?: { status?: string; forecast?: { ds: string; yhat: number; yhat_lower?: number; yhat_upper?: number }[] }
  revenue_forecast?: {
    status?: string
    forecast?: { ds: string; yhat?: number; yhat_lower?: number; yhat_upper?: number }[]
    history?: { ds: string; actual: number }[]
    total_forecasted_revenue?: number
    model_performance?: { trend?: string; method?: string; data_points?: number }
  }
  anomalies?: AnomalyRow[]
  early_warnings?: EarlyWarningRow[]
  payment_risk_forecast?: { average_market_delay?: number; high_risk_customers?: PaymentRiskCustomer[] }
}

interface RiskIntelligenceData {
  overview: OverviewSection
  credit_risk: CreditSection
  payables_risk: PayablesSection
  cashflow_risk: CashflowSection
  operational_risk: OperationalSection
  compliance_risk: ComplianceSection
  predictive_analytics: PredictiveSection
  generated_at?: string
  tab_briefs?: Record<string, Brief>
  base_currency?: string
}

const {
  data: riskData,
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
} = useIntelligenceDashboard<RiskIntelligenceData>({
  url: 'nakhoda.api.intelligence.risk.risk_intelligence',
  cache: 'risk-intelligence',
})

const overviewData = computed(() => riskData.value?.overview ?? ({} as OverviewSection))
const creditData = computed(() => riskData.value?.credit_risk ?? ({} as CreditSection))
const payablesData = computed(() => riskData.value?.payables_risk ?? ({} as PayablesSection))
const cashflowData = computed(() => riskData.value?.cashflow_risk ?? ({} as CashflowSection))
const operationalData = computed(() => riskData.value?.operational_risk ?? ({} as OperationalSection))
const complianceData = computed(() => riskData.value?.compliance_risk ?? ({} as ComplianceSection))
const predictiveData = computed(() => riskData.value?.predictive_analytics ?? ({} as PredictiveSection))
// Payment-risk rows carry only the customer code; names come from the credit scores.
const customerNames = computed(() => new Map((creditData.value.customer_risk_scores ?? []).map(r => [r.customer, r.customer_name])))
const exposure = (r: { outstanding?: number; risk_score?: number }) => (Number(r.outstanding) || 0) * (Number(r.risk_score) || 0) / 100
// No ISO fallback: this site reports in neither KES nor INR, and a constant
// relabels every figure on the page. `fmtMoney` renders the number bare
// when the code is empty, which is honest; a wrong code is not.
const baseCurrency = computed(() => riskData.value?.base_currency ?? '')
const formatCurrency = (value: number | null | undefined) => fmtMoney(value, baseCurrency.value)

const subtitle = computed(() =>
  hasData.value
    ? `Across ${fmtInt(overviewData.value.total_customers)} customers, ${fmtInt(overviewData.value.total_suppliers)} suppliers and ${fmtInt(overviewData.value.total_items)} active stock items`
    : '',
)

const plural = (n: number | null | undefined, one: string) => `${fmtInt(n)} ${n === 1 ? one : `${one}s`}`
/** Risk scores are 0-100 and shown as whole numbers: the model has no one-decimal precision to offer. */
const scoreText = (n: number | null | undefined) =>
  Number.isFinite(n) ? `${formatCount(Math.round(n as number))}/100` : NO_VALUE

// Tabs - numeric index for frappe-ui Tabs component
const tabDefs = [
  { label: 'Overview', value: 'overview' },
  { label: 'Credit risk', value: 'credit' },
  { label: 'Payables risk', value: 'payables' },
  { label: 'Cash flow risk', value: 'cashflow' },
  { label: 'Operational risk', value: 'operational' },
  { label: 'Compliance risk', value: 'compliance' },
  { label: 'Predictive analytics', value: 'predictive' },
  { label: 'Ledger anomalies', value: 'ledger' },
]
const activeTabIndex = ref(0)
const activeTab = computed(() => tabDefs[activeTabIndex.value]?.value ?? 'overview')
const tabsForComponent = tabDefs.map((t, value) => ({ label: t.label, value }))

const tabBriefs = computed(() => riskData.value?.tab_briefs ?? {})
// The ledger scan is issued on mount, so it runs only on request.
const showLedger = ref(false)
/** One point a calendar week from the first forecast day, plus the last day, so the table reads in real weeks. */
const cashForecastWeekly = computed(() => {
  const fc = cashflowData.value.cash_forecast?.forecast ?? []
  if (!fc.length) return []
  const day = (ds: string) => Date.parse(ds) / 86_400_000
  const start = day(fc[0].ds)
  return fc.filter((p, i) => (day(p.ds) - start) % 7 === 0 || i === fc.length - 1)
})

/** Cash rating colours the figure only when it is a problem. */
const cashTone = (severity?: string): StatItem['tone'] => {
  const s = normaliseSeverity(severity)
  return s === 'critical' || s === 'high' ? 'neg' : s === 'medium' ? 'warn' : undefined
}

const creditStrip = computed<StatItem[]>(() => {
  const c = creditData.value
  const buckets = c.aging_analysis ?? []
  const sum = (bs: AgingBucket[], k: 'outstanding_amount' | 'invoice_count') => bs.reduce((n, b) => n + (Number(b[k]) || 0), 0)
  const total = c.total_outstanding == null ? null : Number(c.total_outstanding)
  const late = buckets.filter((b) => b.aging_bucket !== 'Current' && b.aging_bucket !== '1-30 Days')
  const lateAmt = buckets.length ? sum(late, 'outstanding_amount') : null
  return [
    { label: 'Total receivables', amount: total, sublabel: buckets.length ? plural(sum(buckets, 'invoice_count'), 'invoice') : undefined },
    { label: 'Overdue over 30 days', amount: lateAmt, tone: lateAmt ? 'neg' : undefined, sublabel: lateAmt != null && total ? `${fmtPct((lateAmt / total) * 100)} of total receivables` : undefined },
    { label: 'High and critical customers', value: c.high_risk_customers ?? null, tone: (c.high_risk_customers ?? 0) > 0 ? 'neg' : undefined, sublabel: c.scored_customers == null ? undefined : `of ${fmtInt(c.scored_customers)} scored` },
    { label: 'Average days overdue', value: fmtDays(c.avg_days_overdue), sublabel: c.avg_days_overdue_basis },
  ]
})
const TIERS = ['Critical', 'High', 'Medium', 'Low']
// Counts over every scored customer, not the table's top 50.
const tierStrip = computed<StatItem[]>(() => {
  const counts = creditData.value.risk_category_counts
  if (!counts) return []
  const scored = creditData.value.scored_customers
  return TIERS.map(t => ({
    label: t,
    value: counts[t] ?? 0,
    tone: t === 'Critical' && (counts[t] ?? 0) > 0 ? ('neg' as const) : undefined,
    sublabel: scored == null ? undefined : `of ${fmtInt(scored)} scored`,
  }))
})
const payablesStrip = computed<StatItem[]>(() => {
  const p = payablesData.value
  const buckets = p.aging_analysis ?? []
  const bills = buckets.reduce((n, b) => n + (Number(b.invoice_count) || 0), 0)
  const oldest = buckets.find((b) => b.aging_bucket === '90+ Days')
  return [
    { label: 'Total payables', amount: p.total_outstanding == null ? null : Number(p.total_outstanding), sublabel: buckets.length ? plural(bills, 'bill') : undefined },
    { label: 'High-risk suppliers', value: p.high_risk_suppliers ?? null, tone: (p.high_risk_suppliers ?? 0) > 0 ? 'neg' : undefined, sublabel: `High and critical, of ${fmtInt(supplierTotal(p))} scored` },
    { label: 'Average days overdue', value: fmtDays(p.avg_days_overdue), sublabel: p.avg_days_overdue_basis },
    { label: 'Overdue 90+ days', amount: oldest?.outstanding_amount == null ? null : Number(oldest.outstanding_amount), tone: Number(oldest?.outstanding_amount) > 0 ? 'neg' : undefined, sublabel: oldest ? plural(oldest.invoice_count ?? null, 'bill') : undefined },
  ]
})
const cashflowStrip = computed<StatItem[]>(() => {
  const c = cashflowData.value
  const cr = c.cash_risk
  const tone = cashTone(cr?.severity)
  return [
    { label: 'Liquid cash', amount: cr?.liquid_cash ?? null, tone, sublabel: cr?.basis },
    { label: 'Cash runway', value: cr?.runway_months == null ? null : `${formatCount(cr.runway_months, { decimals: 1 })} months`, tone, sublabel: cr?.runway_basis },
    { label: 'Working capital ratio', value: c.working_capital_ratio == null ? null : `${formatCount(c.working_capital_ratio, { decimals: 2 })}x`, sublabel: c.current_working_capital == null ? undefined : `${fmtMoney(c.current_working_capital, baseCurrency.value, { compact: true })} working capital` },
    // No customers in the window means no share to report; the server's 0.0 is not a measurement.
    { label: 'Top customer share', percent: c.customer_concentration?.length ? (c.top_customer_share ?? null) : null },
  ]
})
const operationalStrip = computed<StatItem[]>(() => {
  const o = operationalData.value
  // Totals across every item group; the first group alone read 65.2% against 56.2% overall.
  const groups = o.inventory_risks ?? []
  const items = groups.reduce((s, g) => s + (g.total_items ?? 0), 0)
  const out = groups.reduce((s, g) => s + g.stockout_items, 0)
  const suppliers = o.supplier_performance ?? []
  return [
    { label: 'Stockout rate', percent: items ? (out / items) * 100 : null, sublabel: items ? `${fmtInt(out)} of ${fmtInt(items)} active stock items` : undefined },
    { label: 'Remaining stock value', amount: items ? groups.reduce((s, g) => s + (g.stock_value ?? 0), 0) : null },
    // Same rule as the banner (tab_briefs/risk.py): late means an average delay above zero.
    { label: 'Suppliers delivering late', value: suppliers.filter(s => s.avg_delay_days != null && s.avg_delay_days > 0).length, sublabel: `of ${fmtInt(suppliers.filter(s => s.avg_delay_days != null).length)} tracked` },
    { label: 'Invoice error rate', value: fmtPct(o.process_risks?.invoice_error_rate, 2) },
  ]
})
/** A wait in the unit a reader would use: seconds, minutes, hours, then days. */
function waitText(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)} s`
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`
  if (seconds < 86400) return `${Math.round(seconds / 360) / 10} h`
  return fmtDays(seconds / 86400, 1)
}
// Approval time is the mean wait on completed workflow actions. Downtime ships as null: nothing on
// the site records an outage. A missing figure renders "-", never 0.
const processIndicators = computed(() => {
  const p = operationalData.value.process_risks
  const row = (label: string, v: number | null | undefined, display: string, tracked: string, missing: string) => {
    const value = v ?? null
    return { label, display: value === null ? NO_VALUE : display, note: value === null ? `${NOT_MEASURED}: ${missing}` : tracked }
  }
  const err = p?.invoice_error_rate ?? null
  const appr = p?.average_approval_seconds ?? null
  const down = p?.system_downtime_incidents ?? null
  return [
    row('Invoice error rate', err, fmtPct(err, 2), 'Computed from submitted invoices', 'not tracked in ERP yet'),
    row('Average approval time', appr, appr === null ? '' : waitText(appr), p?.approval_basis ?? 'Mean wait on completed workflow actions', 'no completed workflow actions in the last 12 months'),
    row('System downtime', down, fmtInt(down), 'Downtime incidents', 'no outage record exists on this site'),
  ]
})
const predictiveStrip = computed<StatItem[]>(() => {
  const p = predictiveData.value
  const fc = p.cash_flow_forecast?.forecast ?? []
  const last = fc.at(-1)
  const risky = p.payment_risk_forecast?.high_risk_customers ?? []
  const delay = p.payment_risk_forecast?.average_market_delay
  const cur = baseCurrency.value
  return [
    { label: fc.length ? `${fc.length}-day cash forecast` : 'Cash forecast', amount: last?.yhat ?? null, sublabel: last ? `${formatDate(last.ds)}${last.yhat_lower == null ? '' : `, lower bound ${fmtMoney(last.yhat_lower, cur)}`}` : undefined },
    { label: 'Forecast change', value: fc.length > 1 && fc[0].yhat ? fmtPct(((fc[fc.length - 1].yhat - fc[0].yhat) / Math.abs(fc[0].yhat)) * 100) : null, sublabel: fc.length > 1 ? `${fmtMoney(fc[0].yhat, cur)} to ${fmtMoney(fc[fc.length - 1].yhat, cur)}` : undefined },
    { label: 'High-risk customers', value: risky.length, sublabel: delay == null ? undefined : `Average market delay ${fmtDays(delay)}` },
    { label: 'Invoice-day anomalies', value: (p.anomalies ?? []).length, sublabel: 'Days whose invoicing is out of pattern' },
  ]
})

const revenueForecast = computed(() => {
  const r = predictiveData.value.revenue_forecast
  const fc = r?.forecast ?? []
  if (!r || r.status !== 'success' || !fc.length) return null
  const end = fc[fc.length - 1].ds
  const asOf = riskData.value?.generated_at
  return {
    method: r.model_performance?.method,
    window: `${formatDate(fc[0].ds)} to ${formatDate(end)}`,
    total: r.total_forecasted_revenue == null ? NO_VALUE : fmtMoney(r.total_forecasted_revenue, baseCurrency.value),
    trend: r.model_performance?.trend ?? NO_VALUE,
    points: fmtInt(r.model_performance?.data_points ?? null),
    stale: !!asOf && end < asOf.slice(0, 10),
  }
})

/**
 * Summary derived from the overview sub-object.
 *
 * Every field is nullable on purpose. `|| 0` and `|| 'Low'` used to stand in
 * for a missing score and a missing category, which on a *risk* surface is the
 * one substitution you must never make: a payload that failed to compute
 * credit risk rendered "0/100" with a green "Low" badge, an all-clear the
 * server never gave. `compliance_risk` also legitimately scores 0.0, and `|| 0`
 * made the two indistinguishable.
 */
const summary = computed(() => {
  const overview = overviewData.value
  const components = overview.risk_components ?? {}
  const score = (c?: RiskComponent) => (Number.isFinite(c?.score) ? (c as RiskComponent).score : null)
  return {
    overallScore: Number.isFinite(overview.aggregate_risk_score) ? overview.aggregate_risk_score! : null,
    overallRisk: overview.aggregate_risk_category ?? null,
    creditRisk: components.credit_risk?.category ?? null,
    creditScore: score(components.credit_risk),
    cashflowScore: score(components.cashflow_risk),
    cashflowRisk: components.cashflow_risk?.category ?? null,
    operationalScore: score(components.operational_risk),
    operationalRisk: components.operational_risk?.category ?? null,
    complianceScore: score(components.compliance_risk),
    complianceRisk: components.compliance_risk?.category ?? null,
  }
})

/** The server's verdict sentence, shown verbatim as the page's one answer. */
const verdict = computed<Brief | null>(() => {
  const o = overviewData.value
  return o.risk_verdict ? { severity: o.aggregate_risk_category ?? '', headline: o.risk_verdict } : null
})

/**
 * The four components as rows, so "Risk components" iterates instead of
 * repeating a block four times.
 */
const riskComponentRows = computed(() => [
  { label: 'Credit', comp: overviewData.value.risk_components?.credit_risk, score: summary.value.creditScore, category: summary.value.creditRisk },
  { label: 'Cash flow', comp: overviewData.value.risk_components?.cashflow_risk, score: summary.value.cashflowScore, category: summary.value.cashflowRisk },
  { label: 'Operational', comp: overviewData.value.risk_components?.operational_risk, score: summary.value.operationalScore, category: summary.value.operationalRisk },
  { label: 'Compliance', comp: overviewData.value.risk_components?.compliance_risk, score: summary.value.complianceScore, category: summary.value.complianceRisk },
].map(({ comp, ...r }) => ({
  ...r,
  // Weight and contribution come from the payload (WEIGHTS in risk_intelligence.py); never restated here.
  weight: comp?.weight_pct ?? null,
  contribution: comp?.contribution ?? null,
  unmeasuredReason: comp?.unmeasured_reason ?? null,
  severity: r.category ? normaliseSeverity(r.category) : ('none' as Severity),
  // A missing score draws no bar at all rather than a zero-length one that
  // reads as "measured, and fine".
  width: r.score === null ? null : `${Math.min(100, Math.max(0, r.score))}%`,
  display: scoreText(r.score),
})))

const exposureTrend = computed(() => cashflowData.value.exposure_trend ?? [])

/**
 * Both series are money in the same currency, so they share one axis;
 * splitting them across y and y2 would let two different scales imply a
 * crossover that never happened (IBCS unified scaling).
 *
 * Receivables are the primary series (accent) and carry the peak and latest
 * labels; payables are the comparison (dark neutral). The third series ("Net
 * exposure" = receivables minus payables) fills as a faint muted area so the
 * crossover is spatially obvious. Every series names its own colour: leaning on
 * the `colors` array gave the area the ink token, which is black in light mode
 * and vanishes in dark mode.
 */
const exposureTrendConfig = computed<AxisChartConfig>(() => {
  const rows = exposureTrend.value
  const hasPy = rows.some(r => r.py_receivables != null || r.py_payables != null)
  const first = rows[0]
  const last = rows[rows.length - 1]
  const move = first && last ? last.receivables - first.receivables : 0
  return {
    title: '',
    data: rows.map(r => ({
      period: shortMonth(r.period),
      Receivables: r.receivables,
      Payables: r.payables,
      'Net exposure': r.receivables - r.payables,
      ...(hasPy ? { 'Receivables, prior year': r.py_receivables ?? null, 'Payables, prior year': r.py_payables ?? null } : {}),
    })),
    xAxis: { key: 'period', type: 'category' as const },
    yAxis: { title: baseCurrency.value },
    // Numbered, not free text under the chart: the move is a finding about one point.
    annotations: last && move
      ? [{ x: shortMonth(last.period), series: 'Receivables', text: `Receivables ${move > 0 ? 'up' : 'down'} ${fmtMoney(Math.abs(move), baseCurrency.value)} since ${shortMonth(first.period)}.` }]
      : [],
    series: [
      { name: 'Receivables', type: 'line' as const, scenario: 'AC' as const, showDataPoints: false, annotate: ['peak' as const, 'latest' as const] },
      { name: 'Payables', type: 'line' as const, color: themeColor('--ink-gray-9'), showDataPoints: false, annotate: ['latest' as const] },
      ...(hasPy
        ? [
            { name: 'Receivables, prior year', type: 'line' as const, scenario: 'PY' as const, showDataPoints: false },
            { name: 'Payables, prior year', type: 'line' as const, scenario: 'PY' as const, showDataPoints: false },
          ]
        : []),
      { name: 'Net exposure', type: 'area' as const, color: themeColor('--app-muted-fill'), fillOpacity: 0.14, showDataPoints: false },
    ],
  }
})

/**
 * Receivables against the same month last year, one signed bar a month. Down is the good
 * direction (less owed to us outstanding). Months without a prior-year balance are left out.
 */
const receivablesVsPyConfig = computed<AxisChartConfig | null>(() => {
  const rows = exposureTrend.value.filter(r => r.py_receivables != null)
  if (rows.length < 2) return null
  return {
    title: '',
    data: rows.map(r => ({ period: shortMonth(r.period), 'Receivables against prior year': r.receivables - (r.py_receivables ?? 0) })),
    xAxis: { key: 'period', type: 'category' as const },
    yAxis: {},
    series: [{ name: 'Receivables against prior year', type: 'bar' as const, variance: 'down-good' as const }],
  }
})

/** Average days overdue by month, drawn as one line. */
const overdueTrendConfig = computed(() => ({
  title: '',
  data: (cashflowData.value?.overdue_days_trend ?? []).map(p => ({
    period: shortMonth(p.period),
    'Average days overdue': p.avg_days_overdue == null ? null : Number(p.avg_days_overdue),
  })),
  xAxis: { key: 'period', type: 'category' as const },
  yAxis: { title: 'Days' },
  series: [{ name: 'Average days overdue', type: 'line' as const, scenario: 'AC' as const, showDataPoints: false }],
}))

/**
 * The basis of the exposure chart. The move since the first month is a numbered note on the
 * chart itself, not words under it.
 *
 * The basis is named because the last point does not equal the receivables
 * tile above it: this is the general-ledger balance through month end, while
 * the tile is invoice outstanding, which includes future-dated invoices this
 * ledger carries. Both are right; unlabelled, they look like a bug.
 */
const exposureTrendHint = computed(() => 'Month-end ledger balance, against the same month a year earlier')

/**
 * Overdue money and its invoice count, from the aging buckets.
 *
 * Read off the buckets rather than `total_outstanding` so the headline and the
 * tiles on the Credit/Payables tabs cannot disagree, and so "overdue" means the
 * four past-due buckets rather than the whole open book.
 */
function overdueFrom(buckets?: AgingBucket[]) {
  const rows = buckets ?? []
  if (!rows.length) return { amount: null, count: null, open: null }
  const late = rows.filter(b => b.aging_bucket !== 'Current')
  const sum = (bs: AgingBucket[], k: 'outstanding_amount' | 'invoice_count') =>
    bs.reduce((acc, b) => acc + (b[k] ?? 0), 0)
  return {
    amount: sum(late, 'outstanding_amount'),
    count: sum(late, 'invoice_count'),
    open: sum(rows, 'outstanding_amount'),
  }
}
const overdueReceivables = computed(() => overdueFrom(creditData.value.aging_analysis))
const overduePayables = computed(() => overdueFrom(payablesData.value.aging_analysis))

/** Worst first. Anything the server did not classify sorts last. */
const SEVERITY_RANK: Record<string, number> = { critical: 0, high: 1, medium: 2, low: 3 }

/** Long tables show ten rows until the reader asks for the rest (ShowAllRow). */
const expanded = ref<Record<string, boolean>>({})
const capRows = <T,>(key: string, rows: readonly T[] | undefined, limit = 10): T[] =>
  expanded.value[key] ? [...(rows ?? [])] : (rows ?? []).slice(0, limit)
/** A tile only carries a status where it is actionable: low and none stay quiet. */
const dot = (s: string | null | undefined): Severity | undefined => {
  const n = s ? normaliseSeverity(s) : undefined
  return n && n !== 'low' && n !== 'none' ? n : undefined
}
/** "2025-12" as "Dec '25" for chart axes. */
const shortMonth = (p: string) => formatMonth(p)
/** Opens the invoices behind a credit alert; the other kinds have no rows to open. */
function openQueueDrill(item: { title: string; customer?: string; overdueDays?: number }) {
  if (!item.customer) return
  drillDown.open(RISK_ENDPOINT, item.title, {
    metric: 'overdue_invoices',
    customer: item.customer,
    overdue_days: item.overdueDays ?? 60,
  })
}
/** Alerts without invoices behind them still say where to look: the tab that holds their rows. */
const TAB_FOR_TYPE: Record<string, string> = {
  credit_risk: 'credit', cashflow_risk: 'cashflow', operational_risk: 'operational',
}
function tabLink(tab: string | undefined) {
  const index = tabDefs.findIndex(t => t.value === tab)
  return index < 0 ? undefined : { label: `Open ${tabDefs[index].label.toLowerCase()}`, onClick: () => { activeTabIndex.value = index } }
}
/**
 * Overview exceptions: only what the verdict (primary driver, overall rating,
 * critical count) and the strip (receivables, payables, liquid cash) do not
 * already say. The low-cash alert is dropped for that reason, and the customers
 * overdue past the cut-off collapse to one row instead of five identical ones.
 * Each row has one action.
 */
const exceptions = computed<AttentionItem[]>(() => {
  const alerts = overviewData.value.alerts ?? []
  const rows: AttentionItem[] = []
  const credit = alerts.filter(a => a.customer)
  if (credit.length === 1) {
    const a = credit[0]
    rows.push({
      severity: a.severity,
      text: a.title,
      consequence: a.description,
      link: { label: 'View invoices', onClick: () => openQueueDrill({ title: a.title, customer: a.customer, overdueDays: a.overdue_days }) },
    })
  } else if (credit.length > 1) {
    const total = credit.reduce((s, a) => s + (a.amount ?? 0), 0)
    const largest = credit.reduce((a, b) => ((b.amount ?? 0) > (a.amount ?? 0) ? b : a))
    const worst = credit.reduce((a, b) => ((SEVERITY_RANK[b.severity] ?? 9) < (SEVERITY_RANK[a.severity] ?? 9) ? b : a))
    rows.push({
      severity: worst.severity,
      text: `${credit.length} customers are more than ${largest.overdue_days ?? 60} days overdue`,
      consequence: `${fmtMoney(total, baseCurrency.value)} in total, largest ${customerNames.value.get(largest.customer!) ?? largest.title} at ${fmtMoney(largest.amount, baseCurrency.value)}`,
      link: tabLink('credit'),
    })
  }
  for (const a of alerts) {
    if (a.customer || a.type === 'cashflow_risk') continue
    rows.push({ severity: a.severity, text: a.title, consequence: a.description, link: tabLink(a.type ? TAB_FOR_TYPE[a.type] : undefined) })
  }
  for (const w of predictiveData.value.early_warnings ?? []) {
    rows.push({ severity: w.severity, text: `${w.title ?? 'Early warning'} (forecast)`, consequence: w.description || undefined, link: tabLink('predictive') })
  }
  for (const an of predictiveData.value.anomalies ?? []) {
    rows.push({ severity: an.severity, text: `${humanizeType(an.type)} (anomaly)`, consequence: an.description || undefined, link: tabLink('ledger') })
  }
  // Worst first; stable within a severity, so credit stays ahead of the rest.
  return rows
    .map((item, i) => ({ item, i }))
    .sort((a, b) => (SEVERITY_RANK[a.item.severity ?? ''] ?? 9) - (SEVERITY_RANK[b.item.severity ?? ''] ?? 9) || a.i - b.i)
    .map(({ item }) => item)
})

/**
 * The three figures that have a real comparison. Receivables and payables are
 * the month-end ledger balances the chart plots, against the previous month
 * end; liquid cash carries the server's own change against last month's close.
 * A figure with no comparison is not shown (OverviewTemplate drops it).
 */
const overviewStrip = computed<StatItem[]>(() => {
  const rows = exposureTrend.value
  const last = rows.at(-1)
  const prev = rows.at(-2)
  // Against the same month last year when the ledger reaches back that far; the month before otherwise.
  const change = (key: 'receivables' | 'payables') => {
    const py = last?.[key === 'receivables' ? 'py_receivables' : 'py_payables']
    if (last && py != null) return { delta: variancePct(last[key], py), deltaBasis: 'PY' as const, deltaLabel: `vs ${shortMonth(`${Number(last.period.slice(0, 4)) - 1}${last.period.slice(4)}`)}` }
    return { delta: last && prev ? variancePct(last[key], prev[key]) : null, deltaBasis: undefined, deltaLabel: prev ? `vs ${shortMonth(prev.period)}` : undefined }
  }
  const ledger = last ? `Ledger balance, ${shortMonth(last.period)}` : undefined
  const cash = cashflowData.value.cash_risk
  return [
    { label: 'Receivables', amount: last?.receivables ?? null, ...change('receivables'), higherIsBetter: false, sublabel: ledger },
    { label: 'Payables', amount: last?.payables ?? null, ...change('payables'), neutral: true, sublabel: ledger },
    {
      label: 'Liquid cash',
      amount: cash?.liquid_cash ?? null,
      tone: cashTone(cash?.severity),
      delta: cash?.liquid_cash_change_pct ?? null,
      deltaLabel: cash?.liquid_cash_change_basis,
      sublabel: cashRunwayLabel(cash?.runway_months) || undefined,
    },
  ]
})

/** Receivables by age as bars scaled to the largest bucket; each opens its invoices. */
const agingRows = computed(() => {
  const buckets = creditData.value.aging_analysis ?? []
  const max = Math.max(0, ...buckets.map(b => Number(b.outstanding_amount) || 0))
  return buckets.map(b => ({
    ...b,
    title: b.aging_bucket === 'Current' ? 'Current, not yet due' : `${b.aging_bucket} overdue`,
    width: max && b.outstanding_amount != null ? `${(Number(b.outstanding_amount) / max) * 100}%` : null,
  }))
})
const agingHint = computed(() => {
  const o = overdueReceivables.value
  return o.amount == null ? undefined : `${fmtMoney(o.amount, baseCurrency.value)} overdue across ${plural(o.count, 'invoice')}`
})
/** Nothing to judge until a score or a ledger trend exists. */
const overviewEmpty = computed(() => !verdict.value && summary.value.overallScore === null && !exposureTrend.value.length)

/**
 * The Predictive and Ledger tabs' lists. Neither source carries an id, so rank
 * is the key.
 *
 * These are the same sources the Overview queue merges. They stay on their tabs
 * because the queue shows only what outranks everything else on the page, while
 * these tabs are the full detector output.
 */
const anomalyRows = computed(() =>
  (predictiveData.value.anomalies ?? []).map((a, i) => ({ ...a, key: `a${i}` })),
)
const warningRows = computed(() =>
  (predictiveData.value.early_warnings ?? []).map((w, i) => ({ ...w, key: `w${i}` })),
)

function humanizeType(t: string) {
  return t.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase())
}

/**
 * Grid tracks per List table (`columns` = CSS track sizes shared by header and
 * rows). `minmax(0, …)` lets cells truncate instead of widening a track.
 */
const CUSTOMER_RISK_COLS = ['minmax(0,2fr)', 'minmax(0,1.2fr)', 'minmax(0,1.5fr)', 'minmax(0,1.5fr)', '7rem', 'minmax(0,1fr)', 'minmax(0,1.2fr)']
const SUPPLIER_RISK_COLS = ['minmax(0,2fr)', 'minmax(0,1.2fr)', 'minmax(0,1.5fr)', '7rem', 'minmax(0,1fr)', 'minmax(0,1.2fr)']
const SUPPLIER_DELIVERY_COLS = ['minmax(0,2fr)', 'minmax(0,1fr)', 'minmax(0,1.2fr)', 'minmax(0,1.2fr)', 'minmax(0,1fr)', '7rem']
const WEEKLY_FORECAST_COLS = ['minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,2fr)']
const INVENTORY_COLS = ['minmax(0,2fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1.2fr)', '7rem']
const DOC_AUDIT_COLS = ['minmax(0,2fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', '8rem']
// Early warnings and anomalies render as AttentionLists, so they have no column templates.
const PAYMENT_DELAY_COLS = ['minmax(0,2fr)', 'minmax(0,1fr)', '7rem', 'minmax(0,1fr)']

/**
 * A status repeated on nearly every row says nothing, so when one category
 * covers 70% or more of a table of five or more rows, only the rows that
 * differ get a dot and the caption names the unmarked category.
 */
function commonCategory(rows: { risk_category?: string }[]): string | null {
  if (rows.length < 5) return null
  const counts = new Map<string, number>()
  for (const r of rows) {
    const c = normaliseSeverity(r.risk_category)
    counts.set(c, (counts.get(c) ?? 0) + 1)
  }
  const [top, n] = [...counts.entries()].sort((a, b) => b[1] - a[1])[0]
  return n / rows.length >= 0.7 ? top : null
}
const unmarkedNote = (common: string | null) => (common ? `Rows without a dot are ${common}` : undefined)
const joinHint = (...parts: (string | undefined | null)[]) => parts.filter(Boolean).join('. ') || undefined
/** The supplier list is the server's largest balances first; the heading says how much of it is on screen. */
/** The server's count of scored suppliers when it sent one, else the length of the list it sent. */
const supplierTotal = (p: { supplier_risk_scores?: unknown[]; supplier_risk_scores_total?: number }): number =>
  typeof p.supplier_risk_scores_total === 'number' ? p.supplier_risk_scores_total : (p.supplier_risk_scores?.length ?? 0)
const supplierBasis = computed(() => {
  const total = supplierTotal(payablesData.value)
  const shown = capRows('suppliers', payablesData.value.supplier_risk_scores).length
  if (!total) return undefined
  return shown < total ? `Top ${fmtInt(shown)} of ${fmtInt(total)} suppliers, by amount owed` : `${plural(total, 'supplier')}, by amount owed`
})
const NO_BRIEF_WHY: Record<string, string> = {
  credit: 'No receivables to rate yet. Customers are scored once sales invoices carry an outstanding balance.',
  payables: 'No payables to rate yet. Suppliers are scored once purchase invoices carry an outstanding balance.',
  cashflow: 'No cash position to rate yet. It appears once bank or cash accounts hold ledger entries.',
  operational: 'No stock or purchase activity to rate yet. It appears once items and purchase orders exist.',
  compliance: 'No GST filing status to rate yet. It appears once GST returns are logged.',
  predictive: 'Not enough invoice history to forecast yet. Forecasts appear once the ledger holds enough sales.',
  ledger: 'No invoices to scan yet.',
}
const customerCommon = computed(() => commonCategory(creditData.value.customer_risk_scores ?? []))
const supplierCommon = computed(() => commonCategory(payablesData.value.supplier_risk_scores ?? []))
const deliveryCommon = computed(() => commonCategory(operationalData.value.supplier_performance ?? []))
const paymentCommon = computed(() => commonCategory(predictiveData.value.payment_risk_forecast?.high_risk_customers ?? []))
const marked = (category: string | undefined, common: string | null) =>
  !!category && normaliseSeverity(category) !== common

/** Banner without the detail rows the list under it already carries. */
const bannerOf = (b?: Brief | null): Brief | undefined => (b ? (b.actions?.length ? { ...b, details: undefined } : b) : undefined)
const actionItems = (b?: Brief | null): AttentionItem[] =>
  (b?.actions ?? []).map(a => ({
    severity: b?.severity,
    text: a.title,
    consequence: a.impact ? `${a.impact}: ${a.text}` : a.text,
  }))
const briefItems = computed(() => ({
  credit: actionItems(tabBriefs.value.credit),
  payables: actionItems(tabBriefs.value.payables),
  cashflow: actionItems(tabBriefs.value.cashflow),
  operational: actionItems(tabBriefs.value.operational),
  compliance: actionItems(tabBriefs.value.compliance),
}))
/** The forecast tab's list is the early warnings themselves; the banner keeps only the model note. */
const predictiveBanner = computed(() => {
  const b = tabBriefs.value.predictive
  return b ? { ...b, details: b.details?.filter(d => d.label === 'Forecast model') } : undefined
})
const warningItems = computed<AttentionItem[]>(() =>
  warningRows.value.map(w => ({
    severity: w.severity,
    text: w.title ?? 'Early warning',
    consequence: [w.description, w.timeframe].filter(Boolean).join('. ') || undefined,
  })),
)
const anomalyItems = computed<AttentionItem[]>(() =>
  anomalyRows.value.map(a => ({
    severity: a.severity,
    text: humanizeType(a.type),
    consequence: [a.description, a.date ? formatDate(a.date) : null].filter(Boolean).join('. ') || undefined,
  })),
)

// GST filing status vocabulary from `get_filing_compliance` (server):
// No Data | Not Due | Compliant | Overdue. `Pending` / `Not Tracked` are the
// pre-due-date-aware spellings, still served from cached payloads.
function gstStatusSeverity(status: string | undefined): Severity {
  return returnStatus(status).severity
}

/** The server's e-invoice target, else the shared default the Tax page also uses. */
const einvoiceTarget = computed(() => complianceData.value.gst_status?.einvoice_coverage_target_pct ?? EINVOICE_COVERAGE_TARGET)

/** Coverage and completion are higher-is-better scores: behind target reads "Off target", never a risk word. */
const behindTarget = (s: Severity): Severity | undefined => (['medium', 'high', 'critical'].includes(s) ? s : undefined)
const coverageSeverity = computed(() =>
  behindTarget(rateEinvoice(complianceData.value.gst_status?.einvoice_coverage_pct, einvoiceTarget.value).severity),
)
const docRate = (d: DocumentAuditRow) => (d.total_docs ? ((d.total_docs - d.incomplete_docs) / d.total_docs) * 100 : null)
const docSeverity = (d: DocumentAuditRow) => scoreSeverity(docRate(d), { good: 95, warn: 80 })
/** `Math.min` over a null bound would coerce it to 0, so a missing band stays a dash. */
const band = (lo?: number | null, hi?: number | null) => (lo == null || hi == null ? NO_VALUE : formatCurrency(Math.min(lo, hi)))
const bandHigh = (lo?: number | null, hi?: number | null) => (lo == null || hi == null ? NO_VALUE : formatCurrency(Math.max(lo, hi)))
const delayText = (days?: number | null) =>
  days == null ? NO_VALUE : days === 0 ? 'On time' : `${fmtDays(Math.abs(days))} ${days < 0 ? 'early' : 'late'}`

/** Customer revenue share above which a customer is flagged; the server's limit, never a number restated here. */
const topN = computed(() => {
  const shown = cashflowData.value.customer_concentration?.length ?? 0
  const total = cashflowData.value.customer_concentration_total
  return typeof total === 'number' && total > shown ? `${fmtInt(shown)} of ${fmtInt(total)}` : fmtInt(shown)
})
const concentrationLimit = computed(() => cashflowData.value.concentration_limit_pct ?? null)

/** The overall score and its bands, defined in words from the payload. */
const riskScoreRule = computed(() => {
  const rows = riskComponentRows.value.filter(r => r.weight != null)
  const bands = overviewData.value.risk_bands
  const weights = rows.length
    ? `Overall score is the weighted sum of the component scores: ${rows.map(r => `${r.label.toLowerCase()} ${r.weight}%`).join(', ')}.`
    : ''
  const rule = bands ? ` Bands: ${Object.entries(bands).map(([k, v]) => `${k} ${v.min} to ${v.max}`).join(', ')}.` : ''
  return `${weights}${rule}`.trim()
})

/** Band scale shared by the score strip and the heat map; limits come from the payload. */
const BAND_FILL: Record<string, string> = { low: 'bg-pos-fill', medium: 'bg-warn-fill', high: 'bg-neg-fill', critical: 'bg-neg-fill' }
const heatBands = computed(() => heatBandsFrom(overviewData.value.risk_bands))
const bandIndex = (v: number) => bandIndexOf(heatBands.value, v)
const scoreBandLabel = computed(() => {
  const s = summary.value.overallScore
  return s === null || !heatBands.value.length ? '' : heatBands.value[bandIndex(s)].label
})
const heat = computed(() => buildHeat(heatBands.value, overviewData.value.risk_matrix ?? []))
const riskRegister = computed(() => heat.value.register)
const heatRows = computed(() => heat.value.rows)
const drillCustomer = (c: { customer: string; customer_name?: string | null }) =>
  drillDown.open(RISK_ENDPOINT, `${c.customer_name ?? c.customer}: overdue invoices`, { metric: 'overdue_invoices', customer: c.customer })
const drillSupplier = (s: { supplier: string; supplier_name?: string | null }) =>
  drillDown.open(RISK_ENDPOINT, `${s.supplier_name ?? s.supplier}: overdue bills`, { metric: 'overdue_payables', supplier: s.supplier })

/** IBCS page descriptor and per-tab source line. */
const shellUnit = 'Company ledger, all customers and suppliers'
const RISK_SOURCES: Record<string, string[]> = {
  overview: ['ERPNext General Ledger', 'Sales Invoice', 'Purchase Invoice', 'Bin (stock)', 'GST Return Log'],
  credit: ['ERPNext Sales Invoice', 'General Ledger'],
  payables: ['ERPNext Purchase Invoice', 'General Ledger'],
  cashflow: ['ERPNext General Ledger', 'Sales Invoice', 'Bank and cash accounts'],
  operational: ['ERPNext Purchase Order', 'Purchase Invoice', 'Bin (stock)'],
  compliance: ['GST Return Log', 'ERPNext Sales Invoice', 'Document records'],
  predictive: ['ERPNext General Ledger', 'Sales Invoice', 'Forecast model'],
  ledger: ['ERPNext Sales Invoice', 'Purchase Invoice'],
}
const shellMeasure = computed(() => {
  const cur = baseCurrency.value
  const by: Record<string, string> = {
    overview: 'Risk score in points (0 to 100)',
    credit: `Receivables in ${cur}`,
    payables: `Payables in ${cur}`,
    cashflow: `Cash balance and exposure in ${cur}`,
    operational: 'Supplier delay in days; stockout counts active stock items with projected quantity at or below zero',
    compliance: 'Compliance coverage in % of eligible items',
    predictive: `Forecast cash and revenue in ${cur}`,
    ledger: `Net amount in ${cur}, anomaly score in standard deviations`,
  }
  return (by[activeTab.value] ?? '').trim()
})
const asOfDate = computed(() => riskData.value?.generated_at?.slice(0, 10) ?? '')
const shellPeriod = computed(() => {
  const asOf = asOfDate.value ? formatDate(asOfDate.value) : ''
  const n = (cashflowData.value.cash_forecast?.forecast ?? []).length
  if (activeTab.value === 'cashflow' || activeTab.value === 'predictive') {
    return asOf ? `To ${asOf}, actual${n ? `; next ${n} days, forecast` : ''}` : undefined
  }
  if (activeTab.value === 'compliance') return asOf ? `As of ${asOf}` : undefined
  if (activeTab.value === 'operational') return asOf ? `As of ${asOf}, delivery and approvals over the last 12 months` : undefined
  return asOf ? `Last 12 months to ${asOf}, actual` : 'Last 12 months, actual'
})
/** Every risk dot on the page uses the same score bands, taken from the payload. */
const bandRule = computed(() => {
  const bands = overviewData.value.risk_bands
  return bands ? `Risk dots use the overall score bands: ${Object.entries(bands).map(([k, v]) => `${k} ${v.min} to ${v.max}`).join(', ')}.` : ''
})
const TAB_NOTES = computed<Record<string, string>>(() => ({
  overview: riskScoreRule.value,
  credit: `The overdue headline is low up to an average of 30 days past terms, medium up to 60 and high above 60, or the credit component band of the overall score if that is higher. ${bandRule.value}`.trim(),
  payables: `The overdue headline is low up to an average of 30 days past terms, medium up to 60 and high above 60, or the worst rating among the three largest balances if that is higher. ${bandRule.value}`.trim(),
  cashflow: concentrationLimit.value != null ? `A customer above ${concentrationLimit.value}% of revenue is flagged. The forecast lines are the model's lower and upper bound.` : '',
  operational: `Approval time is the mean wait on completed workflow actions. Downtime is not measured: nothing on this site records an outage. ${bandRule.value}`.trim(),
  compliance: [complianceData.value.score_rule, `E-invoice coverage target is ${einvoiceTarget.value}%.`, 'A document type is low risk at 95% complete or more, medium from 80% and high below that.'].filter(Boolean).map((s) => s!.replace(/\.?$/, '.')).join(' '),
  predictive: `${bandRule.value} The invoice-day scan flags days more than 2 standard deviations from the last month's daily average, among the last 7 invoicing days.`.trim(),
  ledger: "The invoice-day scan flags days more than 2 standard deviations from the last month's daily average, among the last 7 invoicing days.",
}))
const sourceLine = computed(() =>
  `Source: ${(RISK_SOURCES[activeTab.value] ?? []).join('; ')}.${asOfDate.value ? ` Retrieved ${formatDate(asOfDate.value)}.` : ''}`,
)

/** "2026-10-09" as "9 Oct": the long form collides on a daily axis. */
const dayLabel = (d: string) => new Date(`${d.slice(0, 10)}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })

/** Cash balance: book cash for the last 30 days (actual, solid) then the forecast and its bounds (dotted). */
const cashForecastConfig = computed<AxisChartConfig | null>(() => {
  const cf = cashflowData.value.cash_forecast
  const fc = cf?.forecast ?? []
  if (!fc.length) return null
  const hist = cf?.history ?? []
  const rows: Record<string, unknown>[] = hist.map(h => ({ ds: dayLabel(h.ds), Actual: h.balance, Forecast: null, 'Lower bound': null, 'Upper bound': null }))
  if (hist.length) rows[rows.length - 1].Forecast = hist[hist.length - 1].balance
  for (const p of fc) rows.push({ ds: dayLabel(p.ds), Actual: null, Forecast: p.yhat, 'Lower bound': p.yhat_lower, 'Upper bound': p.yhat_upper })
  const low = Math.min(...fc.map(p => p.yhat_lower ?? p.yhat), ...hist.map(h => h.balance))
  // Numbered notes on the dates the lines cross zero, instead of words under the chart.
  const firstBelow = (pick: (p: (typeof fc)[number]) => number | null | undefined) => fc.find(p => (pick(p) ?? 0) < 0)
  const mid = firstBelow(p => p.yhat)
  const lower = firstBelow(p => p.yhat_lower)
  const annotations = [
    ...(mid ? [{ x: dayLabel(mid.ds), series: 'Forecast', text: `The forecast is below zero from ${formatDate(mid.ds)}.` }] : []),
    ...(lower ? [{ x: dayLabel(lower.ds), series: 'Lower bound', text: `The lower bound is below zero from ${formatDate(lower.ds)}.` }] : []),
  ]
  return {
    data: rows,
    title: '',
    xAxis: { key: 'ds', type: 'category' },
    yAxis: { title: `Cash balance, ${baseCurrency.value}`.trim() },
    ...(low <= 0 ? { reference: [{ value: 0, label: 'Zero balance' }] } : {}),
    annotations,
    series: [
      { name: 'Actual', type: 'line', scenario: 'AC' },
      { name: 'Forecast', type: 'line', scenario: 'FC', annotate: ['latest'] },
      { name: 'Lower bound', type: 'line', scenario: 'FC' },
      { name: 'Upper bound', type: 'line', scenario: 'FC' },
    ],
  }
})

/** Revenue: daily actual (solid) then the forecast and its bounds (dotted). */
const revenueForecastConfig = computed<AxisChartConfig | null>(() => {
  const r = predictiveData.value.revenue_forecast
  const fc = r?.forecast ?? []
  if (!r || r.status !== 'success' || !fc.length) return null
  const hist = r.history ?? []
  const rows: Record<string, unknown>[] = hist.map(h => ({ ds: dayLabel(h.ds), Actual: h.actual, Forecast: null, 'Lower bound': null, 'Upper bound': null }))
  if (hist.length) rows[rows.length - 1].Forecast = hist[hist.length - 1].actual
  for (const p of fc) rows.push({ ds: dayLabel(p.ds), Actual: null, Forecast: p.yhat ?? null, 'Lower bound': p.yhat_lower ?? null, 'Upper bound': p.yhat_upper ?? null })
  return {
    data: rows,
    title: '',
    xAxis: { key: 'ds', type: 'category' },
    yAxis: { title: `Revenue, ${baseCurrency.value}`.trim() },
    series: [
      { name: 'Actual', type: 'line', scenario: 'AC' },
      { name: 'Forecast', type: 'line', scenario: 'FC', annotate: ['latest'] },
      { name: 'Lower bound', type: 'line', scenario: 'FC' },
      { name: 'Upper bound', type: 'line', scenario: 'FC' },
    ],
  }
})
</script>

<template>
  <div class="flex min-h-0 min-w-0 flex-1 flex-col">
    <IntelligenceDashboardShell
      :title="dashboardTitle(route.name)"
      :subtitle="subtitle"
      :unit="shellUnit"
      :measure="shellMeasure"
      :period="shellPeriod"
      :updated-at="riskData?.generated_at"
      :loading="loading"
      :refreshing="refreshing"
      :error="error"
      :is-permission-error="isPermissionError"
      :warming="warming"
      :not-implemented="notImplemented"
      :not-implemented-message="notImplementedMessage"
      :has-data="hasData"
      :kpi-count="3"
      subject="risk data"
      permission-hint="Ask an administrator for risk read access."
      @retry="retry"
    >
      <template #actions>
        <RefreshButton :loading="refreshing" @click="reload" />
      </template>

      <!-- Three, not the default six: matching the real strip so the skeleton does not reflow. -->
      <template #skeleton>
        <div class="grid grid-cols-2 gap-4 p-4 md:p-6 lg:grid-cols-3">
          <KpiCard v-for="n in 3" :key="n" label="" value="" loading />
        </div>
      </template>

      <div class="flex min-w-0 flex-col gap-6 p-4 md:p-6">
        <div class="min-w-0 max-w-full overflow-x-auto [&_[role=tablist]]:w-max [&_[role=tablist]]:min-w-full">
          <Tabs v-model="activeTabIndex" :tabs="tabsForComponent" />
        </div>

        <!-- The server sends no brief for a tab it has nothing to judge; say why the tab is bare. -->
        <p v-if="activeTab !== 'overview' && !tabBriefs[activeTab]" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 text-base text-ink-gray-8 md:p-6">{{ NO_BRIEF_WHY[activeTab] }}</p>

        <!-- Overview -->
        <OverviewTemplate
          v-if="activeTab === 'overview'"
          :brief="verdict"
          :as-of="riskData?.generated_at"
          :kpis="overviewStrip"
          :currency="baseCurrency"
          chart-title="Receivables and payables"
          :chart-hint="exposureTrendHint"
          :exceptions="exceptions"
          exceptions-title="Needs attention"
          :empty="overviewEmpty"
          :sources="RISK_SOURCES.overview"
          :footnote="TAB_NOTES.overview"
          :retrieved="asOfDate"
        >
          <template #figure>
            <div class="flex flex-col gap-1 sm:items-end">
              <p class="text-sm text-ink-gray-7">Overall risk score</p>
              <p class="tnum text-2xl font-semibold text-ink-gray-9">{{ scoreText(summary.overallScore) }}</p>
              <div v-if="heatBands.length && scoreBandLabel" class="mt-1 w-56" role="img" :aria-label="`${scoreText(summary.overallScore)}, ${scoreBandLabel} band`">
                <div class="relative flex h-2 gap-px">
                  <div v-for="b in heatBands" :key="b.key" class="h-2 flex-1 first:rounded-l-full last:rounded-r-full" :class="BAND_FILL[b.key]" />
                  <span class="absolute -top-1 h-4 w-0.5 rounded bg-ink-gray-9" :style="{ left: `${Math.min(100, Math.max(0, summary.overallScore ?? 0))}%` }" />
                </div>
                <div class="mt-1 flex justify-between text-sm text-ink-gray-7"><span>Low</span><span>Critical</span></div>
              </div>
            </div>
          </template>

          <template #empty>
            <OverviewEmptyState
              title="No risk scores yet"
              text="Scores appear once the last 12 months hold invoices and ledger entries."
              :steps="['Receivables aging', 'Cash runway', 'Stockouts', 'GST filing']"
            />
          </template>

          <template v-if="exposureTrend.length" #chart>
            <IntelligenceChart
              :config="exposureTrendConfig"
              :value-format="(v) => fmtMoney(v, baseCurrency)"
              class="h-64 md:h-80"
            />
            <p v-if="receivablesVsPyConfig" class="mt-4 text-sm text-ink-gray-7">Change against the same month a year earlier. Red is more owed than a year ago.</p>
            <IntelligenceChart
              v-if="receivablesVsPyConfig"
              :config="receivablesVsPyConfig"
              :value-format="(v) => fmtMoney(v, baseCurrency)"
              class="mt-2 h-32 md:h-40"
            />
          </template>

          <template #panels>
            <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader title="Risk components" hint="Weighted into the overall score" variant="caption" :level="3" />
              <ul class="mt-4 grid grid-cols-2 gap-4">
                <li v-for="row in riskComponentRows" :key="row.label" class="min-w-0">
                  <p class="break-words text-sm text-ink-gray-8">
                    {{ row.label }} <span v-if="row.weight != null" class="tnum">({{ row.weight }}%)</span>
                  </p>
                  <div
                    class="my-1.5 h-1.5 rounded-full bg-surface-gray-3"
                    role="img"
                    :aria-label="severityAria(row.label, row.severity, row.display)"
                  >
                    <div
                      v-if="row.width"
                      class="h-1.5 rounded-full bg-accent"
                      :style="{ width: row.width }"
                    />
                  </div>
                  <p class="tnum text-sm font-semibold text-ink-gray-9">{{ row.display }}</p>
                  <p v-if="row.score === null && row.unmeasuredReason" class="text-sm text-ink-gray-7">{{ row.unmeasuredReason }}</p>
                  <p v-if="row.contribution != null" class="tnum text-sm text-ink-gray-7">Adds {{ formatCount(row.contribution, { decimals: 1 }) }} points</p>
                  <StatusDot v-if="row.category" :severity="row.severity" class="mt-0.5 text-sm" />
                </li>
              </ul>
            </section>

            <section class="flex min-w-0 flex-col rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader title="Receivables by age" :hint="agingHint" variant="caption" :level="3" />
              <ul v-if="agingRows.length" class="mt-4 flex flex-col gap-3">
                <li v-for="b in agingRows" :key="b.aging_bucket">
                  <button
                    type="button"
                    class="flex w-full min-w-0 flex-col gap-1.5 rounded text-left hover:bg-surface-gray-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4"
                    @click="drillDown.open(RISK_ENDPOINT, b.title, { metric: 'overdue_invoices', aging_bucket: b.aging_bucket })"
                  >
                    <span class="flex min-w-0 items-baseline justify-between gap-3 text-sm">
                      <span class="text-ink-gray-8">{{ b.aging_bucket }}</span>
                      <span class="tnum text-ink-gray-9"><span class="font-semibold">{{ formatCurrency(b.outstanding_amount) }}</span>, {{ plural(b.invoice_count, 'invoice') }}</span>
                    </span>
                    <span class="h-1.5 rounded-full bg-surface-gray-3" aria-hidden="true">
                      <span v-if="b.width" class="block h-1.5 rounded-full bg-accent" :style="{ width: b.width }" />
                    </span>
                  </button>
                </li>
              </ul>
              <p v-else class="mt-4 text-sm text-ink-gray-7">No receivables aging yet.</p>
              <button
                v-if="overduePayables.amount != null"
                type="button"
                class="mt-auto flex w-full items-baseline justify-between gap-3 border-t border-outline-gray-1 pt-3 text-left text-sm hover:bg-surface-gray-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4"
                @click="drillDown.open(RISK_ENDPOINT, 'Overdue payables', { metric: 'overdue_payables' })"
              >
                <span class="text-ink-gray-8">Overdue payables</span>
                <span class="tnum text-ink-gray-9"><span class="font-semibold">{{ formatCurrency(overduePayables.amount) }}</span>, {{ plural(overduePayables.count, 'bill') }}</span>
              </button>
            </section>

            <section v-if="riskRegister.length && heatRows.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6 lg:col-span-2">
              <SectionHeader title="Risk heat map" hint="Likelihood is each risk's current score; impact is a fixed severity weight" variant="caption" :level="3" />
              <div class="mt-4 flex flex-col gap-6 lg:flex-row">
                <div class="min-w-0 lg:w-1/2" aria-hidden="true">
                  <div class="grid gap-1" :style="{ gridTemplateColumns: `5rem repeat(${heatBands.length}, minmax(0, 1fr))` }">
                    <template v-for="row in heatRows" :key="row.label">
                      <span class="self-center pr-2 text-right text-sm text-ink-gray-7">{{ row.label }}</span>
                      <div
                        v-for="cell in row.cells"
                        :key="cell.key"
                        class="flex min-h-14 flex-wrap content-center items-center justify-center gap-1 rounded p-1"
                        :class="cell.severity === 'critical' ? 'bg-surface-red-3' : severityTint(cell.severity)"
                      >
                        <span
                          v-for="r in cell.risks"
                          :key="r.n"
                          class="tnum grid h-6 w-6 place-items-center rounded-full bg-ink-gray-9 text-sm font-medium text-canvas"
                          :title="r.name"
                        >{{ r.n }}</span>
                      </div>
                    </template>
                    <span />
                    <span v-for="b in heatBands" :key="b.key" class="pt-1 text-center text-sm text-ink-gray-7">{{ b.label }}</span>
                  </div>
                  <p class="mt-2 text-center text-sm text-ink-gray-7">Impact, left to right. Likelihood, bottom to top.</p>
                </div>
                <ol class="min-w-0 flex-1 divide-y divide-outline-gray-1">
                  <li v-for="r in riskRegister" :key="r.n" class="flex items-center gap-3 py-2">
                    <span class="tnum grid h-6 w-6 shrink-0 place-items-center rounded-full bg-ink-gray-9 text-sm font-medium text-canvas">{{ r.n }}</span>
                    <div class="min-w-0 flex-1">
                      <p class="truncate text-sm font-medium text-ink-gray-9">{{ r.name }}</p>
                      <p class="tnum text-sm text-ink-gray-7">Likelihood {{ r.probability == null ? NO_VALUE : formatCount(Math.round(r.probability)) }}, impact {{ formatCount(Math.round(r.impact)) }}</p>
                    </div>
                    <div class="flex shrink-0 flex-col items-end">
                      <span class="tnum text-sm font-semibold text-ink-gray-9">{{ scoreText(r.risk_score) }}</span>
                      <StatusDot :severity="r.risk_category ?? 'none'" class="text-sm" />
                    </div>
                  </li>
                </ol>
              </div>
            </section>
          </template>
        </OverviewTemplate>

        <!-- Credit risk -->
        <template v-if="activeTab === 'credit'">
          <InsightBanner :brief="bannerOf(tabBriefs.credit)" />
          <StatStrip :items="creditStrip" :currency="baseCurrency" />
          <AttentionList v-if="briefItems.credit.length" :items="briefItems.credit" :level="2" />

          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Receivables aging" :level="2" />
            <div class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5 [&>:last-child]:col-span-2 sm:[&>:last-child]:col-span-1">
              <KpiCard
                v-for="bucket in creditData.aging_analysis"
                :key="bucket.aging_bucket"
                :label="bucket.aging_bucket"
                :amount="bucket.outstanding_amount"
                :currency="baseCurrency"
                :sublabel="plural(bucket.invoice_count, 'invoice')"
                variant="tile"
                clickable
                @click="drillDown.open(RISK_ENDPOINT, bucket.aging_bucket === 'Current' ? 'Current, not yet due' : bucket.aging_bucket + ' overdue', { metric: 'overdue_invoices', aging_bucket: bucket.aging_bucket })"
              />
            </div>
          </section>

          <section v-if="tierStrip.length" class="flex min-w-0 flex-col gap-2">
            <SectionHeader variant="caption" title="Customers by risk tier" hint="All scored customers, last 12 months" :level="2" />
            <StatStrip :items="tierStrip" />
          </section>

          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Customer risk scores" :hint="joinHint(creditData.customer_risk_scores_basis, unmarkedNote(customerCommon))" :level="2" />
            <div class="mt-4 overflow-x-auto">
              <List class="min-w-[780px] list-row-px-4 text-sm text-ink-gray-8 tnum" aria-label="Customer risk scores" :columns="CUSTOMER_RISK_COLS" :row-height="48">
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Customer</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Outstanding</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Average overdue days</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Maximum overdue days</ListHeaderCell>
                  <ListHeaderCell class="pl-4">Risk</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Risk score</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Weighted exposure</ListHeaderCell>
                </ListHeader>
                <ListRows :items="capRows('customers', creditData.customer_risk_scores)" row-key="customer" v-slot="{ item: customer }">
                  <ListRow>
                    <ListCell><button type="button" class="line-clamp-2 break-words text-left hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4" :title="`Open overdue invoices for ${customer.customer_name ?? customer.customer}`" @click="drillCustomer(customer)">{{ customer.customer_name ?? customer.customer }}</button></ListCell>
                    <ListCell class="justify-end">{{ formatCurrency(customer.outstanding) }}</ListCell>
                    <ListCell class="justify-end">{{ fmtInt(customer.avg_overdue_days) }}</ListCell>
                    <ListCell class="justify-end">{{ fmtInt(customer.max_overdue_days) }}</ListCell>
                    <ListCell class="pl-4"><StatusDot v-if="marked(customer.risk_category, customerCommon)" :severity="customer.risk_category" /></ListCell>
                    <ListCell class="justify-end font-medium">{{ scoreText(customer.risk_score) }}</ListCell>
                    <ListCell class="justify-end">{{ formatCurrency(exposure(customer)) }}</ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>
            <ShowAllRow v-model="expanded.customers" :total="creditData.customer_risk_scores?.length ?? 0" />
          </section>
        </template>

        <!-- Payables risk -->
        <template v-if="activeTab === 'payables'">
          <InsightBanner :brief="bannerOf(tabBriefs.payables)" />
          <StatStrip :items="payablesStrip" :currency="baseCurrency" />
          <AttentionList v-if="briefItems.payables.length" :items="briefItems.payables" :level="2" />

          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Payables aging" :level="2" />
            <div class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5 [&>:last-child]:col-span-2 sm:[&>:last-child]:col-span-1">
              <KpiCard
                v-for="bucket in payablesData.aging_analysis"
                :key="bucket.aging_bucket"
                :label="bucket.aging_bucket"
                :amount="bucket.outstanding_amount"
                :currency="baseCurrency"
                :sublabel="plural(bucket.invoice_count, 'bill')"
                variant="tile"
                clickable
                @click="drillDown.open(RISK_ENDPOINT, bucket.aging_bucket === 'Current' ? 'Payables, not yet due' : bucket.aging_bucket + ' overdue payables', { metric: 'overdue_payables', aging_bucket: bucket.aging_bucket })"
              />
            </div>
          </section>

          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Supplier risk scores" :hint="joinHint(supplierBasis, unmarkedNote(supplierCommon))" :level="2" />
            <div class="mt-4 overflow-x-auto">
              <List class="min-w-[680px] list-row-px-4 text-sm text-ink-gray-8 tnum" aria-label="Supplier risk scores" :columns="SUPPLIER_RISK_COLS" :row-height="48">
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Supplier</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Outstanding</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Average overdue days</ListHeaderCell>
                  <ListHeaderCell class="pl-4">Risk</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Risk score</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Weighted exposure</ListHeaderCell>
                </ListHeader>
                <ListRows :items="capRows('suppliers', payablesData.supplier_risk_scores)" row-key="supplier" v-slot="{ item: supplier }">
                  <ListRow>
                    <ListCell><button type="button" class="line-clamp-2 break-words text-left hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4" :title="`Open overdue bills for ${supplier.supplier_name ?? supplier.supplier}`" @click="drillSupplier(supplier)">{{ supplier.supplier_name ?? supplier.supplier }}</button></ListCell>
                    <ListCell class="justify-end">{{ formatCurrency(supplier.outstanding) }}</ListCell>
                    <ListCell class="justify-end">{{ fmtInt(supplier.avg_overdue_days) }}</ListCell>
                    <ListCell class="pl-4"><StatusDot v-if="marked(supplier.risk_category, supplierCommon)" :severity="supplier.risk_category" /></ListCell>
                    <ListCell class="justify-end font-medium">{{ scoreText(supplier.risk_score) }}</ListCell>
                    <ListCell class="justify-end">{{ formatCurrency(exposure(supplier)) }}</ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>
            <ShowAllRow v-model="expanded.suppliers" :total="payablesData.supplier_risk_scores?.length ?? 0" />
          </section>
        </template>

        <!-- Cash flow risk -->
        <template v-if="activeTab === 'cashflow'">
          <InsightBanner :brief="bannerOf(tabBriefs.cashflow)" />
          <StatStrip :items="cashflowStrip" :currency="baseCurrency" />
          <AttentionList v-if="briefItems.cashflow.length" :items="briefItems.cashflow" :level="2" />

          <div class="grid grid-cols-1 gap-6">
            <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Overdue days trend" hint="Average days late per invoice, by month raised" :level="2" />
              <IntelligenceChart
                v-if="cashflowData.overdue_days_trend?.length"
                :config="overdueTrendConfig"
                class="mt-4 h-64"
              />
              <p v-else class="mt-4 text-sm text-ink-gray-7">No overdue trend data yet.</p>
            </section>

            <section v-if="cashForecastWeekly.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Cash balance, actual and forecast" hint="Solid is actual book cash; dotted is the forecast with its lower and upper bound" :level="2" />
              <IntelligenceChart
                v-if="cashForecastConfig"
                :config="cashForecastConfig"
                :value-format="(v) => fmtMoney(v, baseCurrency)"
                class="mt-4 h-64"
              />
              <!-- The weekly table stays for screen readers; the chart carries the picture. -->
              <div class="sr-only">
                <List class="min-w-[360px] text-sm text-ink-gray-8 tnum" aria-label="Forecast cash position by week with its range" :columns="WEEKLY_FORECAST_COLS" :row-height="40">
                  <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                    <ListHeaderCell>Date</ListHeaderCell>
                    <ListHeaderCell class="justify-end">Forecast</ListHeaderCell>
                    <ListHeaderCell class="justify-end">Range</ListHeaderCell>
                  </ListHeader>
                  <ListRows :items="cashForecastWeekly" row-key="ds" v-slot="{ item: row }">
                    <ListRow>
                      <ListCell>{{ formatDate(row.ds) }}</ListCell>
                      <ListCell class="justify-end font-medium" :class="row.yhat < 0 ? 'text-neg' : 'text-ink-gray-9'">
                        {{ fmtMoney(row.yhat, baseCurrency) }}
                      </ListCell>
                      <ListCell class="justify-end text-ink-gray-7">
                        <span class="truncate">{{ band(row.yhat_lower, row.yhat_upper) }} to {{ bandHigh(row.yhat_lower, row.yhat_upper) }}</span>
                      </ListCell>
                    </ListRow>
                  </ListRows>
                </List>
              </div>
            </section>
          </div>

          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Revenue concentration" :hint="concentrationLimit != null ? `Top ${topN} customers by revenue share. The line marks the ${concentrationLimit}% limit.` : `Top ${topN} customers by revenue share`" :level="2" />
            <ul class="mt-2 divide-y divide-outline-gray-1">
              <li v-for="customer in cashflowData.customer_concentration" :key="customer.customer" class="py-3">
                <div class="flex items-baseline justify-between gap-3">
                  <div class="min-w-0">
                    <p class="truncate text-sm font-medium text-ink-gray-9">{{ customer.customer_name ?? customer.customer }}</p>
                    <p class="tnum text-sm text-ink-gray-7">{{ formatCurrency(customer.revenue) }}</p>
                  </div>
                  <div class="flex shrink-0 items-center gap-3">
                    <StatusDot v-if="concentrationLimit != null && customer.revenue_share > concentrationLimit" severity="high" :label="`Above ${concentrationLimit}%`" class="text-sm" />
                    <span class="tnum text-sm font-semibold text-ink-gray-9">{{ fmtPct(customer.revenue_share) }}</span>
                  </div>
                </div>
                <div class="relative mt-2 h-1.5 rounded-full bg-surface-gray-3" aria-hidden="true">
                  <div v-if="customer.revenue_share != null" class="h-1.5 rounded-full bg-accent" :style="{ width: `${Math.min(100, Number(customer.revenue_share))}%` }" />
                  <div v-if="concentrationLimit != null" class="absolute -inset-y-0.5 w-px bg-ink-gray-9" :style="{ left: `${concentrationLimit}%` }" />
                </div>
              </li>
            </ul>
          </section>
        </template>

        <!-- Operational risk -->
        <template v-if="activeTab === 'operational'">
          <InsightBanner :brief="bannerOf(tabBriefs.operational)" />
          <StatStrip :items="operationalStrip" :currency="baseCurrency" />
          <AttentionList v-if="briefItems.operational.length" :items="briefItems.operational" :level="2" />

          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Inventory risk by item group" :level="2" />
            <div class="mt-4 overflow-x-auto">
              <List class="min-w-[600px] list-row-px-4 text-sm text-ink-gray-8 tnum" aria-label="Inventory risk by item group" :columns="INVENTORY_COLS" :row-height="40">
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Item group</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Total items</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Stockout items</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Stock value</ListHeaderCell>
                  <ListHeaderCell class="pl-4">Risk</ListHeaderCell>
                </ListHeader>
                <ListRows :items="capRows('inventory', operationalData.inventory_risks)" row-key="item_group" v-slot="{ item: risk }">
                  <ListRow>
                    <ListCell><span class="truncate">{{ risk.item_group }}</span></ListCell>
                    <ListCell class="justify-end">{{ fmtInt(risk.total_items) }}</ListCell>
                    <ListCell class="justify-end" :class="risk.stockout_items > 0 ? 'font-semibold text-ink-gray-9' : ''">{{ fmtInt(risk.stockout_items) }}</ListCell>
                    <ListCell class="justify-end">{{ formatCurrency(risk.stock_value) }}</ListCell>
                    <ListCell class="pl-4"><StatusDot :severity="risk.risk_category" /></ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>
            <ShowAllRow v-model="expanded.inventory" :total="operationalData.inventory_risks?.length ?? 0" />
          </section>

          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Supplier delivery reliability" :hint="unmarkedNote(deliveryCommon)" :level="2" />
            <div class="mt-4 overflow-x-auto">
              <List class="min-w-[680px] list-row-px-4 text-sm text-ink-gray-8 tnum" aria-label="Supplier delivery reliability" :columns="SUPPLIER_DELIVERY_COLS" :row-height="40">
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Supplier</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Total orders</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Total value</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Average delay</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Cancelled</ListHeaderCell>
                  <ListHeaderCell class="pl-4">Delivery risk</ListHeaderCell>
                </ListHeader>
                <ListRows :items="capRows('delivery', operationalData.supplier_performance)" row-key="supplier" v-slot="{ item: supplier }">
                  <ListRow>
                    <ListCell><span class="truncate">{{ supplier.supplier_name ?? supplier.supplier }}</span></ListCell>
                    <ListCell class="justify-end">{{ fmtInt(supplier.total_orders) }}</ListCell>
                    <ListCell class="justify-end">{{ formatCurrency(supplier.total_value) }}</ListCell>
                    <ListCell class="justify-end">{{ delayText(supplier.avg_delay_days) }}</ListCell>
                    <ListCell class="justify-end">{{ fmtInt(supplier.cancelled_orders) }}</ListCell>
                    <ListCell class="pl-4"><StatusDot v-if="marked(supplier.risk_category, deliveryCommon)" :severity="supplier.risk_category" /></ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>
            <ShowAllRow v-model="expanded.delivery" :total="operationalData.supplier_performance?.length ?? 0" />
          </section>

          <!-- Approval time and downtime are null in the payload (not instrumented). -->
          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Process indicators" :level="2" />
            <dl class="mt-2 divide-y divide-outline-gray-1">
              <div v-for="p in processIndicators" :key="p.label" class="flex items-baseline justify-between gap-4 py-3">
                <div class="min-w-0">
                  <dt class="text-sm font-medium text-ink-gray-9">{{ p.label }}</dt>
                  <dd class="text-sm text-ink-gray-7">{{ p.note }}</dd>
                </div>
                <dd class="tnum shrink-0 text-lg font-semibold text-ink-gray-9">{{ p.display }}</dd>
              </div>
            </dl>
          </section>
        </template>

        <!-- Compliance risk -->
        <template v-if="activeTab === 'compliance'">
          <InsightBanner :brief="bannerOf(tabBriefs.compliance)" />
          <AttentionList v-if="briefItems.compliance.length" :items="briefItems.compliance" :level="2" />

          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="GST compliance status" hint="GSTR-1 and GSTR-3B filing, e-invoice coverage" :level="2" />
            <div class="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <KpiCard
                label="GSTR-1 status"
                :value="complianceData.gst_status?.gstr1_status"
                :sublabel="complianceData.gst_status?.gstr1_latest_period ? `Latest: ${formatReturnPeriod(complianceData.gst_status.gstr1_latest_period)}` : undefined"
                variant="tile"
              >
                <template v-if="dot(gstStatusSeverity(complianceData.gst_status?.gstr1_status))" #footer>
                  <StatusDot :severity="dot(gstStatusSeverity(complianceData.gst_status?.gstr1_status))" class="text-sm" />
                </template>
              </KpiCard>
              <KpiCard
                label="GSTR-3B status"
                :value="complianceData.gst_status?.gstr3b_status"
                :sublabel="complianceData.gst_status?.gstr3b_latest_period ? `Latest: ${formatReturnPeriod(complianceData.gst_status.gstr3b_latest_period)}` : undefined"
                variant="tile"
              >
                <template v-if="dot(gstStatusSeverity(complianceData.gst_status?.gstr3b_status))" #footer>
                  <StatusDot :severity="dot(gstStatusSeverity(complianceData.gst_status?.gstr3b_status))" class="text-sm" />
                </template>
              </KpiCard>
              <KpiCard
                label="E-invoice coverage"
                :percent="complianceData.gst_status?.einvoice_coverage_pct ?? null"
                variant="tile"
              >
                <template v-if="coverageSeverity" #footer>
                  <StatusDot :severity="coverageSeverity" readiness class="text-sm" />
                </template>
              </KpiCard>
              <KpiCard
                label="E-invoice pending value"
                :amount="complianceData.gst_status?.einvoice_pending_value"
                :currency="baseCurrency"
                variant="tile"
              >
                <template v-if="(complianceData.gst_status?.einvoice_pending_value || 0) > 0" #footer>
                  <StatusDot severity="high" class="text-sm" />
                </template>
              </KpiCard>
            </div>
          </section>

          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Document completeness audit" :level="2" />
            <div class="mt-4 overflow-x-auto">
              <List class="min-w-[520px] list-row-px-4 text-sm text-ink-gray-8 tnum" aria-label="Document completeness audit" :columns="DOC_AUDIT_COLS" :row-height="40">
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Document type</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Total documents</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Incomplete</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Completion rate</ListHeaderCell>
                </ListHeader>
                <ListRows :items="complianceData.document_audit ?? []" row-key="document_type" v-slot="{ item: doc }">
                  <ListRow>
                    <ListCell><span class="truncate">{{ doc.document_type }}</span></ListCell>
                    <ListCell class="justify-end">{{ fmtInt(doc.total_docs) }}</ListCell>
                    <ListCell class="justify-end" :class="doc.incomplete_docs > 0 ? 'font-semibold text-ink-gray-9' : ''">{{ fmtInt(doc.incomplete_docs) }}</ListCell>
                    <ListCell class="justify-end">
                      <StatusDot :severity="docSeverity(doc)" :label="fmtPct(docRate(doc))" />
                    </ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>
          </section>

          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="GST and PAN registration" :level="2" />
            <ul class="mt-2 divide-y divide-outline-gray-1">
              <li
                v-for="license in complianceData.licenses"
                :key="license.license_type"
                class="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-3"
              >
                <div class="min-w-0">
                  <p class="text-sm font-medium text-ink-gray-9">{{ license.license_type }}</p>
                  <p class="break-words text-sm text-ink-gray-7">Registration no.: {{ license.reference ?? NO_VALUE }}</p>
                </div>
                <div class="flex items-center gap-3 text-sm">
                  <span class="text-ink-gray-8">{{ license.status ?? NO_VALUE }}</span>
                  <StatusDot v-if="license.risk_level" :severity="license.risk_level" />
                </div>
              </li>
            </ul>
          </section>
        </template>

        <!-- Predictive analytics -->
        <template v-if="activeTab === 'predictive'">
          <InsightBanner :brief="predictiveBanner" />
          <StatStrip :items="predictiveStrip" :currency="baseCurrency" />
          <AttentionList :items="warningItems" title="Early warnings" :level="2" empty-text="No early warnings at this time." />

          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Payment delay risk forecast" :hint="unmarkedNote(paymentCommon)" :level="2" />
            <div v-if="predictiveData.payment_risk_forecast?.high_risk_customers?.length" class="mt-4 overflow-x-auto">
              <List class="min-w-[520px] list-row-px-4 text-sm text-ink-gray-8 tnum" aria-label="Payment delay risk forecast" :columns="PAYMENT_DELAY_COLS" :row-height="40">
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell>Customer</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Average delay days</ListHeaderCell>
                  <ListHeaderCell class="pl-4">Risk</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Risk score</ListHeaderCell>
                </ListHeader>
                <ListRows :items="predictiveData.payment_risk_forecast?.high_risk_customers ?? []" row-key="customer" v-slot="{ item: customer }">
                  <ListRow>
                    <ListCell><button type="button" class="truncate text-left hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4" :title="`Open overdue invoices for ${customer.customer_name ?? customerNames.get(customer.customer) ?? customer.customer}`" @click="drillCustomer({ customer: customer.customer, customer_name: customer.customer_name ?? customerNames.get(customer.customer) })">{{ customer.customer_name ?? customerNames.get(customer.customer) ?? customer.customer }}</button></ListCell>
                    <ListCell class="justify-end">{{ fmtInt(customer.avg_delay_days) }}</ListCell>
                    <ListCell class="pl-4"><StatusDot v-if="marked(customer.risk_category, paymentCommon)" :severity="customer.risk_category" /></ListCell>
                    <ListCell class="justify-end font-medium">{{ scoreText(customer.risk_score) }}</ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>
            <p v-else class="mt-4 text-sm text-ink-gray-7">No high-risk payment patterns detected.</p>
          </section>

          <!-- Window and total come from the payload; stale when the last forecast date is before the as-of date. -->
          <section v-if="revenueForecast" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Revenue forecast" :hint="revenueForecast.method" :level="2" />
            <dl class="mt-4 grid grid-cols-2 gap-4 text-sm md:grid-cols-4">
              <div><dt class="text-ink-gray-7">Window</dt><dd class="tnum text-ink-gray-9">{{ revenueForecast.window }}</dd></div>
              <div><dt class="text-ink-gray-7">Total forecasted</dt><dd class="tnum text-ink-gray-9">{{ revenueForecast.total }}</dd></div>
              <div><dt class="text-ink-gray-7">Trend</dt><dd class="tnum text-ink-gray-9">{{ revenueForecast.trend }}</dd></div>
              <div><dt class="text-ink-gray-7">Data points</dt><dd class="tnum text-ink-gray-9">{{ revenueForecast.points }}</dd></div>
            </dl>
            <IntelligenceChart
              v-if="revenueForecastConfig"
              :config="revenueForecastConfig"
              :value-format="(v) => fmtMoney(v, baseCurrency)"
              class="mt-4 h-64"
            />
            <p v-if="revenueForecast.stale" class="mt-4 text-sm text-warn">The forecast window ends before the as-of date, so no forward-looking revenue forecast is available. Re-run the model.</p>
          </section>
        </template>

        <!-- Ledger anomalies -->
        <template v-if="activeTab === 'ledger'">
          <InsightBanner :brief="bannerOf(tabBriefs.ledger)" />
          <AttentionList :items="anomalyItems" title="Invoice-day anomalies" :level="2" empty-text="No anomalies detected in recent data." />

          <!-- The ledger scan is issued on mount, so it runs on request. -->
          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Ledger entries ranked by anomaly score" hint="Scans the last 12 months of ledger entries when run" :level="2" />
            <div v-if="!showLedger" class="mt-4"><Button variant="outline" @click="showLedger = true">Run ledger scan</Button></div>
            <LedgerAnomalies v-else class="mt-4" />
          </section>
        </template>

        <footer v-if="activeTab !== 'overview'" class="flex flex-col gap-1 text-sm text-ink-gray-7">
          <p>{{ sourceLine }}</p>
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
  </div>
</template>
