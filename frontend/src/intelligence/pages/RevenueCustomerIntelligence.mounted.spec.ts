import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })

type Json = Record<string, unknown>
const payloads = vi.hoisted(() => ({ sales: null as Record<string, unknown> | null, customers: null as Record<string, unknown> | null }))

vi.mock('../helpers/api', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  apiCall: vi.fn(async () => ({})),
}))
vi.mock('../composables/useIntelligenceDashboard', async () => {
  const { computed, ref } = await import('vue')
  return {
    useIntelligenceDashboard: (opts: { url: string }) => {
      const read = () => (opts.url.endsWith('sales_intelligence') ? payloads.sales : payloads.customers)
      return {
        data: computed(() => read()),
        loading: computed(() => false),
        refreshing: ref(false),
        error: ref(null),
        isPermissionError: ref(false),
        warming: ref(false),
        notImplemented: ref(false),
        notImplementedMessage: ref(null),
        hasData: computed(() => read() !== null),
        reload: () => {},
        retry: () => {},
      }
    },
  }
})

import RevenueCustomerIntelligence from './RevenueCustomerIntelligence.vue'

const BROKEN = /\bNaN\b|undefined|\bnull\b|Infinity/

const sales = (): Json => ({
  status: 'success',
  analysis_date: '2026-12-12T09:30:00',
  base_currency: 'USD',
  revenue_basis: 'net_of_tax',
  date_filter: '12m',
  summary: {
    total_revenue: 5000000,
    total_transactions: 400,
    overall_margin: 22.5,
    dso: 41.2,
    fulfillment_rate: 90,
    trailing_12m: { growth_pct: -6.4, basis: '2025-12-13 to 2026-12-12 vs 2024-12-13 to 2025-12-12', same_window: true },
  },
  revenue_metrics: { total_revenue: 5000000, total_transactions: 400, daily_sales: [], weekly_sales: [], monthly_sales: [] },
  payment_mix: {},
  sales_reps: { reps: [] },
  comparisons: { monthly_trend: [] },
  dimensions: {},
  margins: { overall_margin: 22.5, total_revenue: 5000000, margin_trend: [{ month: '2026-10', margin_pct: 23, is_partial: false }, { month: '2026-11', margin_pct: 22, is_partial: false }] },
  fulfillment: { fulfillment_rate: 90, fulfilled: 18, total_orders: 20, dso: 41.2, dso_basis: 'Billing from 2025-12-13 to 2026-12-12 (trailing 12 months)' },
  forecasts: {},
  tab_briefs: {},
})
const customers = (): Json => ({
  status: 'success',
  base_currency: 'USD',
  revenue_basis: 'net_of_tax',
  summary: { churn_risk_distribution: { Low: 20, Medium: 10, High: 3, Critical: 2 } },
  customers: [],
  at_risk_customers: [],
  top_customers: [],
})

async function mountShell(): Promise<VueWrapper> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', name: 'RevenueCustomerIntelligence', component: { template: '<div />' } }],
  })
  await router.push('/')
  await router.isReady()
  const w = mount(RevenueCustomerIntelligence, {
    global: { plugins: [router], stubs: { IntelligenceDrillDown: true, IntelligenceChart: true, TerritoryMap: true, RouterLink: true } },
  })
  await flushPromises()
  return w
}
const figure = (w: VueWrapper, label: string) => {
  const dt = w.findAll('dt').find((d) => d.text().startsWith(label))
  if (!dt) throw new Error(`no figure labelled ${label}`)
  return dt.element.parentElement!.textContent!
}
async function openCustomers(w: VueWrapper) {
  const b = w.findAll('button, [role="radio"]').find((x) => x.text() === 'Customers')
  await b!.trigger('click')
  await flushPromises()
}

describe('Revenue and customers, mounted', () => {
  beforeEach(() => {
    payloads.sales = sales()
    payloads.customers = customers()
  })

  it('opens with a verdict on net sales against the 12 months before', async () => {
    const w = await mountShell()
    expect(w.text()).toContain('Net sales over the last 12 months are down 6.4% on the 12 months before.')
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('shows the headline figures with their basis', async () => {
    const w = await mountShell()
    expect(figure(w, 'Net sales')).toContain('Net of tax')
    expect(figure(w, 'Gross margin %')).toContain('22.5')
    expect(figure(w, 'Days sales outstanding')).toContain('41.2')
    expect(figure(w, 'Days sales outstanding')).toContain('Target 30 days')
    expect(figure(w, 'Days sales outstanding')).toContain('trailing 12 months')
    expect(figure(w, 'Fulfilment rate')).toContain('18 of 20 orders')
  })

  it('on Customers, the strip carries the growth basis and the at-risk count', async () => {
    const w = await mountShell()
    await openCustomers(w)
    expect(figure(w, 'Net sales growth, trailing 12 months')).toContain('vs 2024-12-13')
    expect(figure(w, 'Customers at risk')).toContain('5')
    expect(figure(w, 'Customers at risk')).toContain('High or critical churn risk')
  })

  it('shows "-" for a figure the payload does not carry, never 0', async () => {
    const s = sales()
    delete (s.summary as Json).trailing_12m
    delete (s.summary as Json).dso
    delete (s.fulfillment as Json).dso
    delete (s.fulfillment as Json).dso_basis
    payloads.sales = s
    payloads.customers = { ...customers(), summary: {} }
    const w = await mountShell()
    expect(w.text()).toContain('There is not enough history yet to compare net sales')
    expect(w.text()).not.toContain('Days sales outstanding')
    await openCustomers(w)
    for (const label of ['Net sales growth, trailing 12 months', 'Customers at risk']) {
      expect(figure(w, label), label).toContain('-')
      expect(figure(w, label), label).not.toMatch(/\b0\b/)
    }
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('says there is no revenue on a site with no invoices', async () => {
    payloads.sales = { status: 'success', base_currency: 'USD', summary: { total_revenue: 0 }, revenue_metrics: {}, margins: {}, fulfillment: {}, forecasts: {}, tab_briefs: {} }
    payloads.customers = { status: 'error', message: 'No customer data found', summary: {}, customers: [] }
    const w = await mountShell()
    expect(w.text()).toContain('No revenue in this period')
    expect(w.text()).not.toMatch(BROKEN)
  })
})
