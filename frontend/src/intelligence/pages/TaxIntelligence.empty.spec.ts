import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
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

import TaxIntelligence from './TaxIntelligence.vue'

const TABS: [id: string, label: string][] = [
  ['overview', 'Overview'],
  ['gst', 'GST'],
  ['compliance', 'Compliance'],
  ['tds', 'TDS & TCS'],
  ['planning', 'Income tax'],
  ['legal', 'Notices & Legal'],
  ['customs', 'Customs'],
  ['actions', 'Action queue'],
]
const BAD_TEXT = /\bNaN\b|undefined|\bnull\b|Infinity/

const GENERATED_AT = '2026-12-12T09:30:00'
const FISCAL_YEAR = { name: '2026-27', start_date: '2026-04-01', end_date: '2027-03-31' }

/** Shared by every shape: what `train()` always sends, whatever the sections hold. */
const ENVELOPE = {
  status: 'success',
  generated_at: GENERATED_AT,
  company: 'JKM Chemtrade',
  base_currency: 'INR',
  fiscal_year: FISCAL_YEAR,
  einvoice_compliance_info: {},
  tab_briefs: {},
}

const QUEUE = { available: true, base_currency: 'INR', rows: [] as unknown[], summary: { open: 0, exposure: 0, overdue: 0, overdue_exposure: 0, due_soon: 0, unassigned: 0, by_priority: {}, by_owner_role: {} } }
const LEGAL = { available: true, rows: [] as unknown[], summary: { open: 0, exposure: 0, provision: 0, disputed: 0, paid_under_protest: 0, overdue: 0, due_soon: 0, without_evidence: 0 } }

/**
 * india_compliance is installed and the books hold nothing in the window:
 * the shape each getter in india_tax_intelligence/data.py and control.py returns
 * when its query finds no rows.
 */
const EMPTY_SITE = {
  ...ENVELOPE,
  gst_summary: [] as unknown[],
  input_tax: [] as unknown[],
  itc_health: { available: 0, accrued: 0, utilised: 0, balance: 0, ineligible: 0, utilizable: 0, utilization_pct: 0, at_risk_supplier_unfiled: 0, at_risk_invoice_count: 0, recon_unactioned: 0 },
  tds_summary: { payable_by_section: [] as unknown[], total_payable: 0, receivable: 0, net_position: 0 },
  einvoice_status: { total: 0, filed: 0, pending: 0, failed: 0, exempt: 0, all_invoices: 0, pending_value: 0, coverage_pct: 0, window: { start: '2026-04-01', end: '2026-12-12' } },
  ewaybill_status: { total: 0, active: 0, pending: 0, failed: 0, not_applicable: 0, cancelled: 0, by_status: [] as unknown[] },
  filing_compliance: { gstr1: { total: 0, filed: 0, due: 0, filed_due: 0, overdue: 0, status: 'No Data' }, gstr3b: { total: 0, filed: 0, due: 0, filed_due: 0, overdue: 0, status: 'No Data' }, logged_all_time: [] as unknown[] },
  counterparty_risk: { registry_total: 0, active: 0, cancelled: 0, suspended: 0, blocked: 0, status_unknown: 0, transacted_at_risk_parties: 0, transacted_at_risk_value: 0 },
  reconciliation_score: { matched_count: 0, matched_amount: 0, suggested_count: 0, suggested_amount: 0, mismatch_count: 0, mismatch_amount: 0, unmatched_count: 0, unmatched_amount: 0, manual_match_count: 0, manual_match_amount: 0, amended_count: 0, amended_amount: 0, total_count: 0, unactioned_count: 0, data_from: '', data_through: '', match_rate_pct: 0 },
  hsn_summary: [] as unknown[],
  tax_forecast: {},
  advance_tax_schedule: [] as unknown[],
  net_gst: 0,
  effective_tax_rate: 0,
  total_revenue: 0,
  total_revenue_label: '2026-04-01 to 2027-03-31',
  compliance_score: 0,
  action_queue: QUEUE,
  legal_register: LEGAL,
  tax_cash_outlook: { available: true, weeks: [] as unknown[], overdue: 0, total_horizon: 0, peak_week: null },
  compliance_pulse: { available: true, compliance_score: 0, open_items: 0, overdue: 0, due_soon: 0, on_track: 0, exposure: 0, unassigned: 0, without_evidence: 0, sources: { action_board: true, legal_register: true } },
  compliance_matrix: [] as unknown[],
  compliance_matrix_by_unit: [] as unknown[],
  rcm_summary: { available: true, books: { invoices: 0, taxable_value: 0, tax: 0, liability: 0, credit: 0, net_cash: 0 }, portal: { available: false, reason: 'No portal data' }, gap: null },
  pan_exceptions: { available: true, rows: [] as unknown[], summary: { suppliers_missing_pan: 0, transacted_in_window: 0, exposure: 0, statutory_basis: 'Sec 206AA: higher of specified rate or 20% where PAN is absent' } },
  customs_summary: { available: true, documents: 0, note: 'No Bill of Entry documents recorded for this window', customs_duty: 0, by_reconciliation_status: [] as unknown[], unreconciled: 0 },
}

/** Every section failed to load: the `_safe` defaults in model.py (empty dicts and lists, `_unavailable` control sections). */
const unavailable = (reason: string, extra: Record<string, unknown> = {}) => ({ available: false, reason, ...extra })
const FAILED_SECTIONS = {
  ...ENVELOPE,
  gst_summary: [] as unknown[],
  input_tax: [] as unknown[],
  itc_health: {},
  tds_summary: {},
  einvoice_status: {},
  ewaybill_status: {},
  filing_compliance: {},
  counterparty_risk: {},
  reconciliation_score: {},
  hsn_summary: [] as unknown[],
  tax_forecast: {},
  advance_tax_schedule: [] as unknown[],
  net_gst: 0,
  effective_tax_rate: 0,
  total_revenue: 0,
  total_revenue_label: null,
  compliance_score: 0,
  action_queue: unavailable('Action queue failed to load', { rows: [], summary: {} }),
  legal_register: unavailable('Legal register failed to load', { rows: [], summary: {} }),
  tax_cash_outlook: unavailable('Cash outlook failed to load', { weeks: [] }),
  compliance_pulse: { available: false, compliance_score: 0, open_items: 0, overdue: 0, due_soon: 0, on_track: 0, exposure: 0, unassigned: 0, without_evidence: 0, sources: { action_board: false, legal_register: false } },
  compliance_matrix: [] as unknown[],
  compliance_matrix_by_unit: [] as unknown[],
  rcm_summary: unavailable('RCM summary failed to load'),
  pan_exceptions: unavailable('PAN exceptions failed to load', { rows: [], summary: {} }),
  customs_summary: unavailable('Customs summary failed to load'),
}

/** india_compliance is not installed: each GST getter returns the same error stub. */
const NO_INDIA_COMPLIANCE = {
  ...FAILED_SECTIONS,
  itc_health: { error: 'india_compliance not installed' },
  einvoice_status: { error: 'india_compliance not installed' },
  ewaybill_status: { error: 'india_compliance not installed' },
  filing_compliance: { error: 'india_compliance not installed' },
  reconciliation_score: { error: 'india_compliance not installed' },
  counterparty_risk: { error: 'india_compliance not installed' },
}

async function mountAt(tab: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', name: 'TaxIntelligence', component: { template: '<div />' } }],
  })
  await router.push({ path: '/', query: { tab } })
  await router.isReady()
  const wrapper = mount(TaxIntelligence, {
    global: { plugins: [router], stubs: { IntelligenceDrillDown: true, IntelligenceChart: true, RouterLink: true } },
  })
  await flushPromises()
  return wrapper
}

const SITES = [
  ['empty books', EMPTY_SITE],
  ['sections failed to load', FAILED_SECTIONS],
  ['india_compliance not installed', NO_INDIA_COMPLIANCE],
] as const

/** What each tab says in place of data. A tab may match any one of its phrases. */
const WHY: Record<string, RegExp> = {
  overview: /No tax activity in this range/,
  gst: /No GST data in this period/,
  compliance: /Coverage by tax area/,
  tds: /No TDS deducted in this period/,
  planning: /No monthly GST in this period/,
  legal: /No matter on the register/,
  customs: /No Bill of Entry documents recorded for this window|No reverse-charge activity in this period/,
  actions: /No open tax exception/,
}

/** The text of one StatStrip row, found by its label. */
const rowOf = (wrapper: VueWrapper, label: string) => {
  const dt = wrapper.findAll('dt').find((d) => d.text() === label)
  if (!dt) throw new Error(`no figure labelled ${label}`)
  return dt.element.parentElement!.textContent!
}

describe('X17: an empty site renders every tab and says why', () => {
  for (const [name, site] of SITES) {
    for (const [id, label] of TABS) {
      it(`${name}: ${label} renders without a broken value and says why`, async () => {
        payload.current = site
        const wrapper = await mountAt(id)
        const text = wrapper.text()
        expect(text.length).toBeGreaterThan(0)
        expect(text).not.toMatch(BAD_TEXT)
        expect(text).not.toMatch(/went wrong|failed to load|could not load|unable to load|Retry/i)
        expect(text).toMatch(WHY[id])
        wrapper.unmount()
      })
    }
  }
})

describe('X4: a rate over nothing is not 0%, and a section that did not load is a dash', () => {
  it('empty books: e-Invoice coverage, reconciliation and credit used are dashes, not 0.0%', async () => {
    payload.current = EMPTY_SITE
    const wrapper = await mountAt('gst')
    for (const label of ['Input credit used', 'FY e-Invoice coverage', 'Reconciliation match rate']) {
      const row = rowOf(wrapper, label)
      expect(row, label).not.toMatch(/\b0\.0%/)
      expect(row, label).toMatch(/-/)
    }
    wrapper.unmount()
  })

  it('empty books: the GST returns panel rates nothing instead of flagging a shortfall', async () => {
    payload.current = EMPTY_SITE
    const wrapper = await mountAt('gst')
    expect(wrapper.text()).not.toMatch(/\(watch\)|\(needs attention\)/)
    wrapper.unmount()
  })

  it('empty books: the compliance tab raises no filing or coverage alert for periods and invoices that do not exist', async () => {
    payload.current = EMPTY_SITE
    const wrapper = await mountAt('compliance')
    expect(wrapper.text()).not.toMatch(/periods due through|below the .* target|not filed\./)
    wrapper.unmount()
  })

  for (const [name, site] of [SITES[1], SITES[2]]) {
    it(`${name}: unmeasured figures are dashes on the GST, TDS and Notices tabs`, async () => {
      payload.current = site
      for (const [tab, labels] of [
        ['gst', ['Input credit used', 'FY e-Invoice coverage', 'Reconciliation match rate']],
        ['tds', ['TDS we owe on supplier bills', 'Deducted by customers', 'Net position']],
        ['legal', ['Open matters', 'Demand under review', 'Provision held']],
      ] as const) {
        const wrapper = await mountAt(tab)
        for (const label of labels) expect(rowOf(wrapper, label), `${tab}: ${label}`).toMatch(/-/)
        wrapper.unmount()
      }
    })
  }
})
