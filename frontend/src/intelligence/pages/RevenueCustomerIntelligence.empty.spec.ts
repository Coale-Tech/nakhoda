import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })

/** What the endpoints answer on a site with no invoices (the real zero shapes in customer.py and geography.py). */
const EMPTY_ANSWERS: Record<string, unknown> = {
  customer_scorecard: { customers: [], total_months: 1 },
  geography_breakdown: { dimension: 'territory', rows: [], totals: { revenue: 0, gross_profit: 0, margin_pct: 0, customers: 0, transactions: 0 } },
  geography_options: { territories: [], item_groups: [], sales_persons: [] },
  source_attributed_sales: [],
  purchase_patterns: { status: 'success', message: 'No transaction data', patterns: null },
}

const payloads = vi.hoisted(() => ({ sales: null as Record<string, unknown> | null, customers: null as Record<string, unknown> | null }))

vi.mock('../helpers/api', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  apiCall: vi.fn(async (method: string) => ({ ...EMPTY_ANSWERS }[method.split('.').pop() as string] ?? {})),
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
import RevenueSections from './RevenueSections.vue'
import CustomerSections from './CustomerSections.vue'

const BAD_TEXT = /\bNaN\b|undefined|\bnull\b|Infinity/
const NO_ERROR = /went wrong|failed to load|could not load|unable to load|Retry/i

/** The sales payload of a site with no invoices: each `calculate_*` and `analyze_*` in sales_intelligence.py on zero rows. */
const EMPTY_SALES = {
  status: 'success',
  analysis_date: '2026-12-12T09:30:00',
  base_currency: 'USD',
  revenue_basis: 'net_of_tax',
  date_filter: '12m',
  summary: { total_revenue: 0, total_transactions: 0, avg_order_value: 0, unique_customers: 0, customers_active_label: 'Customers invoiced in the window', cash_ratio: 0, credit_ratio: 0, mom_growth: null, mom_growth_full: null, yoy_growth: null, yoy_growth_full: null, mom_basis: null, yoy_basis: null, trailing_12m: null, revenue_growth: null, overall_margin: 0, fulfillment_rate: 0, dso: 0, total_sales_reps: 0 },
  revenue_growth: null,
  verdict_headline: 'Revenue $0.',
  revenue_metrics: { total_revenue: 0, total_transactions: 0, avg_order_value: 0, avg_days_between_orders: 0, unique_customers: 0, daily_sales: [], weekly_sales: [], monthly_sales: [] },
  payment_mix: { cash_ratio: 0, credit_ratio: 0, cash_total: 0, credit_total: 0, returns_total: 0, today_cash_pct: 0, today_total: 0, daily_mix: [] },
  sales_reps: { reps: [], top_performer: null, total_reps: 0, total_team_revenue: 0, total_revenue: 0, revenue_basis: 'Net of credit notes: reps + unattributed = the Revenue total', unattributed_revenue: 0, unattributed_revenue_pct: 0, unattributed_gross_profit: 0 },
  comparisons: { monthly_trend: [] },
  dimensions: { by_product_group: [], by_customer_segment: [], by_territory: [], total_revenue: 0 },
  margins: { overall_margin: 0, total_revenue: 0, total_profit: 0, by_product_group: [], top_margin_items: [], low_margin_items: [], margin_trend: [], uncosted_items_excluded: 0, uncosted_revenue: 0 },
  fulfillment: { fulfillment_rate: 0, backlog_value: 0, dso: 0, by_status: [], total_orders: 0, fulfilled: 0, partial: 0, pending: 0, total_receivables: 0, avg_daily_sales: 0, dso_basis: 'No billing in the selected window', receivables_basis: 'Open invoices today, base currency, credit notes excluded' },
  forecasts: { sales_forecast: { forecast: [], forecast_summary: {}, method: 'linear_trend', metrics: {}, data_range: {} }, demand_forecast: { summary: { total_items_analyzed: 0, reorder_now_count: 0, monitor_count: 0, adequate_count: 0 }, reorder_alerts: [], total_items: 0 } },
  // What tab_briefs/revenue.py returns for the payload above: only two tabs get a brief.
  tab_briefs: {
    'rev-payment': { severity: 'low', headline: 'Receivables are $0: DSO 0.0 days is within the 30-day target. Credit is 0.0% of revenue and carries all of that receivable balance.', details: [{ label: 'Mix', text: 'Cash sales $0 (0.0%), credit sales $0 (0.0%).' }], actions: [] },
    'rev-margins': { severity: 'none', headline: 'Blended margin is 0.0%.' },
  },
}
/** customer.py returns this when the customer query finds no rows. */
const EMPTY_CUSTOMERS = {
  status: 'error', message: 'No customer data found', summary: {}, customers: [], geographic_analysis: {}, base_currency: 'USD', revenue_basis: 'net_of_tax', pareto_analysis: {}, cohort_analysis: {}, next_best_actions: [], next_best_actions_total: 0, at_risk_customers: [], top_customers: [],
}

type Kind = 'rev' | 'cust'
const REV_TABS = ['rev-overview', 'rev-payment', 'rev-reps', 'rev-margins', 'rev-forecasts', 'rev-sources']
const CUST_TABS = ['cust-overview', 'cust-list', 'cust-geography', 'cust-cohorts', 'cust-patterns', 'cust-rankings', 'cust-actions']

/** What each tab says in place of data. */
const WHY: Record<string, RegExp> = {
  'rev-overview': /No revenue in this period/,
  'rev-payment': /No daily data available/,
  'rev-reps': /no sales reps to rank/,
  'rev-margins': /No margin history available/,
  'rev-forecasts': /No forecast available yet/,
  'rev-sources': /nothing to attribute/,
  'cust-overview': /No Pareto data available/,
  'cust-list': /0 of 0 customers/,
  'cust-geography': /nothing to break down/,
  'cust-cohorts': /no cohorts to track/,
  'cust-patterns': /no weekday or seasonal patterns to show/,
  'cust-rankings': /No customers match these filters/,
  'cust-actions': /No action items match the current filters/,
}

/** Tabs load their own data when selected, so mount on no tab and then select one, as the shell does. */
async function show(kind: Kind, tab: string, data: Record<string, unknown>) {
  const wrapper = mount(kind === 'rev' ? RevenueSections : CustomerSections, {
    props: { data, activeTab: 'none', dateFilter: '12m', currency: 'USD', drillDownEndpoint: 'x' },
    global: { stubs: { IntelligenceChart: true, TerritoryMap: true, RouterLink: true } },
  })
  await wrapper.setProps({ activeTab: tab })
  await flushPromises()
  return wrapper
}

const SHAPES: [string, Kind, string[], Record<string, unknown>][] = [
  ['an empty sales payload', 'rev', REV_TABS, EMPTY_SALES],
  ['a bare sales payload', 'rev', REV_TABS, {}],
  ['an empty customer payload', 'cust', CUST_TABS, EMPTY_CUSTOMERS],
  ['a bare customer payload', 'cust', CUST_TABS, {}],
]

describe('X17: an empty site renders every tab and says why', () => {
  for (const [name, kind, tabs, data] of SHAPES) {
    for (const tab of tabs) {
      it(`${name}: ${tab} renders without a broken value and says why`, async () => {
        const wrapper = await show(kind, tab, data)
        const text = wrapper.text()
        expect(text.length).toBeGreaterThan(0)
        expect(text).not.toMatch(BAD_TEXT)
        expect(text).not.toMatch(NO_ERROR)
        expect(text).toMatch(WHY[tab])
        wrapper.unmount()
      })
    }
  }
})

const figure = (wrapper: VueWrapper, label: string) => {
  const dt = wrapper.findAll('dt').find((d) => d.text() === label)
  if (!dt) throw new Error(`no figure labelled ${label}`)
  return dt.element.parentElement!.textContent!
}

describe('X4: a margin over no revenue is a dash, not 0.0%', () => {
  it('the reps tab', async () => {
    const wrapper = await show('rev', 'rev-reps', EMPTY_SALES)
    expect(figure(wrapper, 'Blended gross margin %')).toMatch(/-/)
    expect(figure(wrapper, 'Blended gross margin %')).not.toMatch(/0\.0%/)
    expect(wrapper.text()).not.toContain('below 80% of the blended')
    wrapper.unmount()
  })

  it('the margins tab', async () => {
    const wrapper = await show('rev', 'rev-margins', EMPTY_SALES)
    expect(figure(wrapper, 'Blended gross margin %')).not.toMatch(/0\.0%/)
    expect(figure(wrapper, 'Peak month')).toMatch(/-/)
    expect(figure(wrapper, 'Top group gross margin %')).toMatch(/-/)
    wrapper.unmount()
  })

  it('a sales payload with no summary shows dashes for every unmeasured revenue figure', async () => {
    const wrapper = await show('rev', 'rev-payment', {})
    for (const label of ['Cash sales', 'Credit sales', 'DSO', 'Receivables outstanding']) expect(figure(wrapper, label), label).toMatch(/-/)
    wrapper.unmount()
  })

  it('a customer payload with no summary shows dashes for the portfolio figures', async () => {
    const wrapper = await show('cust', 'cust-list', EMPTY_CUSTOMERS)
    for (const label of ['Portfolio CLV', 'Quote conversion']) expect(figure(wrapper, label), label).toMatch(/-/)
    wrapper.unmount()
  })
})

describe('X2: a tab shows the server brief when it has one and an explicit message when it has none', () => {
  it('rev-payment and rev-margins print the headline the server built', async () => {
    const brief = EMPTY_SALES.tab_briefs
    for (const tab of ['rev-payment', 'rev-margins'] as const) {
      const wrapper = await show('rev', tab, EMPTY_SALES)
      expect(wrapper.text(), tab).toContain(brief[tab].headline)
      wrapper.unmount()
    }
  })

  it('a tab without a brief has no banner and no stray severity word, only its empty message', async () => {
    const wrapper = await show('rev', 'rev-reps', EMPTY_SALES)
    expect(wrapper.text()).not.toMatch(/\b(Critical|High|Medium|Low)\b/)
    expect(wrapper.text()).toMatch(WHY['rev-reps'])
    wrapper.unmount()
  })
})

describe('X17 and X3 on the shell: both groups render on an empty site', () => {
  async function mountShell() {
    payloads.sales = EMPTY_SALES
    payloads.customers = EMPTY_CUSTOMERS
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', name: 'RevenueCustomerIntelligence', component: { template: '<div />' } }],
    })
    await router.push('/')
    await router.isReady()
    const wrapper = mount(RevenueCustomerIntelligence, {
      global: { plugins: [router], stubs: { IntelligenceDrillDown: true, IntelligenceChart: true, TerritoryMap: true, RouterLink: true } },
    })
    await flushPromises()
    return wrapper
  }

  it('opens on Revenue overview and says there is no revenue', async () => {
    const wrapper = await mountShell()
    expect(wrapper.text()).toContain('No revenue in this period')
    expect(wrapper.text()).not.toMatch(BAD_TEXT)
    wrapper.unmount()
  })

  it('switching to Customers shows the customer overview with a strip of at most six figures, none of them 0 or NaN for an unmeasured value', async () => {
    const wrapper = await mountShell()
    const customers = wrapper.findAll('button, [role="radio"]').find((b) => b.text() === 'Customers')
    expect(customers).toBeTruthy()
    await customers!.trigger('click')
    await flushPromises()
    const text = wrapper.text()
    expect(text).toMatch(WHY['cust-overview'])
    expect(text).not.toMatch(BAD_TEXT)
    const strip = wrapper.find('dl.grid-cols-2')
    expect(strip.exists()).toBe(true)
    expect(strip.element.children.length).toBeLessThanOrEqual(6)
    expect(figure(wrapper, 'Gross margin %')).toMatch(/-/)
    expect(figure(wrapper, 'Gross margin %')).not.toMatch(/0\.0%/)
    expect(figure(wrapper, 'Net sales growth, trailing 12 months')).toMatch(/-/)
    wrapper.unmount()
  })
})
