import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { nextTick } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { formatDate } from '../utils/format'
import { severityBadge, severityFill, severityTint } from '../utils/status'

const payload = vi.hoisted(() => ({ current: null as Record<string, unknown> | null }))

vi.mock('vue-router', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  useRoute: () => ({ name: 'RiskIntelligence', query: {} }),
}))
vi.mock('../helpers/api', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  apiCall: vi.fn(async () => ({})),
}))
vi.mock('../composables/useIntelligenceDashboard', async () => {
  const { computed, ref } = await import('vue')
  return {
    useIntelligenceDashboard: () => ({
      data: computed(() => payload.current),
      loading: computed(() => false),
      refreshing: ref(false),
      error: ref(null),
      isPermissionError: ref(false),
      warming: ref(false),
      notImplemented: ref(false),
      notImplementedMessage: ref(null),
      hasData: computed(() => payload.current !== null),
      reload: () => {},
      retry: () => {},
    }),
  }
})

import RiskIntelligence from './RiskIntelligence.vue'

const GENERATED_AT = '2026-12-12T09:30:00'
const BANDS = {
  low: { min: 0, max: 25 },
  medium: { min: 26, max: 50 },
  high: { min: 51, max: 75 },
  critical: { min: 76, max: 100 },
}
const AGING = ['Current', '1-30 Days', '31-60 Days', '61-90 Days', '90+ Days']
const aging = (amounts: number[], counts: number[]) =>
  AGING.map((aging_bucket, i) => ({ aging_bucket, outstanding_amount: amounts[i], invoice_count: counts[i] }))

const CUSTOMERS_SCORED = 523
const customers = Array.from({ length: 50 }, (_, i) => ({
  customer: `CUST-${String(i + 1).padStart(3, '0')}`,
  customer_name: `Customer ${String(i + 1).padStart(2, '0')}`,
  outstanding: 900_000 - i * 15_000,
  avg_overdue_days: 20 + (i % 40),
  max_overdue_days: 60 + (i % 90),
  risk_category: ['Critical', 'High', 'Medium', 'Low', 'Low'][i % 5],
  risk_score: 90 - (i % 5) * 20,
}))
const suppliers = Array.from({ length: 15 }, (_, i) => ({
  supplier: `SUP-${String(i + 1).padStart(3, '0')}`,
  supplier_name: `Supplier ${String(i + 1).padStart(2, '0')}`,
  outstanding: 700_000 - i * 20_000,
  avg_overdue_days: 10 + i,
  risk_category: ['High', 'Medium', 'Low'][i % 3],
  risk_score: 70 - (i % 3) * 25,
}))

/** One risk per heat map cell that matters; see K2 below for why the third one is there. */
const RISK_MATRIX = [
  { name: 'Major customer default', probability: 62, impact: 90, risk_score: 55.8, risk_category: 'High' },
  { name: 'Payment delays', probability: 62, impact: 60, risk_score: 37.2, risk_category: 'Medium' },
  { name: 'Cash flow shortage', probability: 40, impact: 70, risk_score: 28, risk_category: 'Medium' },
  { name: 'Key supplier failure', probability: 80, impact: 30, risk_score: 24, risk_category: 'Low' },
  { name: 'Inventory stockout', probability: 56, impact: 40, risk_score: 22.4, risk_category: 'Low' },
  { name: 'GST compliance issue', probability: 12, impact: 60, risk_score: 7.2, risk_category: 'Low' },
]

const BRIEFS = {
  credit: {
    severity: 'high',
    headline: 'Receivables average 41 days overdue, which rates high.',
    details: [{ label: 'Largest balance', text: 'Customer 01 owes 900,000.' }],
  },
  payables: { severity: 'medium', headline: 'Payables average 38 days overdue, which rates medium.' },
  cashflow: { severity: 'critical', headline: 'Liquid cash covers 0.8 months of purchases.' },
  operational: { severity: 'medium', headline: 'Stockouts affect 3.1% of active items (120 of 3,870).' },
  compliance: { severity: 'low', headline: 'GST returns are filed and e-invoice coverage is on target.' },
  predictive: { severity: 'high', headline: 'The 30-day cash forecast ends below zero.' },
  ledger: { severity: 'none', headline: 'The scan flagged no invoice day in the last 7 invoicing days.' },
}
const BRIEF_TABS: [label: string, key: keyof typeof BRIEFS][] = [
  ['Credit risk', 'credit'],
  ['Payables risk', 'payables'],
  ['Cash flow risk', 'cashflow'],
  ['Operational risk', 'operational'],
  ['Compliance risk', 'compliance'],
  ['Predictive analytics', 'predictive'],
  ['Ledger anomalies', 'ledger'],
]
const ALL_TABS = ['Overview', ...BRIEF_TABS.map(([label]) => label)]

const FULL_SITE = {
  status: 'success',
  generated_at: GENERATED_AT,
  company: 'JKM Chemtrade',
  base_currency: 'USD',
  overview: {
    aggregate_risk_score: 39.9,
    aggregate_risk_category: 'Medium',
    risk_verdict: 'Credit is the primary driver (62/100, High) · Medium overall · 1 critical alert',
    risk_components: {
      credit_risk: { score: 62, category: 'High', weight_pct: 30, contribution: 18.6 },
      cashflow_risk: { score: 40, category: 'Medium', weight_pct: 30, contribution: 12 },
      operational_risk: { score: 30, category: 'Medium', weight_pct: 25, contribution: 7.5 },
      compliance_risk: { score: 12, category: 'Low', weight_pct: 15, contribution: 1.8 },
    },
    risk_bands: BANDS,
    risk_matrix: RISK_MATRIX,
    alerts: [
      {
        type: 'credit_risk', severity: 'critical', customer: 'CUST-001', overdue_days: 60,
        title: 'Overdue Customer: Customer 01', description: 'Overdue more than 60 days: USD 900,000', action: 'Review credit limit', amount: 900_000,
      },
      {
        type: 'operational_risk', severity: 'medium', title: 'Stock Outs: 120 Items',
        description: 'Multiple items out of stock', action: 'Review reorder levels', amount: null,
      },
    ],
    total_customers: 531,
    total_suppliers: 88,
    total_items: 3870,
  },
  credit_risk: {
    total_outstanding: 4_200_000,
    high_risk_customers: 53,
    critical_customers: 12,
    scored_customers: CUSTOMERS_SCORED,
    risk_category_counts: { Critical: 12, High: 41, Medium: 160, Low: 310 },
    avg_days_overdue: 41,
    avg_days_overdue_basis: 'Open invoices, last 12 months',
    aging_analysis: aging([1_500_000, 1_000_000, 800_000, 500_000, 400_000], [210, 150, 90, 60, 40]),
    customer_risk_scores: customers,
    customer_risk_scores_basis: `Top 50 of ${CUSTOMERS_SCORED} scored customers, by amount owed`,
  },
  payables_risk: {
    total_outstanding: 2_900_000,
    high_risk_suppliers: 5,
    avg_days_overdue: 38,
    avg_days_overdue_basis: 'Open bills, last 12 months',
    aging_analysis: aging([1_200_000, 700_000, 500_000, 300_000, 200_000], [90, 60, 40, 30, 20]),
    supplier_risk_scores: suppliers,
  },
  cashflow_risk: {
    current_working_capital: 1_800_000,
    working_capital_ratio: 1.45,
    top_customer_share: 18.4,
    concentration_limit_pct: 20,
    customer_concentration: [
      { customer: 'CUST-001', customer_name: 'Customer 01', revenue: 1_840_000, revenue_share: 18.4 },
      { customer: 'CUST-002', customer_name: 'Customer 02', revenue: 1_200_000, revenue_share: 12 },
    ],
    overdue_days_trend: [
      { period: '2026-10', avg_days_overdue: 36 },
      { period: '2026-11', avg_days_overdue: 41 },
    ],
    exposure_trend: [
      { period: '2026-10', receivables: 3_900_000, payables: 2_600_000, py_receivables: 3_500_000, py_payables: 2_400_000 },
      { period: '2026-11', receivables: 4_000_000, payables: 2_700_000, py_receivables: 3_600_000, py_payables: 2_500_000 },
      { period: '2026-12', receivables: 4_200_000, payables: 2_900_000, py_receivables: 3_700_000, py_payables: 2_600_000 },
    ],
    cash_risk: {
      severity: 'critical',
      basis: 'Bank and cash accounts, fixed deposits excluded',
      liquid_cash: 640_000,
      fd_balance: 200_000,
      total_cash: 840_000,
      runway_months: 0.8,
      runway_basis: 'Liquid cash / average monthly purchase bills, last 6 months',
      liquid_cash_change_pct: -12.5,
      liquid_cash_change_basis: 'vs close of November',
    },
    cash_forecast: null,
  },
  operational_risk: {
    process_risks: {
      invoice_error_rate: 1.25,
      average_approval_time: 2,
      average_approval_seconds: 172_800,
      approval_sample: 120,
      approval_basis: 'Mean wait on 120 completed workflow actions',
      system_downtime_incidents: null,
    },
    inventory_risks: [
      { item_group: 'Chemicals', total_items: 2000, stockout_items: 80, stock_value: 1_200_000, risk_category: 'Medium' },
      { item_group: 'Packaging', total_items: 1870, stockout_items: 40, stock_value: 300_000, risk_category: 'Low' },
    ],
    supplier_performance: [
      { supplier: 'SUP-001', supplier_name: 'Supplier 01', total_orders: 40, total_value: 800_000, avg_delay_days: 4, cancelled_orders: 2, risk_category: 'Medium' },
      { supplier: 'SUP-002', supplier_name: 'Supplier 02', total_orders: 22, total_value: 300_000, avg_delay_days: 0, cancelled_orders: 0, risk_category: 'Low' },
    ],
  },
  compliance_risk: {
    gst_status: {
      gstr1_status: 'Compliant', gstr1_latest_period: '112026',
      gstr3b_status: 'Compliant', gstr3b_latest_period: '112026',
      einvoice_coverage_pct: 98.2, einvoice_coverage_target_pct: 95, einvoice_pending_value: 0,
    },
    document_audit: [{ document_type: 'Sales Invoice', total_docs: 1000, incomplete_docs: 12 }],
    licenses: [{ license_type: 'GST registration', reference: '27AAAAA0000A1Z5', status: 'Active', risk_level: 'low' }],
    score_rule: 'Compliance risk is the share of checks that fail',
  },
  predictive_analytics: {
    cash_flow_forecast: { status: 'success', forecast: [] },
    revenue_forecast: { status: 'no_data', forecast: [] },
    anomalies: [],
    anomalies_basis: 'Last 7 invoicing days against the prior 30-day daily average',
    early_warnings: [
      { title: 'Cash falls below zero', description: 'Forecast balance turns negative', timeframe: 'In 24 days', severity: 'high', amount: null },
    ],
    payment_risk_forecast: {
      average_market_delay: 12,
      high_risk_customers: [{ customer: 'CUST-001', avg_delay_days: 41, risk_category: 'High', risk_score: 70 }],
    },
  },
  tab_briefs: BRIEFS,
}

/**
 * A scratch site: no invoices, stock or ledger. Aging buckets come back as five
 * zero rows; the server sends no brief for a tab it has nothing to judge
 * (tab_briefs/risk.py returns None), only the cash and ledger briefs remain.
 */
const EMPTY_SITE = {
  status: 'success',
  generated_at: GENERATED_AT,
  company: 'JKM Chemtrade',
  base_currency: 'USD',
  overview: {
    aggregate_risk_score: 0,
    aggregate_risk_category: 'Low',
    risk_verdict: 'Credit is the primary driver (0/100, Low) · Low overall',
    risk_components: {
      credit_risk: { score: 0, category: 'Low', weight_pct: 30, contribution: 0 },
      cashflow_risk: { score: 0, category: 'Low', weight_pct: 30, contribution: 0 },
      operational_risk: { score: 0, category: 'Low', weight_pct: 25, contribution: 0 },
      compliance_risk: { score: 0, category: 'Low', weight_pct: 15, contribution: 0 },
    },
    risk_bands: BANDS,
    risk_matrix: [] as unknown[],
    alerts: [] as unknown[],
    total_customers: 0,
    total_suppliers: 0,
    total_items: 0,
  },
  credit_risk: {
    total_outstanding: 0,
    high_risk_customers: 0,
    critical_customers: 0,
    scored_customers: 0,
    risk_category_counts: { Critical: 0, High: 0, Medium: 0, Low: 0 },
    avg_days_overdue: null,
    aging_analysis: aging([0, 0, 0, 0, 0], [0, 0, 0, 0, 0]),
    customer_risk_scores: [] as unknown[],
    customer_risk_scores_basis: 'No scored customers',
  },
  payables_risk: {
    total_outstanding: 0,
    high_risk_suppliers: 0,
    avg_days_overdue: null,
    aging_analysis: aging([0, 0, 0, 0, 0], [0, 0, 0, 0, 0]),
    supplier_risk_scores: [] as unknown[],
  },
  cashflow_risk: {
    current_working_capital: 0,
    working_capital_ratio: 0,
    top_customer_share: 0,
    concentration_limit_pct: 20,
    customer_concentration: [] as unknown[],
    overdue_days_trend: [] as unknown[],
    exposure_trend: [] as unknown[],
    cash_risk: { severity: 'none', basis: 'Bank and cash accounts', liquid_cash: 0, fd_balance: 0, total_cash: 0, runway_months: 0, liquid_cash_change_pct: null },
    cash_forecast: null,
  },
  operational_risk: {
    process_risks: { invoice_error_rate: null, average_approval_time: null, average_approval_seconds: null, approval_sample: 0, system_downtime_incidents: null },
    inventory_risks: [] as unknown[],
    supplier_performance: [] as unknown[],
  },
  compliance_risk: { gst_status: {}, document_audit: [] as unknown[], licenses: [] as unknown[] },
  predictive_analytics: {
    cash_flow_forecast: { status: 'insufficient_data', forecast: [] },
    revenue_forecast: { status: 'insufficient_data', forecast: [] },
    anomalies: [] as unknown[],
    early_warnings: [] as unknown[],
    payment_risk_forecast: { high_risk_customers: [] as unknown[] },
  },
  tab_briefs: {
    cashflow: { severity: 'none', headline: 'Liquid cash is 0 and there are no purchase bills to measure runway against.' },
    ledger: BRIEFS.ledger,
  },
}

/** The page's unmeasured figures, nulled. Everything else stays as in the full site. */
const UNMEASURED_SITE = {
  ...FULL_SITE,
  credit_risk: { ...FULL_SITE.credit_risk, avg_days_overdue: null, total_outstanding: null },
  payables_risk: { ...FULL_SITE.payables_risk, avg_days_overdue: null, total_outstanding: null },
  cashflow_risk: {
    ...FULL_SITE.cashflow_risk,
    working_capital_ratio: null,
    top_customer_share: null,
    cash_risk: { ...FULL_SITE.cashflow_risk.cash_risk, runway_months: null, liquid_cash: null, liquid_cash_change_pct: null },
  },
  operational_risk: {
    ...FULL_SITE.operational_risk,
    process_risks: { ...FULL_SITE.operational_risk.process_risks, invoice_error_rate: null, average_approval_seconds: null },
  },
  compliance_risk: {
    ...FULL_SITE.compliance_risk,
    gst_status: { ...FULL_SITE.compliance_risk.gst_status, einvoice_coverage_pct: null, einvoice_pending_value: null },
  },
}

async function mountRisk(data: Record<string, unknown>) {
  payload.current = data
  const wrapper = mount(RiskIntelligence, {
    global: { stubs: { IntelligenceDrillDown: true, RouterLink: true, IntelligenceChart: true } },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

async function openTab(wrapper: VueWrapper, label: string) {
  const tab = wrapper.findAll('[role="tab"]').find((t) => t.text() === label)
  expect(tab, `tab ${label}`).toBeTruthy()
  // reka-ui tabs activate on mousedown, not click (see HRIntelligence.spec.ts).
  await tab!.trigger('mousedown', { button: 0 })
  await nextTick()
  await flushPromises()
}

/** The value shown beside a stat label (StatStrip or KpiCard), whatever the markup around it. */
function figureOf(wrapper: VueWrapper, label: string): string {
  const dt = wrapper.findAll('dt').find((d) => d.text().startsWith(label))
  expect(dt, `figure ${label}`).toBeTruthy()
  return dt!.element.parentElement!.textContent!.replace(dt!.text(), '').trim()
}

const BAD_TEXT = /\bNaN\b|undefined|\bnull\b|Infinity/

beforeEach(() => {
  document.body.innerHTML = ''
})

describe('X2: every tab opens on the server verdict and its severity word', () => {
  it('Overview shows the risk verdict with the overall category', async () => {
    const wrapper = await mountRisk(FULL_SITE)
    const hero = wrapper.findAll('section').find((s) => s.text().includes(FULL_SITE.overview.risk_verdict))
    expect(hero, 'verdict hero').toBeTruthy()
    expect(hero!.text()).toContain('Medium')
    wrapper.unmount()
  })

  for (const [label, key] of BRIEF_TABS) {
    it(`${label} shows its brief headline verbatim${BRIEFS[key].severity === 'none' ? '' : ' and severity word'}`, async () => {
      const wrapper = await mountRisk(FULL_SITE)
      await openTab(wrapper, label)
      const h2 = wrapper.findAll('h2').find((h) => h.text() === BRIEFS[key].headline)
      expect(h2, `headline for ${key}`).toBeTruthy()
      const banner = h2!.element.closest('section')!.textContent!
      if (BRIEFS[key].severity === 'none') {
        expect(banner).not.toMatch(/Critical|High|Medium|Low/)
      } else {
        expect(banner).toContain(severityBadge(BRIEFS[key].severity).label)
      }
      wrapper.unmount()
    })
  }
})

describe('X3: no strip carries more than six figures', () => {
  for (const label of ALL_TABS) {
    it(`${label}`, async () => {
      const wrapper = await mountRisk(FULL_SITE)
      if (label !== 'Overview') await openTab(wrapper, label)
      const grids = wrapper.findAll('dl').filter((d) => d.classes().includes('grid-cols-2'))
      for (const dl of grids) expect(dl.element.children.length).toBeLessThanOrEqual(6)
      wrapper.unmount()
    })
  }
})

describe('X4: an unmeasured figure is a dash or "Not measured", never 0 or a broken token', () => {
  for (const [name, data] of [['full site', FULL_SITE], ['unmeasured site', UNMEASURED_SITE], ['empty site', EMPTY_SITE]] as const) {
    it(`${name}: no tab prints NaN, undefined, null or Infinity`, async () => {
      const wrapper = await mountRisk(data)
      for (const label of ALL_TABS) {
        if (label !== 'Overview') await openTab(wrapper, label)
        expect(wrapper.text(), label).not.toMatch(BAD_TEXT)
      }
      wrapper.unmount()
    })
  }

  it('null figures render a dash on the strips and the process indicators', async () => {
    const wrapper = await mountRisk(UNMEASURED_SITE)
    await openTab(wrapper, 'Credit risk')
    expect(figureOf(wrapper, 'Total receivables')).toMatch(/^-/)
    expect(figureOf(wrapper, 'Average days overdue')).toMatch(/^-/)
    await openTab(wrapper, 'Payables risk')
    expect(figureOf(wrapper, 'Total payables')).toMatch(/^-/)
    expect(figureOf(wrapper, 'Average days overdue')).toMatch(/^-/)
    await openTab(wrapper, 'Cash flow risk')
    expect(figureOf(wrapper, 'Liquid cash')).toMatch(/^-/)
    expect(figureOf(wrapper, 'Cash runway')).toMatch(/^-/)
    expect(figureOf(wrapper, 'Working capital ratio')).toMatch(/^-/)
    expect(figureOf(wrapper, 'Top customer share')).toMatch(/^-/)
    await openTab(wrapper, 'Operational risk')
    for (const label of ['Invoice error rate', 'Average approval time']) {
      const section = wrapper.findAll('section').find((x) => x.find('h2').text() === 'Process indicators')!
      const row = section.findAll('dt').find((d) => d.text() === label)!.element.parentElement!.parentElement!
      expect(row.textContent, label).toContain('Not measured')
      expect(row.textContent!.trim(), label).toMatch(/-$/)
    }
    wrapper.unmount()
  })

  it('downtime is not measured on this site: a dash and the reason, not 0', async () => {
    const wrapper = await mountRisk(FULL_SITE)
    await openTab(wrapper, 'Operational risk')
    const row = wrapper.findAll('dt').find((d) => d.text() === 'System downtime')!.element.parentElement!.parentElement!
    expect(row.textContent).toContain('Not measured')
    expect(row.textContent!.trim()).toMatch(/-$/)
    expect(row.textContent).not.toMatch(/\b0\b/)
    wrapper.unmount()
  })
})

describe('X4 on an empty site: no customers, no share and no forecast to report', () => {
  it('top customer share and the cash forecast are dashes, not 0.0% or a 0-day forecast', async () => {
    const wrapper = await mountRisk(EMPTY_SITE)
    await openTab(wrapper, 'Cash flow risk')
    expect(figureOf(wrapper, 'Top customer share')).toMatch(/^-/)
    await openTab(wrapper, 'Predictive analytics')
    expect(figureOf(wrapper, 'Cash forecast')).toMatch(/^-/)
    expect(wrapper.text()).not.toContain('0-day')
    wrapper.unmount()
  })
})

describe('X8: a ranked table says how many of how many and offers the rest', () => {
  it('customers: the server basis names the cap, and Show all lists every row', async () => {
    const wrapper = await mountRisk(FULL_SITE)
    await openTab(wrapper, 'Credit risk')
    expect(wrapper.text()).toContain(`Top 50 of ${CUSTOMERS_SCORED} scored customers, by amount owed`)
    expect(wrapper.text()).toContain('Customer 10')
    expect(wrapper.text()).not.toContain('Customer 11')
    const showAll = wrapper.findAll('button').find((b) => b.text() === 'Show all 50')
    expect(showAll, 'Show all row').toBeTruthy()
    await showAll!.trigger('click')
    expect(wrapper.text()).toContain('Customer 50')
    expect(wrapper.findAll('button').some((b) => b.text().startsWith('Show all'))).toBe(false)
    wrapper.unmount()
  })

  it('suppliers: the heading states the count shown against the count held, and Show all lists the rest', async () => {
    const wrapper = await mountRisk(FULL_SITE)
    await openTab(wrapper, 'Payables risk')
    expect(wrapper.text()).toContain('Top 10 of 15 suppliers, by amount owed')
    expect(wrapper.text()).not.toContain('Supplier 11')
    const showAll = wrapper.findAll('button').find((b) => b.text() === 'Show all 15')
    expect(showAll, 'Show all row').toBeTruthy()
    await showAll!.trigger('click')
    expect(wrapper.text()).toContain('Supplier 15')
    expect(wrapper.text()).toContain('15 suppliers, by amount owed')
    wrapper.unmount()
  })

  it('a table that fits offers no Show all row', async () => {
    const wrapper = await mountRisk(FULL_SITE)
    await openTab(wrapper, 'Operational risk')
    expect(wrapper.findAll('button').some((b) => b.text().startsWith('Show all'))).toBe(false)
    wrapper.unmount()
  })
})

describe('X10: each tab names its sources and when the data was read', () => {
  for (const label of ALL_TABS) {
    it(`${label}`, async () => {
      const wrapper = await mountRisk(FULL_SITE)
      if (label !== 'Overview') await openTab(wrapper, label)
      expect(wrapper.text()).toMatch(/Source: [^.]+\./)
      expect(wrapper.text()).toContain(`Retrieved ${formatDate(GENERATED_AT)}`)
      wrapper.unmount()
    })
  }
})

describe('X17: an empty site renders and says why', () => {
  for (const label of ALL_TABS) {
    it(`${label} renders without an error and with a reason`, async () => {
      const wrapper = await mountRisk(EMPTY_SITE)
      if (label !== 'Overview') await openTab(wrapper, label)
      const text = wrapper.text()
      expect(text).not.toMatch(BAD_TEXT)
      expect(text).not.toMatch(/went wrong|failed to load|could not load|unable to load|Retry/i)
      expect(wrapper.find('h2, h3').exists()).toBe(true)
      // A tab with no server brief must still give a sentence that says why it is bare.
      const key = BRIEF_TABS.find(([l]) => l === label)?.[1]
      const brief = key ? (EMPTY_SITE.tab_briefs as Record<string, { headline: string }>)[key] : undefined
      if (label === 'Overview') expect(text).toContain(EMPTY_SITE.overview.risk_verdict)
      else if (brief) expect(text).toContain(brief.headline)
      else expect(text).toMatch(/No (receivables|payables|stock or purchase activity|GST filing status) to rate yet|Not enough invoice history to forecast yet/)
      wrapper.unmount()
    })
  }
})

describe('an unmeasured Operational component states its cause', () => {
  it('shows the server reason on the Operational row instead of only a dash', async () => {
    const site = {
      ...EMPTY_SITE,
      overview: {
        ...EMPTY_SITE.overview,
        risk_components: {
          ...EMPTY_SITE.overview.risk_components,
          operational_risk: { score: null, category: null, weight_pct: null, contribution: null, unmeasured_reason: 'No active stock items' },
        },
      },
    }
    const wrapper = await mountRisk(site)
    expect(wrapper.text()).toContain('No active stock items')
    wrapper.unmount()
  })
})

describe('K2 and K3: heat map colour is the server category, band colour has one mapping', () => {
  /** Heat map cells, top row (highest likelihood) first, left to right (lowest impact first). */
  const cellsOf = (wrapper: VueWrapper) =>
    wrapper.findAll('.grid.gap-1 > div').map((c) => ({
      cls: c.classes().join(' '),
      names: c.findAll('span[title]').map((s) => s.attributes('title')),
    }))
  const tintFor = (severity: string) => (severity === 'critical' ? 'bg-surface-red-3' : severityTint(severity))

  it('a cell holding a risk takes that risk\'s server category, even where its score would band differently', async () => {
    const wrapper = await mountRisk(FULL_SITE)
    const cells = cellsOf(wrapper)
    expect(cells).toHaveLength(16)
    for (const r of RISK_MATRIX) {
      const cell = cells.find((c) => c.names.includes(r.name))
      expect(cell, r.name).toBeTruthy()
      // Only cells holding one risk are checked: the rule for two is "worst of them".
      if (cell!.names.length === 1) expect(cell!.cls, r.name).toContain(tintFor(r.risk_category.toLowerCase()))
    }
    // Key supplier failure: likelihood 80 and impact 30 sit in a cell whose midpoints would band medium.
    const supplierCell = cells.find((c) => c.names.includes('Key supplier failure'))!
    expect(supplierCell.cls).toContain(severityTint('low'))
    expect(supplierCell.cls).not.toContain(severityTint('medium'))
    wrapper.unmount()
  })

  it('an empty cell takes the band of its two band midpoints multiplied', async () => {
    const wrapper = await mountRisk(FULL_SITE)
    const cells = cellsOf(wrapper)
    const order = ['low', 'medium', 'high', 'critical'] as const
    const mid = (k: (typeof order)[number]) => (BANDS[k].min + BANDS[k].max) / 2
    const bandOf = (v: number) => order.find((k) => v <= BANDS[k].max) ?? 'critical'
    let checked = 0
    cells.forEach((cell, i) => {
      if (cell.names.length) return
      const likelihood = order[3 - Math.floor(i / 4)]
      const impact = order[i % 4]
      expect(cell.cls, `${likelihood} likelihood, ${impact} impact`).toContain(tintFor(bandOf((mid(likelihood) * mid(impact)) / 100)))
      checked += 1
    })
    expect(checked).toBeGreaterThan(5)
    wrapper.unmount()
  })

  it('the score strip names the band of the overall score and fills each band with the shared severity colour', async () => {
    const wrapper = await mountRisk(FULL_SITE)
    const strip = wrapper.find('[role="img"][aria-label$="band"]')
    expect(strip.attributes('aria-label')).toBe('40/100, Medium band')
    const fills = strip.findAll('.h-2.flex-1').map((d) => d.classes().find((c) => c.startsWith('bg-')))
    expect(fills).toEqual(['low', 'medium', 'high', 'critical'].map((k) => severityFill(k)))
    wrapper.unmount()
  })

  it('every component and register dot carries the word of the server category', async () => {
    const wrapper = await mountRisk(FULL_SITE)
    const text = wrapper.text()
    for (const r of RISK_MATRIX) expect(text).toContain(r.name)
    const credit = wrapper.find('[role="img"][aria-label^="Credit"]')
    expect(credit.attributes('aria-label')).toContain(severityBadge('high').label)
    wrapper.unmount()
  })
})

describe('K7: the credit and payables notes print the rule the server briefs use', () => {
  const rule = readFileSync(resolve(__dirname, '../../../../nakhoda/intelligence/tab_briefs/risk.py'), 'utf8')
  const number = (re: RegExp) => Number(re.exec(rule)?.[1])

  it('risk.py still rates by the 30 and 60 day cut-offs and the three largest balances', () => {
    expect(rule).toMatch(/<=\s*30/)
    expect(rule).toMatch(/<=\s*60/)
    expect(number(/TOP_N\s*=\s*(\d+)/)).toBe(3)
  })

  it('credit: 30 days low, 60 days medium, above that high, or the credit component band if higher', async () => {
    const wrapper = await mountRisk(FULL_SITE)
    await openTab(wrapper, 'Credit risk')
    const note = wrapper.text()
    expect(note).toContain('low up to an average of 30 days past terms, medium up to 60 and high above 60')
    expect(note).toContain('credit component band of the overall score')
    wrapper.unmount()
  })

  it('payables: the same days rule, or the worst of the three largest balances', async () => {
    const wrapper = await mountRisk(FULL_SITE)
    await openTab(wrapper, 'Payables risk')
    const note = wrapper.text()
    expect(note).toContain('low up to an average of 30 days past terms, medium up to 60 and high above 60')
    expect(note).toContain('worst rating among the three largest balances')
    wrapper.unmount()
  })
})
