import { mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

type Json = Record<string, unknown>
const payload = vi.hoisted(() => ({ current: null as Json | null }))
const route = vi.hoisted(() => ({ query: {} as Record<string, string> }))

vi.mock('vue-router', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  useRoute: () => ({ name: 'ProcurementIntelligence', query: route.query }),
  useRouter: () => ({ push: () => {}, replace: () => {} }),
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
vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })

import ProcurementIntelligence from './ProcurementIntelligence.vue'

const BROKEN = /NaN|undefined|\bnull\b|Infinity/
const mountPage = (tab = 'spend') => {
  route.query = tab === 'spend' ? {} : { tab }
  return mount(ProcurementIntelligence, { global: { stubs: { IntelligenceDrillDown: true, RouterLink: true, IntelligenceChart: true } } })
}

/** The big figure of one strip cell (the visible copy, not the screen-reader duplicate). */
const figure = (w: VueWrapper, label: string) => {
  const cell = w.findAll('dt').find((d) => d.text().startsWith(label))?.element.parentElement
  expect(cell, `strip cell "${label}"`).toBeTruthy()
  return cell!.querySelector('.fit-text')!.textContent!.trim()
}
/** Everything printed in one strip cell, label to basis hint. */
const cellText = (w: VueWrapper, label: string) =>
  (w.findAll('dt').find((d) => d.text().startsWith(label))?.element.parentElement?.textContent ?? '').replace(/\s+/g, ' ')

const brief = (headline: string) => ({ severity: 'medium', headline })
const month = (period: string, spend: number) => ({ period, spend })

const full = (): Json => ({
  base_currency: 'KES',
  company: 'Acme Ltd',
  generated_at: '2026-12-09 08:00:00',
  period: { start: '2025-12-10', end: '2026-12-09' },
  tab_briefs: {
    suppliers: brief('Supplier delivery is below target.'),
    analytics: brief('Six purchase orders are still open.'),
    pricing: brief('Five items cost more than their average.'),
    risks: brief('Three items depend on one supplier.'),
    forecasts: brief('Spend is trending up.'),
  },
  spend_overview: {
    total_spend: 12_500_000,
    category_total: 12_000_000,
    prior_period_growth: 8.2,
    invoice_count: 125,
    invoice_count_change: 5,
    supplier_count: 14,
    supplier_count_change: -2,
    avg_invoice_change: 3,
    monthly_trend: [month('2026-09', 4_000_000), month('2026-10', 4_200_000), month('2026-11', 4_300_000)],
    by_category: [{ category: 'Raw materials', spend: 9_000_000, pct_of_total: 75 }],
    top_suppliers: [{ supplier: 'SUP-1', supplier_name: 'Alpha Traders', spend: 6_000_000, pct_of_total: 48 }],
  },
  supplier_performance: {
    avg_lead_time: 6.4,
    avg_on_time_rate: 82.5,
    avg_score: 71.3,
    avg_quality_rate: null,
    quality_status: 'not_implemented',
    excluded_suppliers: 3,
    all_suppliers: [
      { supplier: 'SUP-1', supplier_name: 'Alpha Traders', on_time_rate: 90, quality_rate: null, avg_lead_time: 5, po_count: 8, total_value: 6_000_000, overall_score: 80 },
      { supplier: 'SUP-2', supplier_name: 'Beta Supplies', on_time_rate: null, quality_rate: null, avg_lead_time: null, po_count: 2, total_value: 500_000, overall_score: null },
    ],
  },
  purchase_analytics: {
    avg_mr_to_po_days: 2,
    avg_po_to_grn_days: 9,
    avg_grn_to_invoice_days: 3,
    po_to_grn_change: -4.5,
    total_po_count: 80,
    overdue_po_count: 4,
    pending_count: 6,
    pending_value: 900_000,
    pending_pos: [{ name: 'PO-0001', supplier: 'SUP-1', supplier_name: 'Alpha Traders', transaction_date: '2026-11-20', grand_total: 150_000, days_pending: 10, status: 'To Receive' }],
    po_status_summary: [{ status: 'Completed', count: 70, value: 9_000_000 }],
    monthly_trend: [{ period: '2026-10', po_value: 4_000_000, po_count: 30 }],
  },
  price_intelligence: {
    items_analyzed: 40,
    price_increases_count: 5,
    total_potential_savings: 250_000,
    price_variance_items: [
      { item_code: 'ITM-1', item_name: 'Steel bar', item_group: 'Raw materials', purchase_count: 6, avg_rate: 100, last_rate: 120, min_rate: 90, max_rate: 125, price_variance_pct: 20, change_vs_previous_pct: null, price_range_pct: 35, potential_savings: 5000 },
    ],
  },
  risk_analysis: {
    risk_score: 42,
    risk_components: { concentration: 20, single_source: null, overdue: 5 },
    single_source_count: 3,
    single_source_value: 450_000,
    overdue_count: 2,
    total_outstanding: 700_000,
  },
  forecasts: {
    status: 'ok',
    avg_monthly_spend: 1_000_000,
    trend_direction: 'up',
    trend_amount: 20_000,
    historical: [month('2026-09', 4_000_000), month('2026-10', 4_200_000)],
    forecasts: [{ period: '2026-12', predicted_spend: 4_400_000 }],
  },
})

/** Replace one section's keys, so a test names only the measure it wants absent. */
const withSection = (section: string, patch: Json): Json => {
  const p = full()
  p[section] = { ...(p[section] as Json), ...patch }
  return p
}

beforeEach(() => {
  payload.current = full()
})

describe('Spend overview, mounted', () => {
  it('opens with the verdict sentence built from spend and its growth', () => {
    const text = mountPage().text()
    expect(text).toMatch(/Spend of .*12\.5.*, up 8\.2.* on the prior period\./)
  })

  it('shows each headline figure with its basis', () => {
    const w = mountPage()
    expect(figure(w, 'Invoices')).toBe('125')
    expect(cellText(w, 'Invoices')).toMatch(/5\.0%\s*vs prior year/)
    expect(figure(w, 'Active suppliers')).toBe('14')
    expect(cellText(w, 'Active suppliers')).toMatch(/2\.0%\s*vs prior year/)
    expect(figure(w, 'Average invoice')).toMatch(/100,?000/)
    expect(figure(w, 'On-time delivery')).toBe('82.5%')
    expect(cellText(w, 'On-time delivery')).toContain('Target 90%')
    expect(figure(w, 'PO to receipt')).toBe('9 days')
    expect(cellText(w, 'PO to receipt')).toMatch(/4\.5%\s*vs prior year/)
  })

  it('names its sources and the date it was retrieved', () => {
    const text = mountPage().text()
    expect(text).toContain('Source: ERPNext Purchase Invoice; ERPNext Purchase Order')
    expect(text).toContain('Retrieved')
  })

  it('leaves out a figure that has nothing to compare against, never printing a zero for it', () => {
    payload.current = withSection('spend_overview', { supplier_count_change: null })
    const w = mountPage()
    expect(w.findAll('dt').some((d) => d.text().startsWith('Active suppliers'))).toBe(false)
    expect(w.text()).not.toMatch(BROKEN)
  })
})

describe('a headline the payload did not measure, mounted', () => {
  it('prints "-" with its basis instead of dropping the figure', () => {
    payload.current = withSection('spend_overview', { supplier_count: null, supplier_count_change: null })
    const w = mountPage()
    expect(figure(w, 'Active suppliers')).toBe('-')
    expect(cellText(w, 'Active suppliers')).toContain('vs prior year')
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('does the same for on-time delivery, which has no target to show without a rate', () => {
    payload.current = withSection('supplier_performance', { avg_on_time_rate: null })
    const w = mountPage()
    expect(figure(w, 'On-time delivery')).toBe('-')
    expect(cellText(w, 'On-time delivery')).not.toMatch(/Target/)
  })

  it('keeps the strip within five figures here, six at most anywhere', () => {
    const w = mountPage()
    expect(w.find('dl').element.children.length).toBeLessThanOrEqual(6)
  })
})

describe('a payload with no base currency, mounted', () => {
  it('leaves the currency clause out of every hint instead of printing "undefined"', () => {
    for (const tab of ['spend', 'suppliers', 'analytics', 'pricing', 'risks', 'forecasts']) {
      const p = full()
      delete p.base_currency
      payload.current = p
      const w = mountPage(tab)
      expect(w.text(), tab).not.toMatch(BROKEN)
      w.unmount()
    }
  })

  it('says "PO amount" without " in ..." on the analytics tab', () => {
    const p = full()
    delete p.base_currency
    payload.current = p
    const text = mountPage('analytics').text()
    expect(text).toMatch(/PO amount[.,]/)
  })
})

describe('Supplier performance, mounted', () => {
  it('shows the banner and the strip with their basis hints', () => {
    const w = mountPage('suppliers')
    expect(w.text()).toContain('Supplier delivery is below target.')
    expect(figure(w, 'Suppliers scored')).toBe('2')
    expect(cellText(w, 'Suppliers scored')).toContain('Top by spend, 2+ POs; 3 with fewer not scored')
    expect(figure(w, 'Average score')).toBe('71.3/100')
    expect(figure(w, 'Average on-time rate')).toBe('82.5%')
    expect(figure(w, 'Average lead time')).toBe('6 days')
  })

  it('shows a dash for a quality rate the site does not track, with the reason', () => {
    const w = mountPage('suppliers')
    expect(figure(w, 'Average quality rate')).toBe('-')
    expect(cellText(w, 'Average quality rate')).toContain('Not tracked on this site')
  })

  it('shows a dash, not a zero, for an unmeasured score and lead time, and for an unscored supplier row', () => {
    payload.current = withSection('supplier_performance', { avg_score: null, avg_lead_time: null, avg_on_time_rate: null })
    const w = mountPage('suppliers')
    expect(figure(w, 'Average score')).toBe('-')
    expect(figure(w, 'Average on-time rate')).toBe('-')
    expect(figure(w, 'Average lead time')).toBe('-')
    let rowEl = w.findAll('button').find((b) => b.text() === 'Beta Supplies')?.element.parentElement ?? null
    while (rowEl && !/Ksh/.test(rowEl.textContent ?? '')) rowEl = rowEl.parentElement
    expect(rowEl, 'Beta Supplies row').toBeTruthy()
    // supplier, 2 POs, amount, then on-time, quality, lead time and score all unmeasured: four dashes in a row
    expect(rowEl!.textContent).toMatch(/Beta Supplies2Ksh\s500K----$/)
    expect(w.text()).not.toMatch(BROKEN)
  })
})

describe('Purchase analytics, mounted', () => {
  it('shows the banner and the strip with their basis hints', () => {
    const w = mountPage('analytics')
    expect(w.text()).toContain('Six purchase orders are still open.')
    expect(figure(w, 'Total POs')).toBe('80')
    expect(cellText(w, 'Total POs')).toContain('Ordered in period')
    expect(figure(w, 'Overdue POs (current)')).toBe('4')
    expect(cellText(w, 'Overdue POs (current)')).toContain('Past expected date, not closed')
    expect(figure(w, 'Material request to PO')).toBe('2 days')
    expect(cellText(w, 'Material request to PO')).toContain('Average processing time')
    expect(figure(w, 'PO to goods receipt')).toBe('9 days')
  })

  it('shows a dash and says why when no material request links exist', () => {
    payload.current = withSection('purchase_analytics', { avg_mr_to_po_days: null, avg_grn_to_invoice_days: null })
    const w = mountPage('analytics')
    expect(figure(w, 'Material request to PO')).toBe('-')
    expect(cellText(w, 'Material request to PO')).toContain('No material request links')
    expect(figure(w, 'Goods receipt to invoice')).toBe('-')
    expect(w.text()).not.toMatch(BROKEN)
  })
})

describe('Purchase prices, mounted', () => {
  it('shows the banner and the strip with their basis hints', () => {
    const w = mountPage('pricing')
    expect(w.text()).toContain('Five items cost more than their average.')
    expect(figure(w, 'Items analyzed')).toBe('40')
    expect(cellText(w, 'Items analyzed')).toContain('Stock items purchased in period')
    expect(figure(w, 'Items with price increases')).toBe('5')
    expect(cellText(w, 'Items with price increases')).toContain('Last price over 5% above average')
  })

  it('shows a dash for unmeasured savings and for a change against a missing previous purchase', () => {
    payload.current = withSection('price_intelligence', { total_potential_savings: null })
    const w = mountPage('pricing')
    expect(figure(w, 'Potential savings')).toBe('-')
    const row = w.findAll('div').filter((d) => d.text().includes('Steel bar') && d.text().includes('Raw materials')).at(-1)
    expect(row, 'Steel bar row').toBeTruthy()
    // last vs average is +20.0%; last vs previous has no previous purchase, so a dash sits right after it
    expect(row!.text()).toMatch(/\+20\.0%-\S/)
    expect(w.text()).not.toMatch(BROKEN)
  })
})

describe('Risk analysis, mounted', () => {
  it('shows the banner and the strip with their basis hints', () => {
    const w = mountPage('risks')
    expect(w.text()).toContain('Three items depend on one supplier.')
    expect(figure(w, 'Risk score')).toBe('42/100')
    expect(cellText(w, 'Risk score')).toContain('Medium risk')
    expect(figure(w, 'Single-source items')).toBe('3')
    expect(cellText(w, 'Single-source items')).toContain('Only one supplier')
    expect(cellText(w, 'Single-source spend')).toContain('In period')
    expect(figure(w, 'Overdue invoices')).toBe('2')
    expect(cellText(w, 'Overdue invoices')).toContain('Past due date')
  })

  it('shows a dash, not a low risk or a zero, when the score and a component are not measured', () => {
    payload.current = withSection('risk_analysis', { risk_score: null, single_source_value: null })
    const w = mountPage('risks')
    expect(figure(w, 'Risk score')).toBe('-')
    expect(cellText(w, 'Risk score')).not.toMatch(/Low risk|Medium risk|High risk/)
    expect(figure(w, 'Single-source spend')).toBe('-')
    expect(w.text()).toContain('- / 35')
    expect(w.text()).not.toMatch(BROKEN)
  })
})

describe('Forecasts, mounted', () => {
  it('shows the banner and the strip with their basis hints', () => {
    const w = mountPage('forecasts')
    expect(w.text()).toContain('Spend is trending up.')
    expect(cellText(w, 'Average monthly spend')).toContain('Last 6 complete months')
    expect(figure(w, 'Trend direction')).toBe('Increasing')
    expect(figure(w, 'Months in fit')).toBe('2')
    expect(cellText(w, 'Months in fit')).toContain('Complete months')
  })

  it('shows a dash for an unmeasured average and trend direction', () => {
    payload.current = withSection('forecasts', { avg_monthly_spend: null, trend_direction: undefined })
    const w = mountPage('forecasts')
    expect(figure(w, 'Average monthly spend')).toBe('-')
    expect(figure(w, 'Trend direction')).toBe('-')
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('prints the server message when there is too little history', () => {
    payload.current = withSection('forecasts', { status: 'insufficient_data', message: 'Need at least 3 complete months of spend.', historical: [], forecasts: [] })
    expect(mountPage('forecasts').text()).toContain('Need at least 3 complete months of spend.')
  })
})

describe('every tab of a full payload', () => {
  it.each(['spend', 'suppliers', 'analytics', 'pricing', 'risks', 'forecasts'])('%s never prints a broken value', (tab) => {
    expect(mountPage(tab).text()).not.toMatch(BROKEN)
  })
})

describe('an empty site', () => {
  const EMPTY_TITLE = 'No purchase invoices in this period'

  it('says there are no purchase invoices for a payload with no sections', () => {
    payload.current = {}
    const w = mountPage()
    expect(w.text()).toContain(EMPTY_TITLE)
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('says so for a payload of zero spend and empty lists, with no verdict or invented figures', () => {
    payload.current = {
      base_currency: 'KES',
      spend_overview: { total_spend: 0, invoice_count: 0, supplier_count: 0, monthly_trend: [], by_category: [], top_suppliers: [] },
      supplier_performance: { all_suppliers: [] },
      purchase_analytics: { po_status_summary: [], monthly_trend: [], pending_pos: [] },
      price_intelligence: { price_variance_items: [] },
      risk_analysis: {},
      forecasts: {},
    }
    const w = mountPage()
    expect(w.text()).toContain(EMPTY_TITLE)
    expect(w.text()).not.toContain('Spend of')
    expect(w.text()).not.toMatch(BROKEN)
  })

  it.each([
    ['suppliers', 'No supplier data available'],
    ['analytics', 'No purchase order status data'],
    ['pricing', 'No price variance data available'],
    ['risks', 'No single-source items found'],
    ['forecasts', 'No forecast data available'],
  ])('%s tab says "%s" and prints dashes, not zeros', (tab, empty) => {
    payload.current = { base_currency: 'KES' }
    const w = mountPage(tab)
    expect(w.text()).toContain(empty)
    expect(w.text()).not.toMatch(BROKEN)
  })
})
