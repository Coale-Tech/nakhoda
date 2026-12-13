<script setup lang="ts">
defineOptions({ name: 'HRIntelligence' })
import { Tabs } from 'frappe-ui'
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { Users } from 'lucide-vue-next'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import { prioritySeverity, ragSeverity, type Severity } from '../utils/status'
import { fmtInt, fmtMoney, fmtPct, fmtSigned, formatCount, formatDate, NO_VALUE } from '../utils/format'
import { FISCAL_PERIOD_RANGES } from '../utils/dateRangePresets'
import { dashboardTitle } from '../helpers/dashboards'
import IntelligenceDateFilter from '../components/IntelligenceDateFilter.vue'
import { useDrillDown } from '../composables/useDrillDown'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import KpiCard from '../components/KpiCard.vue'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import SectionHeader from '../components/SectionHeader.vue'
import AttentionList, { type AttentionItem } from '../components/AttentionList.vue'
import InsightBanner from '../components/InsightBanner.vue'
import StatusDot from '../components/StatusDot.vue'
import type { Brief } from '../components/TabBrief.vue'
import RefreshButton from '../components/RefreshButton.vue'
import StatStrip, { type StatItem } from '../components/StatStrip.vue'
import SkeletonBlock from '../components/SkeletonBlock.vue'
import IntelligenceChart from '../components/IntelligenceChart.vue'
import OverviewEmptyState from '../components/OverviewEmptyState.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { gapText, NO_PLAN_HEADLINE, planBasis, planRows, positionLabel, type WorkforcePlan } from './workforcePlan'

// ─── Payload interfaces (confirmed against insights/ml/hr_intelligence.py) ───

interface HeadcountMetrics {
  total_employees?: number
  new_hires?: number
  exits?: number
  net_growth?: number
  growth_rate_pct?: number
  hire_rate_pct?: number
  /** Employees on the books the day before the period starts, counted from joining/relieving dates. */
  opening_headcount?: number
  largest_department?: string
  smallest_department?: string
  department_count?: number
  headcount_health?: string
  /** Closing count: opening plus `net_growth`, the two numbers the headcount chart plots. */
  closing_headcount?: number
  headcount_basis?: string
  /** Employees on the books the day before each point: the day before the period, every month end in it, and its last day. */
  headcount_trend?: { date: string; label: string; headcount: number }[]
  /** The same points one year earlier (PY); `aligned_to` is the current point each one pairs with. */
  headcount_trend_prior?: { date: string; aligned_to: string; headcount: number }[]
  /** New hires and exits in the period of equal length just before this one. */
  prior_new_hires?: number
  prior_exits?: number
  /** True below 30 active employees, where one person moves a rate by several points. */
  small_sample?: boolean
  /** Opening + hires - exits + other = closing; `other` is the gap when the three flows do not add up. */
  headcount_flow_basis?: string
  headcount_flow_gap?: number
}

interface AttritionMetrics {
  label?: string
  period_label?: string
  attrition_rate_pct?: number
  total_exits?: number
  voluntary_exits?: number
  involuntary_exits?: number
  voluntary_rate_pct?: number
  involuntary_rate_pct?: number
  attrition_risk_level?: string
  benchmark_comparison?: string
}

interface PayrollMetrics {
  total_payroll_cost?: number | null
  average_salary?: number | null
  cost_per_employee?: number | null
  employees_on_payroll?: number | null
  deduction_rate_pct?: number | null
  payroll_efficiency?: string
  /** Set only when payroll_efficiency is 'no_data' -- explains an
   *  otherwise-unexplained zero (no Salary Slip table, or none in period)
   *  instead of leaving the reader to guess whether ₹0 is real or broken. */
  payroll_data_note?: string
  period_start?: string
  period_end?: string
}

interface AttendanceMetrics {
  attendance_rate_pct?: number
  late_arrivals?: number
  late_arrival_rate_pct?: number
  total_attendance_records?: number
  total_in_checkins?: number
  present_days?: number
  absent_days?: number
  half_day_days?: number
  on_leave_days?: number
  work_from_home_days?: number
  effective_present_days?: number
  attendance_rate_basis?: string
  present_rate_pct?: number
  attendance_health?: string
  productivity_indicator?: string
}

interface LeaveMetrics {
  total_leave_applications?: number
  total_leave_days?: number
  average_days_per_application?: number
  leave_utilization?: string
  leave_pattern?: string
}

interface EngagementIndicators {
  engagement_score?: number
  engagement_level?: string
  /** Per-dimension contribution in bucketed points (10/15/20/30/40). Sum equals `engagement_score`. */
  key_indicators?: {
    attendance_contribution?: number
    retention_contribution?: number
    leave_pattern_contribution?: number
  }
  /** Raw underlying metrics exposed for diagnosis; prefixed `_` so the dashboard does not need them. */
  _raw?: {
    attendance_rate_pct?: number
    retention_rate_pct?: number
    leave_pattern_days?: number
    leave_applications_count?: number
  }
}

interface DeptValues {
  headcount?: number
  count?: number
  /** Null when the department is under the staff floor or has no salary slips. */
  payroll_cost?: number | null
  cost_per_employee?: number | null
  avg_cost?: number
}

interface DepartmentHealth {
  department_metrics?: Record<string, DeptValues>
  highest_cost_department?: string
  largest_department?: string
  total_departments?: number
  min_department_staff?: number
  message?: string
}

interface CompensationAnalysis {
  median_salary?: number
  salary_variance?: number
  highest_paying_dept?: string
  lowest_paying_dept?: string
  pay_ratio?: number
  pay_equity_status?: string
}

interface AttritionRisk {
  risk_level?: string
  risk_score?: number
  risk_factors?: string[]
  predicted_attrition_rate?: number
  /** The period's actual rate (AC), beside the forecast. */
  current_attrition_rate?: number
  predicted_attrition_basis?: string
  recommended_actions?: string[]
}

interface HiringForecast {
  projected_exits_next_quarter?: number
  growth_based_hiring?: number
  total_hiring_need?: number
  hiring_urgency?: string
  period_days?: number
  /** Exits in the selected period (AC), the base the forecast is scaled from. */
  exits_in_period?: number
  projection_basis?: string
}

/** Recommendation item from _generate_hr_recommendations.
 *  Python returns priority/category/title/description/actions[].
 *  Template also accesses impact (guarded by v-if) which is not in the Python source. */
interface HRRecommendation {
  priority?: string
  category?: string
  title?: string
  description?: string
  actions?: string[]
  impact?: string  // [INFERENCE] not in Python source; guarded by v-if in template
}


/** Row in workforce_composition.employment_type_distribution.
 *  API returns employment_type or type (both optional; exactly one is present). */
interface EmploymentTypeRow {
  employment_type?: string
  type?: string
  count: number
}

/** Row in workforce_composition.department_distribution. */
interface DepartmentDistRow {
  department: string
  count: number
}

interface WorkforceComposition {
  department_distribution?: DepartmentDistRow[]
  employment_type_distribution?: EmploymentTypeRow[]
  gender_ratios?: Record<string, number>
  diversity_score?: number
}

/** Top-level payload for nakhoda.api.intelligence.hr.get_hr_overview */
interface HRPayload {
  period?: string
  period_start?: string
  period_end?: string
  generated_at?: string
  /** Company reporting currency. Sent so payroll figures are never labelled by a literal. */
  base_currency?: string
  tab_briefs?: Record<string, Brief>
  company?: string
  headcount_metrics?: HeadcountMetrics
  attrition_metrics?: AttritionMetrics
  payroll_metrics?: PayrollMetrics
  /** Payroll of the same window one year earlier (PY). */
  payroll_metrics_prior?: PayrollMetrics
  attendance_metrics?: AttendanceMetrics
  leave_metrics?: LeaveMetrics
  workforce_composition?: WorkforceComposition
  department_health?: DepartmentHealth
  compensation_analysis?: CompensationAnalysis
  engagement_indicators?: EngagementIndicators
  attrition_risk?: AttritionRisk
  hiring_forecast?: HiringForecast
  /** Approved positions per designation from the Staffing Plans in force today, against active employees. */
  workforce_plan?: WorkforcePlan
  recommendations?: HRRecommendation[]
  raw_data?: Record<string, unknown>
}

const HR_ENDPOINT = 'nakhoda.api.intelligence.hr.get_hr_detail'
const route = useRoute()
const drillDown = useDrillDown()

const period = ref('TTM')

const tabIndex = ref(0)
const tabs = [
  { id: 'overview', label: 'Workforce overview', value: 0 },
  { id: 'attrition', label: 'Attrition & retention', value: 1 },
  { id: 'payroll', label: 'Payroll & compensation', value: 2 },
  { id: 'department', label: 'Department health', value: 3 },
  { id: 'planning', label: 'Workforce planning', value: 4 },
]
const activeTab = computed(() => tabs[tabIndex.value]?.id ?? 'overview')
const tabBriefs = computed(() => data.value?.tab_briefs ?? {})
/** Banner without the detail rows the list under it already carries. */
const bannerOf = (b?: Brief | null): Brief | undefined => (b ? (b.actions?.length ? { ...b, details: undefined } : b) : undefined)
const actionItems = (b?: Brief | null): AttentionItem[] =>
  (b?.actions ?? []).map(a => ({
    severity: b?.severity,
    text: a.title,
    consequence: a.impact ? `${a.impact}: ${a.text}` : a.text,
  }))
const briefItems = computed(() => ({
  attrition: actionItems(tabBriefs.value.attrition),
  department: actionItems(tabBriefs.value.department),
  payroll: actionItems(tabBriefs.value.payroll),
  planning: actionItems(tabBriefs.value.planning),
}))
const noun = (n: number, one: string) => `${fmtInt(n)} ${n === 1 ? one : `${one}s`}`
/** Attrition is flagged above this rate: the limit the server uses for its risk score and verdict. */
const ATTRITION_HIGH_PCT = 15
/** Attendance is flagged below this rate: a limit set on this page, not one the server sends. */
const ATTENDANCE_FLOOR_PCT = 92
/** Average pay spread between departments is flagged above this ratio (the server's pay equity limit). */
const PAY_RATIO_LIMIT = 3
const HR_SOURCES = ['Employee', 'Salary Slip', 'Attendance', 'Leave Application']
/** Approved positions against active employees: absent on a payload from before the panel existed, never zero when no plan is in force. */
const workforcePlan = computed<WorkforcePlan | null>(() => data.value?.workforce_plan ?? null)
const planTableRows = computed(() =>
  planRows(workforcePlan.value).map((r, i) => ({ ...r, key: `${r.department ?? ''}|${r.designation ?? ''}|${i}`, label: positionLabel(r), gapText: gapText(r) })),
)
const planHint = computed(() => planBasis(workforcePlan.value?.plans))
/** Below the headcount floor a rate is greyed, carries its base as `n =`, and has no variance. */
const small = computed(() => !!data.value?.headcount_metrics?.small_sample)
const sampleN = computed(() => `n = ${fmtInt(data.value?.headcount_metrics?.total_employees)}`)
const periodRange = computed(() => (data.value?.period_start && data.value?.period_end ? `${data.value.period_start}..${data.value.period_end}` : ''))
const attritionStrip = computed<StatItem[]>(() => {
  const am = data.value?.attrition_metrics
  const rate = am?.attrition_rate_pct
  const forecast = data.value?.attrition_risk?.predicted_attrition_rate
  const muted = small.value
  return [
    { label: am?.label ?? 'Attrition rate', percent: rate ?? null, sublabel: muted ? sampleN.value : `Flagged above ${ATTRITION_HIGH_PCT}%`, muted },
    { label: 'Exits', value: am?.total_exits ?? null },
    { label: 'Voluntary exits', value: am?.voluntary_exits ?? null },
    { label: 'Involuntary exits', value: am?.involuntary_exits ?? null },
    {
      label: 'Attrition rate, FC',
      percent: forecast ?? null,
      sublabel: muted ? `Next period, ${sampleN.value}` : `Next period; AC ${fmtPct(rate)}`,
      delta: forecast == null || rate == null ? null : forecast - rate,
      deltaBasis: 'FC',
      deltaUnit: 'pp',
      neutral: true,
      muted,
    },
  ]
})

interface BridgeStep {
  key: string
  label: string
  value: number
  total: boolean
  prior?: number | null
  bottom: number
  height: number
}
/** Opening + hires - exits (+ other) = closing, drawn as a waterfall from the server's own flow counts. */
const bridge = computed<BridgeStep[]>(() => {
  const hc = data.value?.headcount_metrics
  if (!hc) return []
  const gap = hc.headcount_flow_gap ?? 0
  const steps: { key: string; label: string; value: number; total: boolean; prior?: number | null }[] = [
    { key: 'open', label: 'Opening', value: openingHeadcount.value, total: true },
    { key: 'hires', label: 'Hires', value: hc.new_hires ?? 0, total: false, prior: hc.prior_new_hires },
    { key: 'exits', label: 'Exits', value: -(hc.exits ?? 0), total: false, prior: hc.prior_exits },
    ...(gap ? [{ key: 'other', label: 'Other changes', value: gap, total: false }] : []),
    { key: 'close', label: 'Closing', value: closingHeadcount.value, total: true },
  ]
  let level = 0
  const spans = steps.map((s) => {
    const from = s.total ? 0 : level
    level = s.total ? s.value : level + s.value
    return { ...s, lo: Math.min(from, level), hi: Math.max(from, level) }
  })
  const top = Math.max(1, ...spans.map((s) => s.hi))
  return spans.map((s) => {
    const height = ((s.hi - s.lo) / top) * 100
    return { ...s, bottom: (s.lo / top) * 100, height: height > 0 ? Math.max(height, 1.5) : 0 }
  })
})
/** One 100% bar over the attendance records: every record is in exactly one segment. */
const attendanceShares = computed(() => {
  const a = data.value?.attendance_metrics
  const total = a?.total_attendance_records ?? 0
  if (!total) return []
  const present = a?.present_days ?? 0
  const absent = a?.absent_days ?? 0
  return [
    { key: 'present', label: 'Present', count: present, fill: 'bg-accent text-canvas' },
    { key: 'other', label: 'Half day, leave or remote', count: Math.max(0, total - present - absent), fill: 'bg-surface-gray-3 text-ink-gray-9' },
    { key: 'absent', label: 'Absent', count: absent, fill: 'bg-surface-gray-4 text-ink-gray-9' },
  ].map((s) => ({ ...s, pct: (s.count / total) * 100 }))
})
/** Late arrivals are counted against check-ins, not records, so they sit outside the bar with their own base. */
const lateNote = computed(() => {
  const a = data.value?.attendance_metrics
  return a?.total_in_checkins ? `Late arrivals: ${fmtPct(a.late_arrival_rate_pct)} of ${fmtInt(a.total_in_checkins)} check-ins. They are counted against check-ins, not the attendance records above.` : ''
})
// No Salary Slips: the tab shows one sentence instead of four dashes.
const payrollMissing = computed(() => data.value?.payroll_metrics?.payroll_efficiency === 'no_data')
/** Payroll per head divides by employees paid; the overview counts everyone on the books. */
const paidBasis = computed(() => {
  const paid = data.value?.payroll_metrics?.employees_on_payroll
  const total = data.value?.headcount_metrics?.total_employees
  return paid == null || total == null ? '' : `${fmtInt(paid)} of ${fmtInt(total)} employees paid`
})
const payrollStrip = computed<StatItem[]>(() => {
  const pm = data.value?.payroll_metrics
  const py = data.value?.payroll_metrics_prior
  const hasPy = !!py && py.payroll_efficiency !== 'no_data'
  // PY variance on a money figure; a cost has no stated desirability, so it is drawn neutral.
  const vsPy = (cur: number | undefined, prior: number | undefined) => ({
    delta: hasPy ? changePct(cur, prior) : null,
    deltaBasis: 'PY' as const,
    neutral: true,
    sublabel: hasPy ? `PY ${formatCurrency(prior)}` : undefined,
  })
  return [
    { label: 'Total payroll', amount: pm?.total_payroll_cost ?? null, ...vsPy(pm?.total_payroll_cost, py?.total_payroll_cost) },
    { label: 'Average salary', amount: pm?.average_salary ?? null, ...vsPy(pm?.average_salary, py?.average_salary) },
    {
      label: 'Cost per employee',
      amount: pm?.cost_per_employee ?? null,
      ...vsPy(pm?.cost_per_employee, py?.cost_per_employee),
      // The divisor is the employees paid in the window, not the overview headcount; say so beside the figure.
      sublabel: [paidBasis.value, hasPy ? `PY ${formatCurrency(py?.cost_per_employee)}` : ''].filter(Boolean).join('; ') || undefined,
    },
    {
      label: 'Deduction rate',
      percent: pm?.deduction_rate_pct ?? null,
      delta: hasPy && pm?.deduction_rate_pct != null && py?.deduction_rate_pct != null ? pm.deduction_rate_pct - py.deduction_rate_pct : null,
      deltaBasis: 'PY' as const,
      deltaUnit: 'pp' as const,
      higherIsBetter: false,
      sublabel: hasPy ? `PY ${fmtPct(py?.deduction_rate_pct)}` : undefined,
    },
  ]
})
const departmentStrip = computed<StatItem[]>(() => {
  const dm = data.value?.department_health?.department_metrics
  if (!dm) return []
  const named = Object.keys(dm).filter(d => d !== '(Unassigned)')
  const total = data.value?.headcount_metrics?.total_employees ?? null
  const big = data.value?.department_health?.largest_department
  return [
    { label: 'Named departments', value: named.length },
    { label: 'Unassigned', value: dm['(Unassigned)']?.headcount ?? 0, sublabel: !dm['(Unassigned)'] ? 'None recorded' : total == null ? undefined : `of ${fmtInt(total)} employees` },
    { label: 'Largest department', value: big ? deptLabel(big) : null, sublabel: big && dm[big] ? noun(dm[big].headcount ?? 0, 'employee') : undefined },
    { label: 'Single-person departments', value: named.filter(d => dm[d].headcount === 1).length, sublabel: `of ${named.length} named` },
  ]
})
const planningStrip = computed<StatItem[]>(() => {
  const hf = data.value?.hiring_forecast
  const urgency = hf?.hiring_urgency
  const muted = small.value
  const next = muted ? `Next quarter, ${sampleN.value}` : 'Next quarter'
  return [
    { label: 'Hiring need, FC', value: hf?.total_hiring_need ?? null, sublabel: next, muted },
    {
      label: 'Exits, FC',
      value: hf?.projected_exits_next_quarter ?? null,
      sublabel: hf?.exits_in_period == null ? next : `${next}; AC ${fmtInt(hf.exits_in_period)} in the period`,
      muted,
    },
    { label: 'Growth-based hires, FC', value: hf?.growth_based_hiring ?? null, sublabel: next, muted },
    { label: 'Hiring urgency', value: urgency ? urgency.charAt(0).toUpperCase() + urgency.slice(1) : null, sublabel: 'High when the need exceeds 10% of headcount' },
  ]
})

const params = computed(() => ({ period: period.value as string }))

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
  useIntelligenceDashboard<HRPayload>({
    url: 'nakhoda.api.intelligence.hr.get_hr_overview',
    params,
    cache: 'hr-intelligence',
  })

// ── Overview: KPI strip, hero chart, empty state and the rate panel ──

const VS_PRIOR = 'vs prior period'
/** Signed % change against a prior count; null when there is nothing to compare with. */
const changePct = (current: number | null | undefined, prior: number | null | undefined) =>
  current != null && prior ? Math.round((current / prior - 1) * 1000) / 10 : null

/** Prior period of equal length; for a trailing twelve months that is the prior year. */
const priorBasis = computed(() => (period.value === 'TTM' ? ('PY' as const) : undefined))

/** Three KPIs, each against a real comparison. A count of hires or exits in a small sample is shown without a variance. */
const overviewKpis = computed<StatItem[]>(() => {
  const hc = data.value?.headcount_metrics
  if (!hc) return []
  const muted = small.value
  const flow = (prior: number | null | undefined) =>
    [prior == null ? null : `${fmtInt(prior)} in prior period`, muted ? sampleN.value : null].filter(Boolean).join(', ') || undefined
  return [
    {
      label: 'Headcount',
      value: fmtInt(closingHeadcount.value),
      sublabel: `${fmtInt(openingHeadcount.value)} at period start`,
      delta: changePct(closingHeadcount.value, openingHeadcount.value),
      deltaLabel: 'vs period start',
      neutral: true,
    },
    {
      label: 'Hires',
      value: fmtInt(hc.new_hires),
      sublabel: flow(hc.prior_new_hires),
      delta: changePct(hc.new_hires, hc.prior_new_hires),
      deltaBasis: priorBasis.value,
      deltaLabel: VS_PRIOR,
      neutral: true,
      muted,
    },
    {
      label: 'Exits',
      value: fmtInt(hc.exits),
      sublabel: flow(hc.prior_exits),
      delta: changePct(hc.exits, hc.prior_exits),
      deltaBasis: priorBasis.value,
      deltaLabel: VS_PRIOR,
      higherIsBetter: false,
      muted,
    },
  ]
})

const isEmpty = computed(() => !!data.value && !openingHeadcount.value && !closingHeadcount.value)

const headcountTrend = computed(() => data.value?.headcount_metrics?.headcount_trend ?? [])
/** Month ends print as `2026-04`, any other date as `2026-04-10`; the server's `Apr 26` label is not ISO. */
function trendLabel(p: { date?: string; label: string }): string {
  if (!p.date) return p.label
  const next = new Date(`${p.date}T00:00:00`)
  next.setDate(next.getDate() + 1)
  return next.getDate() === 1 ? p.date.slice(0, 7) : p.date
}
/** Prior-year points are index-aligned with the current ones; drawn only when the company had staff then. */
const headcountPrior = computed(() => {
  const prior = data.value?.headcount_metrics?.headcount_trend_prior ?? []
  return prior.length === headcountTrend.value.length && prior.some(p => p.headcount > 0) ? prior : []
})
/** Annotation 1: the point with the largest change in headcount, computed from the plotted points. */
const headcountAnnotations = computed(() => {
  const pts = headcountTrend.value
  let best = -1
  let bestDelta = 0
  for (let i = 1; i < pts.length; i++) {
    const d = pts[i].headcount - pts[i - 1].headcount
    if (Math.abs(d) > Math.abs(bestDelta)) {
      best = i
      bestDelta = d
    }
  }
  if (best < 0) return []
  const label = trendLabel(pts[best])
  return [{ x: label, text: `Largest change between points: ${fmtSigned(bestDelta)} employees, to ${label}`, series: 'Headcount AC' }]
})
const headcountChartConfig = computed(() => ({
  data: headcountTrend.value.map((p, i) => ({
    label: trendLabel(p),
    'Headcount AC': p.headcount,
    ...(headcountPrior.value.length ? { 'Headcount PY': headcountPrior.value[i].headcount } : {}),
  })),
  title: '',
  xAxis: { key: 'label', type: 'category' as const },
  yAxis: { title: '', yMin: 0 },
  annotations: headcountAnnotations.value,
  series: [
    {
      name: 'Headcount AC',
      type: 'line' as const,
      scenario: 'AC' as const,
      showDataPoints: true,
      annotate: ['low', 'latest'] as ('low' | 'latest')[],
    },
    ...(headcountPrior.value.length ? [{ name: 'Headcount PY', type: 'line' as const, scenario: 'PY' as const }] : []),
  ],
}))

/** Attrition and attendance as plain rows, not tiles: the sample is small and the attendance feed may be incomplete. */
const rateRows = computed(() => {
  const att = data.value?.attrition_metrics
  const atm = data.value?.attendance_metrics
  const records = atm?.total_attendance_records ?? 0
  const rows: { label: string; value: string; note?: string; muted?: boolean }[] = [
    {
      label: att?.label ?? 'Attrition rate',
      value: fmtPct(att?.attrition_rate_pct),
      muted: small.value,
      note: att?.total_exits == null
        ? undefined
        : `${small.value ? `${sampleN.value}, ` : ''}${noun(att.total_exits, 'exit')}, ${att.involuntary_exits ? `${fmtPct(att.involuntary_rate_pct)} involuntary` : 'reasons not recorded'}`,
    },
    records
      ? {
        label: 'Attendance rate',
        value: fmtPct(atm?.attendance_rate_pct),
        note: (atm?.effective_present_days ?? atm?.present_days) == null
          ? `${fmtInt(records)} records`
          : `${fmtInt(atm?.effective_present_days ?? atm?.present_days)} of ${fmtInt(records)} records attended`,
      }
      : { label: 'Attendance rate', value: NO_VALUE, note: 'No attendance records in this period' },
  ]
  if (records) {
    rows.push({ label: 'Marked absent', value: atm?.absent_days == null ? NO_VALUE : fmtInt(atm.absent_days), note: `of ${fmtInt(records)} records` })
    if (atm?.total_in_checkins) {
      rows.push({ label: 'Late arrivals', value: fmtPct(atm.late_arrival_rate_pct), note: `of ${fmtInt(atm.total_in_checkins)} check-ins` })
    }
  }
  return rows
})

const departments = computed(() => {
  // department_metrics is a dict of dept → {headcount, payroll_cost, cost_per_employee}
  const metrics = data.value?.department_health?.department_metrics
  if (!metrics) return []
  return Object.entries(metrics).map(([name, val]) => ({
    department: name,
    headcount: val.headcount ?? val.count ?? null,
    payroll_cost: val.payroll_cost ?? null,
    cost_per_employee: val.cost_per_employee ?? val.avg_cost ?? null,
  }))
})
const departmentHeadcount = computed(() => departments.value.reduce((n, d) => n + (d.headcount ?? 0), 0))
/** Departments with fewer staff than this show no pay figure (server floor, `MIN_DEPARTMENT_STAFF`). */
const minDeptStaff = computed(() => data.value?.department_health?.min_department_staff ?? 3)

/** The company suffix every department carries ("Accounts - JKM") says nothing: dropped when all names share it. */
const deptSuffix = computed(() => {
  const names = [
    ...(data.value?.workforce_composition?.department_distribution ?? []).map(r => r.department),
    ...departments.value.map(d => d.department),
  ].filter(Boolean) as string[]
  // Only suffixed names vote: "(Unassigned)" has none and must not stop the rest being tidied.
  const suffixes = new Set(names.flatMap(n => /\s-\s[^-]+$/.exec(n)?.[0] ?? []))
  return suffixes.size === 1 ? [...suffixes][0] : ''
})
const deptLabel = (name: string) => (deptSuffix.value && name.endsWith(deptSuffix.value) ? name.slice(0, -deptSuffix.value.length) : name)

const attritionRisk = computed(() => data.value?.attrition_risk ?? null)
const recommendations = computed<HRRecommendation[]>(() =>
  (data.value?.recommendations ?? []).map(r => (typeof r === 'string' ? { title: r } : r)),
)

/** `needs_review` → `Needs review`. */
const humanize = (s: string | null | undefined) => (s ? s.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase()) : NO_VALUE)

/** Map attrition/HR risk text level to Severity. */
function riskLevelSeverity(level: string | undefined): Severity {
  if (level === 'high') return ragSeverity('red')
  if (level === 'medium') return ragSeverity('amber')
  return ragSeverity('green')
}

/** Map compensation pay-equity status to Severity. Binary because the
 *  server only reports 'good' vs anything else (e.g. 'needs_review'). */
function payEquitySeverity(status: string | undefined): Severity {
  return status === 'good' ? 'low' : 'medium'
}

/** Opening headcount as counted by the server (falls back to closing minus net change). */
const openingHeadcount = computed(() => {
  const hc = data.value?.headcount_metrics ?? ({} as HeadcountMetrics)
  return hc.opening_headcount ?? (hc.total_employees ?? 0) - ((hc.new_hires ?? 0) - (hc.exits ?? 0))
})
const closingHeadcount = computed(() => {
  const hc = data.value?.headcount_metrics ?? ({} as HeadcountMetrics)
  return hc.closing_headcount ?? hc.total_employees ?? 0
})

const flowPeriodLabel = computed(() => FISCAL_PERIOD_RANGES.find(o => o.value === period.value)?.label ?? 'Selected period')

const deptDistribution = computed(() => data.value?.workforce_composition?.department_distribution ?? [])
const deptTotal = computed(() => deptDistribution.value.reduce((n, r) => n + r.count, 0))
const empTypeRows = computed(() => data.value?.workforce_composition?.employment_type_distribution ?? [])
const empTypeTotal = computed(() => empTypeRows.value.reduce((n, r) => n + r.count, 0))
/** Share of a total, in percent: the composition bars all run on a 100% basis. */
const share = (count: number, total: number) => (total > 0 ? (count / total) * 100 : 0)

/** A finite number, or null when the payload leaves it out. */
const num = (v: unknown): number | null => (v == null || v === '' || !Number.isFinite(Number(v)) ? null : Number(v))

const engagementParts = computed(() => {
  const k = data.value?.engagement_indicators?.key_indicators
  if (!k) return []
  return [
    { label: 'Attendance', pts: num(k.attendance_contribution), fill: 'bg-ink-gray-9 text-canvas' },
    { label: 'Retention', pts: num(k.retention_contribution), fill: 'bg-surface-gray-5 text-ink-gray-9' },
    { label: 'Leave pattern', pts: num(k.leave_pattern_contribution), fill: 'bg-surface-gray-3 text-ink-gray-9' },
  ].filter((p): p is typeof p & { pts: number } => p.pts != null)
})

/** Average pay per employee by department, largest first, for the ranked bars. */
const deptPay = computed(() =>
  departments.value
    .filter(d => (d.cost_per_employee ?? 0) > 0)
    .map(d => ({ department: d.department, value: d.cost_per_employee as number }))
    .sort((a, b) => b.value - a.value),
)
const deptPayMax = computed(() => Math.max(1, ...deptPay.value.map(d => d.value)))
/** The server sends a variance in currency squared; its square root is a spread in currency. */
const payStdDev = computed(() => {
  const v = data.value?.compensation_analysis?.salary_variance
  return v == null ? null : Math.sqrt(v)
})
const shellMeasure = computed(() => `Headcount in employees, attrition in %, payroll in ${baseCurrency.value ?? 'company currency'}`)
const shellPeriod = computed(() => (periodRange.value ? `${periodRange.value} AC and prior period` : flowPeriodLabel.value))
const sourceNote = computed(() => `Source: ${HR_SOURCES.join('; ')}. Retrieved ${formatDate(data.value?.generated_at)}.`)

/** Exceptions for the Overview: what the verdict and the KPI strip do not already say, one action each.
 *  Attrition and attendance only escalate here on a sample large enough to trust; below that they sit in the panel. */
const attentionItems = computed<AttentionItem[]>(() => {
  if (!data.value) return []
  const att = data.value.attrition_metrics ?? ({} as AttritionMetrics)
  const atm = data.value.attendance_metrics ?? ({} as AttendanceMetrics)
  const pay = data.value.payroll_metrics ?? ({} as PayrollMetrics)
  const hiring = data.value.hiring_forecast ?? ({} as HiringForecast)
  const reliable = !data.value.headcount_metrics?.small_sample
  const goTo = (tab: number) => () => { tabIndex.value = tab }

  const items: AttentionItem[] = []

  if (reliable && (att.attrition_rate_pct ?? 0) > ATTRITION_HIGH_PCT) {
    const invol = att.involuntary_exits ?? 0
    items.push({
      severity: 'critical',
      text: `Attrition rate is ${fmtPct(att.attrition_rate_pct)}`,
      consequence: `${noun(att.total_exits ?? 0, 'exit')}${invol ? `, ${invol} involuntary` : ''}, above the ${ATTRITION_HIGH_PCT}% limit.`,
      link: { label: 'View exits', onClick: () => drillDown.open(HR_ENDPOINT, 'Recent exits', { metric: 'recent_exits', period: period.value }) },
    })
  }

  if (reliable && (atm.attendance_rate_pct ?? 0) < ATTENDANCE_FLOOR_PCT && (atm.attendance_rate_pct ?? 0) > 0) {
    items.push({
      severity: 'high',
      text: `Attendance rate is ${fmtPct(atm.attendance_rate_pct)}`,
      consequence: atm.absent_days == null || atm.total_attendance_records == null
        ? `Below the ${ATTENDANCE_FLOOR_PCT}% limit set for this page.`
        : `${fmtInt(atm.absent_days)} of ${fmtInt(atm.total_attendance_records)} records are marked absent, below the ${ATTENDANCE_FLOOR_PCT}% limit set for this page.`,
      link: { label: 'View attendance', onClick: goTo(1) },
    })
  }

  if (pay.payroll_efficiency === 'no_data') {
    items.push({
      severity: 'medium',
      text: 'No salary slip records',
      consequence: 'Compensation analysis is unavailable this period.',
      link: { label: 'View payroll', onClick: goTo(2) },
    })
  }

  const hirNeed = hiring.total_hiring_need ?? 0
  if (hirNeed > 0) {
    items.push({
      severity: 'low',
      text: `${noun(hirNeed, 'hire')} needed next quarter (FC)`,
      consequence: hiring.hiring_urgency === 'high' ? 'High urgency.' : 'Normal urgency.',
      link: { label: 'View plan', onClick: goTo(4) },
    })
  }

  return items
})

/**
 * Currency comes from the payload, never a literal.
 *
 * This previously hardcoded "KES" in nine places and returned "KES 0" for a
 * falsy value, so on a site reporting in anything else every payroll figure on
 * the page was mislabelled, and a missing one was reported as zero money. The
 * endpoint now sends `base_currency` like the other seven do.
 */
const baseCurrency = computed(() => data.value?.base_currency ?? null)

function formatCurrency(value: number | null | undefined) {
  return fmtMoney(value, baseCurrency.value, { compact: true })
}

</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <IntelligenceDashboardShell
      :title="dashboardTitle(route.name)"
      subtitle="Headcount, attrition, payroll and organisational health"
      :unit="data?.company ? `${data.company}, all departments` : 'All departments'"
      :measure="shellMeasure"
      :period="shellPeriod"
      :updated-at="data?.generated_at"
      :loading="loading"
      :refreshing="refreshing"
      :error="error"
      :is-permission-error="isPermissionError"
      :warming="warming"
      :not-implemented="notImplemented"
      :not-implemented-message="notImplementedMessage"
      :has-data="hasData"
      subject="HR data"
      permission-hint="Ask an administrator for Employee read access."
      :kpi-count="3"
      @retry="retry"
    >
      <template #actions>
        <IntelligenceDateFilter v-model="period" :options="FISCAL_PERIOD_RANGES" />
        <RefreshButton :loading="refreshing" @click="reload" />
      </template>

      <!-- Three, not the default six: matching the real strip below so the
           skeleton does not reflow the page when data lands. -->
      <template #skeleton>
        <div class="grid grid-cols-1 gap-4 p-4 sm:grid-cols-3 md:p-6">
          <KpiCard v-for="n in 3" :key="n" label="" value="" loading />
        </div>
        <div class="space-y-3 p-4 md:p-6">
          <SkeletonBlock class="h-8 w-48" />
          <SkeletonBlock class="h-64 w-full rounded-lg" />
        </div>
      </template>

      <div class="flex min-w-0 flex-col gap-6 p-4 md:p-6">
        <div class="min-w-0 max-w-full overflow-x-auto [&_[role=tablist]]:w-max [&_[role=tablist]]:min-w-full">
          <Tabs v-model="tabIndex" :tabs="tabs" />
        </div>

        <OverviewTemplate
          v-if="activeTab === 'overview'"
          :brief="tabBriefs.overview ?? null"
          :kpis="overviewKpis"
          chart-title="Headcount"
          :chart-hint="`Employees at each month end, ${periodRange || flowPeriodLabel}. Counted from joining and relieving dates.`"
          :exceptions="attentionItems"
          :empty="isEmpty"
          :sources="HR_SOURCES"
          footnote="AC (actual) is the selected period. The chart's PY (prior year) line is the same dates one year earlier; the tiles compare with the prior period of equal length. FC (forecast) is scaled from the period's own rate. Attrition is flagged above 15%."
          :retrieved="data?.generated_at"
        >
          <template v-if="headcountTrend.length >= 2" #chart>
            <IntelligenceChart class="h-52 sm:h-64 lg:h-72" :config="headcountChartConfig" hide-legend />
          </template>

          <template #empty>
            <OverviewEmptyState
              title="No employees yet"
              text="Headcount, attrition and workforce composition appear here once employees are added."
              :icon="Users"
              :steps="['Headcount over time', 'Attrition and attendance', 'Workforce composition']"
              :action="{ label: 'Add an employee', href: '/app/employee/new' }"
            />
          </template>

          <template #panels>
            <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader title="Attrition rate and attendance rate" :hint="`${sampleN}. Attrition is flagged above ${ATTRITION_HIGH_PCT}%.`" :level="2" />
              <dl class="mt-4 divide-y divide-outline-gray-1 text-sm">
                <div v-for="row in rateRows" :key="row.label" class="flex items-baseline justify-between gap-4 py-2.5">
                  <dt class="text-ink-gray-7">{{ row.label }}</dt>
                  <dd class="tnum min-w-0 text-right">
                    <span class="font-semibold" :class="row.muted ? 'text-ink-gray-6' : 'text-ink-gray-9'">{{ row.value }}</span>
                    <span v-if="row.note" class="ml-2 text-ink-gray-7">{{ row.note }}</span>
                  </dd>
                </div>
              </dl>
              <p v-if="data?.attendance_metrics?.total_attendance_records" class="mt-3 text-sm text-ink-gray-7">
                Absent days can include days marked automatically rather than reported, so the attendance rate may read low.
              </p>
            </section>

            <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <div class="flex items-start justify-between gap-4">
                <SectionHeader title="Workforce composition" hint="Share of active employees, each bar on a 100% basis" :level="2" />
                <button
                  class="shrink-0 rounded text-sm text-accent-strong underline underline-offset-2"
                  @click="drillDown.open(HR_ENDPOINT, 'All employees', { metric: 'total_employees', period: period })"
                >View rows</button>
              </div>
              <div v-if="data?.workforce_composition" class="mt-4 flex flex-col gap-6">
                <div class="min-w-0">
                  <SectionHeader class="mb-3" variant="caption" title="By department" :hint="`Share of ${noun(deptTotal, 'employee')}`" :level="3" />
                  <div class="space-y-1">
                    <button
                      v-for="row in deptDistribution"
                      :key="row.department"
                      type="button"
                      :aria-label="`${deptLabel(row.department)}: ${fmtPct(share(row.count, deptTotal), 0)} of employees, ${fmtInt(row.count)}. Open the employees`"
                      class="-mx-1 flex min-h-6 w-full items-center gap-2 rounded px-1 py-0.5 text-left hover:bg-surface-gray-1 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4"
                      @click="drillDown.open(HR_ENDPOINT, deptLabel(row.department) + ' Employees', { metric: 'dept_employees', department: row.department })"
                    >
                      <span class="w-28 shrink-0 break-words text-sm text-ink-gray-7">{{ deptLabel(row.department) }}</span>
                      <div class="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-gray-2" aria-hidden="true">
                        <div class="h-full rounded-full bg-accent" :style="{ width: share(row.count, deptTotal) + '%' }"></div>
                      </div>
                      <span class="tnum w-24 shrink-0 text-right text-sm font-medium text-ink-gray-8">{{ fmtPct(share(row.count, deptTotal), 0) }} <span class="font-normal text-ink-gray-7">({{ fmtInt(row.count) }})</span></span>
                    </button>
                  </div>
                </div>
                <div class="min-w-0">
                  <SectionHeader class="mb-3" variant="caption" title="By employment type" :hint="`Share of ${noun(empTypeTotal, 'employee')}`" :level="3" />
                  <div class="space-y-1">
                    <button
                      v-for="row in empTypeRows"
                      :key="row.employment_type || row.type"
                      type="button"
                      :aria-label="`${row.employment_type || row.type}: ${fmtPct(share(row.count, empTypeTotal), 0)} of employees, ${fmtInt(row.count)}. Open the employees`"
                      class="-mx-1 flex min-h-6 w-full items-center gap-2 rounded px-1 py-0.5 text-left hover:bg-surface-gray-1 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-4"
                      @click="drillDown.open(HR_ENDPOINT, (row.employment_type || row.type || '') + ' Employees', { metric: 'employment_type', employment_type: row.employment_type || row.type, period: period })"
                    >
                      <span class="w-28 shrink-0 break-words text-sm text-ink-gray-7">{{ row.employment_type || row.type }}</span>
                      <div class="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-gray-2" aria-hidden="true">
                        <div class="h-full rounded-full bg-accent" :style="{ width: share(row.count, empTypeTotal) + '%' }"></div>
                      </div>
                      <span class="tnum w-24 shrink-0 text-right text-sm font-medium text-ink-gray-8">{{ fmtPct(share(row.count, empTypeTotal), 0) }} <span class="font-normal text-ink-gray-7">({{ fmtInt(row.count) }})</span></span>
                    </button>
                  </div>
                </div>
                <div class="min-w-0">
                  <SectionHeader class="mb-3" variant="caption" title="By gender" hint="Share of employees with a recorded gender" :level="3" />
                  <div class="space-y-1">
                    <div
                      v-for="(pct, gender) in (data.workforce_composition.gender_ratios ?? {})"
                      :key="gender as string"
                      class="flex items-center gap-2 py-0.5"
                    >
                      <span class="w-28 shrink-0 truncate text-sm capitalize text-ink-gray-7">{{ gender }}</span>
                      <div class="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-gray-2" aria-hidden="true">
                        <div class="h-full rounded-full bg-accent" :style="{ width: pct + '%' }"></div>
                      </div>
                      <span class="tnum w-24 shrink-0 text-right text-sm font-medium text-ink-gray-8">{{ fmtPct(pct, 0) }}</span>
                    </div>
                  </div>
                  <p v-if="(data.workforce_composition.diversity_score ?? 0) > 0" class="mt-4 text-sm text-ink-gray-7">
                    Gender diversity index <span class="tnum font-semibold text-ink-gray-9">{{ data.workforce_composition.diversity_score }}</span> of 100; 100 is an even split between genders.
                  </p>
                </div>
              </div>
              <p v-else class="mt-4 text-sm text-ink-gray-7">No composition data available.</p>
            </section>
          </template>
        </OverviewTemplate>

        <template v-if="activeTab === 'attrition'">
          <InsightBanner :brief="bannerOf(tabBriefs.attrition)" />
          <StatStrip :items="attritionStrip" />
          <AttentionList v-if="briefItems.attrition.length" :items="briefItems.attrition" :level="2" />

          <section v-if="bridge.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Headcount bridge from opening to closing" :hint="`Employees, ${periodRange || flowPeriodLabel}`" :level="2" />
            <div class="mt-4">
              <ol class="flex items-stretch gap-2">
                <li v-for="s in bridge" :key="s.key" class="flex min-w-0 flex-1 flex-col items-center gap-1">
                  <span class="tnum text-sm font-medium text-ink-gray-9">{{ s.total ? fmtInt(s.value) : fmtSigned(s.value, { unit: '', digits: 0 }) }}</span>
                  <div class="relative h-32 w-full" aria-hidden="true">
                    <div class="absolute inset-x-1 rounded-sm" :class="s.total ? 'bg-ink-gray-9' : 'bg-muted-fill'" :style="{ bottom: s.bottom + '%', height: s.height + '%' }"></div>
                  </div>
                  <span class="text-center text-sm text-ink-gray-7">{{ s.label }}</span>
                  <span v-if="s.prior != null" class="tnum text-center text-sm text-ink-gray-7">Prior period {{ fmtInt(s.prior) }}</span>
                </li>
              </ol>
              <p v-if="data?.headcount_metrics?.headcount_flow_basis" class="mt-3 text-sm text-ink-gray-7">{{ data.headcount_metrics.headcount_flow_basis }}</p>
            </div>
          </section>

          <section v-if="attritionRisk" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Attrition risk score and forecast" hint="Score out of 100, a heuristic from attrition and attendance, not a fitted model" :level="2" />
            <div class="mt-4 grid grid-cols-1 gap-6 md:grid-cols-3">
              <div>
                <p class="text-sm text-ink-gray-7">Overall risk level</p>
                <StatusDot class="mt-1 text-base" :severity="riskLevelSeverity(attritionRisk.risk_level)" />
                <p class="tnum mt-1 text-sm text-ink-gray-7">
                  Score {{ attritionRisk.risk_score == null ? NO_VALUE : `${fmtInt(attritionRisk.risk_score)}/100` }}
                </p>
              </div>
              <div class="md:col-span-2">
                <p class="text-sm text-ink-gray-7">Risk factors</p>
                <ul v-if="attritionRisk.risk_factors?.length" class="mt-1 list-disc space-y-1 pl-5 text-sm text-ink-gray-8">
                  <li v-for="factor in attritionRisk.risk_factors" :key="factor">{{ factor }}</li>
                </ul>
                <p v-else class="mt-1 text-sm text-ink-gray-8">No significant risk factors.</p>
              </div>
            </div>
            <div class="mt-4 border-t border-outline-gray-1 pt-4 text-sm text-ink-gray-7">
              <p class="tnum">
                Attrition rate:
                <span class="font-medium text-ink-gray-9">AC {{ fmtPct(attritionRisk.current_attrition_rate) }}</span>,
                <span class="font-medium text-ink-gray-9">FC {{ fmtPct(attritionRisk.predicted_attrition_rate) }}</span>
              </p>
              <p v-if="attritionRisk.predicted_attrition_basis" class="mt-1">{{ attritionRisk.predicted_attrition_basis }}</p>
            </div>
          </section>

          <section v-if="attendanceShares.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader
              variant="caption"
              title="Attendance records by outcome"
              :hint="`Share of ${fmtInt(data?.attendance_metrics?.total_attendance_records)} records, ${periodRange || flowPeriodLabel}. ${data?.attendance_metrics?.attendance_rate_basis ?? 'Attendance rate counts half days and leave as attended'}`"
              :level="2"
            />
            <div class="mt-4">
              <div
                class="flex h-5 w-full overflow-hidden rounded bg-surface-gray-1"
                role="img"
                :aria-label="attendanceShares.map(s => `${s.label} ${fmtPct(s.pct)}`).join(', ')"
              >
                <div
                  v-for="s in attendanceShares"
                  :key="s.key"
                  class="flex h-full items-center overflow-hidden px-2 text-sm font-medium"
                  :class="s.fill"
                  :style="{ width: s.pct + '%' }"
                  :title="`${s.label}: ${fmtInt(s.count)} (${fmtPct(s.pct)})`"
                >
                  <span v-if="s.pct >= 20" class="truncate">{{ s.label }} {{ fmtPct(s.pct, 0) }}</span>
                </div>
              </div>
              <p class="tnum mt-3 text-sm text-ink-gray-7">{{ attendanceShares.map(s => `${s.label} ${fmtInt(s.count)} (${fmtPct(s.pct)})`).join('; ') }}.</p>
              <p v-if="lateNote" class="mt-1 text-sm text-ink-gray-7">{{ lateNote }}</p>
            </div>
          </section>

          <!-- Engagement score decomposition: the three payload contributions, labelled on the bar, in points of 100. -->
          <section v-if="engagementParts.length" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Engagement score by component" hint="Points out of 100" :level="2" />
            <div
              class="mt-4 flex h-6 w-full overflow-hidden rounded bg-surface-gray-1"
              role="img"
              :aria-label="`Engagement score ${fmtInt(data?.engagement_indicators?.engagement_score)} of 100`"
            >
              <div
                v-for="p in engagementParts"
                :key="p.label"
                class="flex h-full items-center overflow-hidden px-2 text-sm font-medium"
                :class="p.fill"
                :style="{ width: p.pts + '%' }"
                :title="`${p.label}: ${fmtInt(p.pts)} points`"
              >
                <span class="truncate">{{ p.label }} {{ fmtInt(p.pts) }}</span>
              </div>
            </div>
            <p class="tnum mt-2 text-sm text-ink-gray-7">Score {{ fmtInt(data?.engagement_indicators?.engagement_score) }} of 100; the unfilled part is points not earned.</p>
          </section>
        </template>

        <template v-if="activeTab === 'department'">
          <InsightBanner :brief="bannerOf(tabBriefs.department)" />
          <StatStrip :items="departmentStrip" />
          <AttentionList v-if="briefItems.department.length" :items="briefItems.department" :level="2" />
          <section class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Departments" :hint="`Employees and payroll cost, ${periodRange || flowPeriodLabel}`" :level="2" />
            <ul v-if="departments.length > 0" class="mt-2 divide-y divide-outline-gray-1">
              <li v-for="dept in departments" :key="dept.department">
                <button
                  class="-mx-2 flex w-[calc(100%+1rem)] items-center justify-between gap-4 rounded px-2 py-3 text-left transition-colors hover:bg-surface-gray-1 motion-reduce:transition-none"
                  @click="drillDown.open(HR_ENDPOINT, deptLabel(dept.department) + ' Employees', { metric: 'dept_employees', department: dept.department })"
                >
                  <div class="min-w-0">
                    <p class="truncate text-sm font-medium text-ink-gray-9">{{ deptLabel(dept.department) }}</p>
                    <p class="tnum text-sm text-ink-gray-7">
                      {{ dept.headcount == null ? NO_VALUE : noun(dept.headcount, 'employee') }}<template v-if="dept.headcount != null && departmentHeadcount">, {{ fmtPct(dept.headcount / departmentHeadcount * 100) }} of headcount</template>
                    </p>
                  </div>
                  <div v-if="!payrollMissing" class="tnum shrink-0 text-right">
                    <template v-if="dept.payroll_cost != null">
                      <p class="text-sm font-medium text-ink-gray-9">{{ formatCurrency(dept.payroll_cost) }}</p>
                      <p class="text-sm text-ink-gray-7">{{ formatCurrency(dept.cost_per_employee) }} per employee</p>
                    </template>
                    <p v-else class="text-sm text-ink-gray-7">Not shown, under {{ minDeptStaff }} staff</p>
                  </div>
                </button>
              </li>
            </ul>
            <p v-else class="mt-4 text-sm text-ink-gray-7">No department data available.</p>
          </section>
        </template>

        <template v-if="activeTab === 'payroll'">
          <InsightBanner :brief="bannerOf(tabBriefs.payroll)" />
          <StatStrip v-if="!payrollMissing" :items="payrollStrip" :currency="baseCurrency" />
          <AttentionList v-if="briefItems.payroll.length" :items="briefItems.payroll" :level="2" />

          <section v-if="payrollMissing" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Compensation analysis" :level="2" />
            <p class="mt-4 text-sm text-ink-gray-7">{{ data?.payroll_metrics?.payroll_data_note ?? 'No salary slip records in this period.' }}</p>
          </section>
          <section v-else-if="data?.compensation_analysis?.pay_equity_status === 'no_data'" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Compensation analysis" :level="2" />
            <p class="mt-4 text-sm text-ink-gray-7">Not measured: no department has {{ minDeptStaff }} or more staff on payroll, so an average would show one person's pay.</p>
          </section>
          <section v-else-if="data?.compensation_analysis" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader
              variant="caption"
              title="Average pay per employee by department"
              :hint="`${baseCurrency ?? ''} per employee, ${periodRange || flowPeriodLabel}. The tick marks the median of departments.`"
              :level="2"
            />
            <ul v-if="deptPay.length" class="mt-3 space-y-2">
              <li v-for="d in deptPay" :key="d.department" class="flex items-center gap-3 text-sm">
                <span class="w-32 shrink-0 break-words text-ink-gray-7">{{ deptLabel(d.department) }}</span>
                <div class="relative h-3 flex-1 bg-surface-gray-1" aria-hidden="true">
                  <div class="h-full bg-accent" :style="{ width: (d.value / deptPayMax * 100) + '%' }"></div>
                  <div v-if="data.compensation_analysis.median_salary != null" class="absolute inset-y-0 w-px bg-surface-gray-9" :style="{ left: (data.compensation_analysis.median_salary / deptPayMax * 100) + '%' }"></div>
                </div>
                <span class="tnum w-24 shrink-0 text-right font-medium text-ink-gray-9">{{ formatCurrency(d.value) }}</span>
              </li>
            </ul>
            <dl class="mt-4 grid grid-cols-1 gap-x-10 md:grid-cols-2">
              <div class="flex items-baseline justify-between gap-4 border-b border-outline-gray-1 py-3">
                <dt class="text-sm text-ink-gray-7">Median of department averages</dt>
                <dd class="tnum text-sm font-medium text-ink-gray-9">{{ formatCurrency(data.compensation_analysis.median_salary) }}</dd>
              </div>
              <div class="flex items-baseline justify-between gap-4 border-b border-outline-gray-1 py-3">
                <dt class="text-sm text-ink-gray-7">Standard deviation of department averages</dt>
                <dd class="tnum text-sm font-medium text-ink-gray-9">{{ formatCurrency(payStdDev) }}</dd>
              </div>
              <div class="flex items-baseline justify-between gap-4 border-b border-outline-gray-1 py-3">
                <dt class="text-sm text-ink-gray-7">Highest paying department</dt>
                <dd class="text-right text-sm font-medium text-ink-gray-9">{{ data.compensation_analysis.highest_paying_dept ? deptLabel(data.compensation_analysis.highest_paying_dept) : NO_VALUE }}</dd>
              </div>
              <div class="flex items-baseline justify-between gap-4 border-b border-outline-gray-1 py-3">
                <dt class="text-sm text-ink-gray-7">Lowest paying department</dt>
                <dd class="text-right text-sm font-medium text-ink-gray-9">{{ data.compensation_analysis.lowest_paying_dept ? deptLabel(data.compensation_analysis.lowest_paying_dept) : NO_VALUE }}</dd>
              </div>
              <div class="flex items-baseline justify-between gap-4 border-b border-outline-gray-1 py-3 md:col-span-2">
                <dt class="text-sm text-ink-gray-7">Spread of average pay between departments</dt>
                <dd class="text-sm">
                  <StatusDot
                    v-if="data.compensation_analysis.pay_ratio != null && data.compensation_analysis.pay_equity_status"
                    :severity="payEquitySeverity(data.compensation_analysis.pay_equity_status)"
                    :label="`Highest is ${formatCount(data.compensation_analysis.pay_ratio, { decimals: 1 })}x the lowest; limit ${PAY_RATIO_LIMIT}x`"
                  />
                  <span v-else class="text-ink-gray-9">{{ NO_VALUE }}</span>
                </dd>
              </div>
            </dl>
          </section>
        </template>

        <template v-if="activeTab === 'planning'">
          <InsightBanner :brief="bannerOf(tabBriefs.planning)" />
          <StatStrip :items="planningStrip" />
          <p v-if="data?.hiring_forecast?.projection_basis" class="text-sm text-ink-gray-7">{{ data.hiring_forecast.projection_basis }}</p>
          <AttentionList v-if="briefItems.planning.length" :items="briefItems.planning" :level="2" />

          <section v-if="workforcePlan" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Approved positions and gaps" :level="2" />
            <template v-if="planTableRows.length">
              <p class="mt-2 text-sm text-ink-gray-7">{{ planHint }}</p>
              <div class="mt-4 min-w-0 overflow-x-auto">
                <List
                  :columns="['minmax(12rem,2fr)', '6rem', '6rem', '7rem']"
                  class="min-w-[480px] text-sm"
                  aria-label="Approved positions, filled positions and gap by designation"
                >
                  <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                    <ListHeaderCell>Designation</ListHeaderCell>
                    <ListHeaderCell class="justify-end">Approved</ListHeaderCell>
                    <ListHeaderCell class="justify-end">Filled</ListHeaderCell>
                    <ListHeaderCell class="justify-end">Gap</ListHeaderCell>
                  </ListHeader>
                  <ListRows :items="planTableRows" row-key="key" v-slot="{ item: r, value }">
                    <ListRow :value="value" class="py-2">
                      <ListCell>
                        <div class="min-w-0">
                          <p class="font-medium text-ink-gray-8">{{ r.label.title }}</p>
                          <p class="text-sm text-ink-gray-7">{{ r.label.scope }}</p>
                        </div>
                      </ListCell>
                      <ListCell class="tnum justify-end text-ink-gray-7">{{ r.approved == null ? NO_VALUE : fmtInt(r.approved) }}</ListCell>
                      <ListCell class="tnum justify-end text-ink-gray-7">{{ r.filled == null ? NO_VALUE : fmtInt(r.filled) }}</ListCell>
                      <ListCell class="tnum justify-end font-medium text-ink-gray-9">{{ r.gapText }}</ListCell>
                    </ListRow>
                  </ListRows>
                </List>
              </div>
            </template>
            <template v-else>
              <p class="mt-2 text-sm font-medium text-ink-gray-9">{{ NO_PLAN_HEADLINE }}</p>
              <p class="mt-1 text-sm text-ink-gray-7">{{ workforcePlan.note || 'No Staffing Plan covers today.' }}</p>
            </template>
          </section>

          <section v-if="recommendations.length > 0" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Recommendations" :level="2" />
            <ul class="mt-2 divide-y divide-outline-gray-1">
              <li v-for="(rec, i) in recommendations" :key="i" class="py-3">
                <div v-if="rec.priority || rec.category" class="flex flex-wrap items-center gap-x-3 text-sm text-ink-gray-7">
                  <StatusDot v-if="rec.priority" :severity="prioritySeverity(rec.priority)" :label="humanize(rec.priority)" />
                  <span v-if="rec.category">{{ humanize(rec.category) }}</span>
                </div>
                <p class="text-sm font-medium text-ink-gray-9">{{ rec.title }}</p>
                <p v-if="rec.description" class="mt-1 text-sm text-ink-gray-7">{{ rec.description }}</p>
                <p v-if="rec.impact" class="mt-1 text-sm text-ink-gray-7">Impact: {{ rec.impact }}</p>
                <ul v-if="rec.actions?.length" class="mt-2 list-disc space-y-0.5 pl-5 text-sm text-ink-gray-7">
                  <li v-for="a in rec.actions" :key="a">{{ a }}</li>
                </ul>
              </li>
            </ul>
          </section>
        </template>

        <p v-if="activeTab !== 'overview' && data" class="text-sm text-ink-gray-7">{{ sourceNote }}</p>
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
