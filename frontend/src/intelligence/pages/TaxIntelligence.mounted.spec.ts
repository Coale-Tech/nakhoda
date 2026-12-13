import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const payload = vi.hoisted(() => ({ current: null as Record<string, unknown> | null }))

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
vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })

import TaxIntelligence from './TaxIntelligence.vue'

const BROKEN = /\bNaN\b|undefined|\bnull\b|Infinity/

let mounted: VueWrapper | null = null

async function mountAt(tab: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', name: 'TaxIntelligence', component: { template: '<div />' } }],
  })
  await router.push({ path: '/', query: { tab } })
  await router.isReady()
  mounted = mount(TaxIntelligence, {
    global: { plugins: [router], stubs: { IntelligenceDrillDown: true, IntelligenceChart: true, RouterLink: true } },
  })
  await flushPromises()
  return mounted
}

afterEach(() => {
  mounted?.unmount()
  mounted = null
  payload.current = null
})

/** The StatStrip cell for a label: the figure as drawn, and the whole cell's text (figure, comparison, basis). */
function cell(w: VueWrapper, label: string) {
  const dt = w.findAll('dt').find((d) => d.text().startsWith(label))
  if (!dt) throw new Error(`no figure labelled ${label}`)
  const box = dt.element.parentElement!
  return {
    figure: box.querySelector('dd span[aria-hidden="true"]')!.textContent!.trim(),
    text: box.textContent!.replace(/\s+/g, ' ').trim(),
  }
}

// Closed months well in the past, so the page's "running month" filter keeps every row.
const MONTHS = ['2025-04', '2025-05', '2025-06']
const gstSummary = MONTHS.map((month, i) => ({
  month,
  cgst: 90000 + i * 1000,
  sgst: 90000 + i * 1000,
  igst: 20000,
  total_revenue: 2000000,
  py_net_gst: 150000,
}))
const inputTax = MONTHS.map((month) => ({ month, cgst: 30000, sgst: 30000, igst: 10000 }))

const QUEUE_ROW = {
  name: 'ACT-1',
  title: 'Sales invoices missing an IRN',
  action_key: 'tax.missing_irn',
  area: 'tax.missing_irn',
  area_label: 'e-Invoicing',
  priority: 'High',
  status: 'Open',
  exposure: 450000,
  due_date: '2025-06-20',
  due_in_days: -5,
  overdue: true,
  age_days: 14,
}

/** A site with books: every section the page reads carries a measured figure. */
const POPULATED = {
  status: 'success',
  generated_at: '2026-12-12T09:30:00',
  company: 'JKM Chemtrade',
  base_currency: 'INR',
  fiscal_year: { name: '2025-26', start_date: '2025-04-01', end_date: '2026-03-31' },
  tab_briefs: {
    gst: { severity: 'medium', headline: 'GST payable is steady but input credit use is lagging' },
    tds: { severity: 'low', headline: 'TDS is deducted under two sections' },
  },
  gst_summary: gstSummary,
  input_tax: inputTax,
  net_gst: 360000,
  compliance_score: 72,
  itc_health: { accrued: 800000, utilised: 600000, balance: 200000, utilization_pct: 75, at_risk_supplier_unfiled: 40000, at_risk_invoice_count: 7 },
  einvoice_status: { total: 200, filed: 190, coverage_pct: 95, window: { start: '2025-04-01', end: '2025-06-30' } },
  einvoice_compliance_info: {},
  ewaybill_status: { active: 12, pending: 0 },
  filing_compliance: {
    gstr1: { due: 3, filed_due: 3, overdue: 0, status: 'Compliant', due_through: '2025-06' },
    gstr3b: { due: 3, filed_due: 2, overdue: 1, status: 'Overdue', due_through: '2025-06' },
    logged_all_time: [],
  },
  reconciliation_score: { total_count: 100, match_rate_pct: 80, unactioned_count: 12, mismatch_count: 0 },
  tds_summary: {
    total_payable: 50000,
    receivable: 20000,
    net_position: -30000,
    payable_by_section: [{ section: 'TDS Payable - 194C', description: 'TDS Payable - 194C', amount: 50000 }],
  },
  action_queue: {
    available: true,
    rows: [QUEUE_ROW],
    summary: { open: 3, exposure: 900000, overdue: 1, overdue_exposure: 450000, due_soon: 1, unassigned: 2 },
  },
  legal_register: { available: true, rows: [], summary: { open: 2, exposure: 700000, provision: 100000, paid_under_protest: 50000, due_soon: 1, overdue: 0 } },
  tax_cash_outlook: { available: true, overdue: { total: 125000, gst: 100000, tds: 25000 }, gst_periods: [], tds_periods: [], weeks: [] },
  compliance_pulse: { available: false },
  counterparty_risk: {},
  hsn_summary: [],
  tax_forecast: {},
  advance_tax_schedule: [],
  compliance_matrix: [],
  compliance_matrix_by_unit: [],
  rcm_summary: { available: true, books: {}, portal: { available: false }, gap: null },
  pan_exceptions: { available: true, rows: [], summary: {} },
  customs_summary: { available: true, documents: 0, unreconciled: 0 },
}

/** The same site with the measures under test removed: absent, not zero. */
const WITHOUT = (...keys: string[]) => {
  const copy: Record<string, unknown> = JSON.parse(JSON.stringify(POPULATED))
  for (const k of keys) delete copy[k]
  return copy
}

describe('TaxIntelligence mounted: verdict banner', () => {
  it('Overview states the verdict from the action queue, with its date basis', async () => {
    payload.current = POPULATED
    const w = await mountAt('overview')
    expect(w.text()).toContain('1 of 3 open tax actions is overdue')
    expect(w.text()).toMatch(/As of .*2026/)
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('Overview says there is no open exception when the queue summary is zero', async () => {
    payload.current = {
      ...POPULATED,
      action_queue: { available: true, rows: [], summary: { open: 0, overdue: 0 } },
      legal_register: { available: true, rows: [], summary: {} },
      gst_summary: gstSummary,
    }
    const w = await mountAt('overview')
    expect(w.text()).toContain('No open tax exception on the control board')
  })

  it('a sub-tab shows the server brief headline in its banner', async () => {
    payload.current = POPULATED
    const w = await mountAt('gst')
    expect(w.text()).toContain('GST payable is steady but input credit use is lagging')
    wBannerNotOnOtherTabs(w)
  })

  it('a tab with no brief in the payload shows no banner and no broken text', async () => {
    payload.current = POPULATED
    const w = await mountAt('legal')
    expect(w.text()).not.toContain('GST payable is steady')
    expect(w.text()).not.toMatch(BROKEN)
  })
})

function wBannerNotOnOtherTabs(w: VueWrapper) {
  expect(w.text()).not.toContain('TDS is deducted under two sections')
}

describe('TaxIntelligence mounted: headline figures with their basis', () => {
  it('Overview strip: each judged figure carries its target or comparison basis', async () => {
    payload.current = POPULATED
    const w = await mountAt('overview')

    const overdue = cell(w, 'Overdue tax')
    expect(overdue.figure).toMatch(/1,25,000|125,000/)
    expect(overdue.text).toMatch(/GST .*1,00,000|GST .*100,000/)
    expect(overdue.text).toContain('interest accruing')
    expect(overdue.text).toContain('Target')

    const atRisk = cell(w, 'ITC at risk')
    expect(atRisk.figure).toMatch(/40,000/)
    expect(atRisk.text).toContain('7 invoices, supplier has not filed')

    const health = cell(w, 'Compliance health')
    expect(health.figure).toBe('72/100')
    expect(health.text).toContain('Score out of 100, 80 or more is good')
    expect(health.text).toContain('Target 80/100')

    // Closed-month net GST is judged against the same month last year.
    const net = cell(w, 'Net GST, 2025-06 (closed month)')
    expect(net.text).toContain('vs prior year')
  })

  it('GST tab strip: each figure shows its basis hint', async () => {
    payload.current = POPULATED
    const w = await mountAt('gst')

    expect(cell(w, 'Net GST').figure).toMatch(/3,60,000|360,000/)
    expect(cell(w, 'Net GST').text).toContain('Net payable, 2025-04 to 2025-06, closed and running months')

    expect(cell(w, 'Input credit used').figure).toBe('75.0%')
    expect(cell(w, 'Input credit used').text).toContain('Of credit accrued')

    const einvoice = cell(w, 'FY e-Invoice coverage')
    expect(einvoice.figure).toBe('95.0%')
    expect(einvoice.text).toContain('190 of 200 with IRN, 2025-04-01 to 2025-06-30')
    expect(einvoice.text).toContain('Target 95%')

    const recon = cell(w, 'Reconciliation match rate')
    expect(recon.figure).toBe('80.0%')
    expect(recon.text).toContain('Matched of all 2A/2B rows, 12 unactioned')
  })

  it('TDS tab strip: each figure shows its basis hint', async () => {
    payload.current = POPULATED
    const w = await mountAt('tds')
    expect(cell(w, 'TDS we owe on supplier bills').text).toContain('Deducted in the selected period, by section')
    expect(cell(w, 'Deducted by customers').text).toContain('Recoverable with the deductor certificate')
    expect(cell(w, 'Net position').text).toContain('TDS deducted by customers set against TDS we owe')
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('Action queue strip shows counts with their basis', async () => {
    payload.current = POPULATED
    const w = await mountAt('actions')
    expect(cell(w, 'Open actions').figure).toBe('3')
    expect(cell(w, 'Open actions').text).toContain('Open now, not limited to the selected period')
    expect(cell(w, 'Overdue').figure).toBe('1')
    expect(cell(w, 'Overdue').text).toMatch(/4,50,000|450,000/)
  })
})

describe('TaxIntelligence mounted: an absent value is a dash, never an invented 0', () => {
  it('GST tab: unmeasured rates and net GST draw "-" and no zero', async () => {
    payload.current = {
      ...WITHOUT('net_gst', 'gst_summary', 'input_tax'),
      itc_health: {},
      einvoice_status: {},
      reconciliation_score: {},
    }
    const w = await mountAt('gst')
    for (const label of ['Net GST', 'Input credit used', 'FY e-Invoice coverage', 'Reconciliation match rate']) {
      const { figure } = cell(w, label)
      expect(figure, label).toBe('-')
      expect(figure, label).not.toMatch(/\d/)
    }
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('GST tab: a rate over zero invoices is a dash even though the server sent 0.0', async () => {
    payload.current = {
      ...POPULATED,
      itc_health: { accrued: 0, utilization_pct: 0 },
      einvoice_status: { total: 0, filed: 0, coverage_pct: 0 },
      reconciliation_score: { total_count: 0, match_rate_pct: 0 },
    }
    const w = await mountAt('gst')
    for (const label of ['Input credit used', 'FY e-Invoice coverage', 'Reconciliation match rate']) {
      expect(cell(w, label).figure, label).toBe('-')
    }
  })

  it('TDS tab: absent customer deductions and net position are dashes', async () => {
    payload.current = { ...POPULATED, tds_summary: { total_payable: 50000, payable_by_section: [] } }
    const w = await mountAt('tds')
    expect(cell(w, 'TDS we owe on supplier bills').figure).toMatch(/50,000/)
    for (const label of ['Deducted by customers', 'Net position', 'Challans on the calendar']) {
      expect(cell(w, label).figure, label).toBe('-')
    }
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('Notices tab: absent register figures are dashes and the page has no broken text', async () => {
    payload.current = { ...POPULATED, legal_register: { available: true, rows: [], summary: { open: 2 } } }
    const w = await mountAt('legal')
    expect(cell(w, 'Open matters').figure).toBe('2')
    for (const label of ['Demand under review', 'Provision held', 'Paid under protest', 'Replies due soon']) {
      expect(cell(w, label).figure, label).toBe('-')
    }
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('Overview: a missing compliance score and overdue total are dashes, not 0', async () => {
    payload.current = {
      ...WITHOUT('compliance_score'),
      tax_cash_outlook: { available: true, weeks: [] },
      itc_health: {},
    }
    const w = await mountAt('overview')
    for (const label of ['Overdue tax', 'ITC at risk', 'Compliance health']) {
      expect(cell(w, label).figure, label).toBe('-')
    }
    expect(w.text()).not.toMatch(BROKEN)
  })
})

describe('TaxIntelligence mounted: empty site', () => {
  const EMPTY = {
    status: 'success',
    generated_at: '2026-12-12T09:30:00',
    base_currency: 'INR',
    tab_briefs: {},
    gst_summary: [],
    input_tax: [],
    action_queue: { available: true, rows: [], summary: { open: 0, overdue: 0 } },
    legal_register: { available: true, rows: [], summary: {} },
    tax_cash_outlook: { available: true, weeks: [] },
  }

  it('Overview says there is no tax activity instead of drawing figures', async () => {
    payload.current = EMPTY
    const w = await mountAt('overview')
    const text = w.text()
    expect(text).toContain('No tax activity in this range')
    expect(text).not.toMatch(/\d open tax action|No open tax exception/)
    expect(text).not.toMatch(BROKEN)
  })

  it('GST tab keeps dashes in the strip and states the empty table', async () => {
    payload.current = EMPTY
    const w = await mountAt('gst')
    expect(cell(w, 'Net GST').figure).toBe('-')
    expect(w.text()).toContain('No GST data in this period')
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('Action queue and Notices tabs say there is nothing, with no figure drawn as 0', async () => {
    payload.current = EMPTY
    const actions = await mountAt('actions')
    expect(actions.text()).toContain('No open tax exception')
    expect(cell(actions, 'Open actions').figure).toBe('0')
    expect(actions.text()).not.toMatch(BROKEN)
    actions.unmount()

    const legal = await mountAt('legal')
    expect(legal.text()).toContain('No matter on the register')
    expect(cell(legal, 'Demand under review').figure).toBe('-')
    expect(legal.text()).not.toMatch(BROKEN)
  })
})
