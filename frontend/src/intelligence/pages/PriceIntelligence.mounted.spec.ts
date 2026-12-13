import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

type Json = Record<string, unknown>
const payload = vi.hoisted(() => ({ current: null as Json | null }))

vi.mock('vue-router', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  useRoute: () => ({ name: 'PriceIntelligence', query: {} }),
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

import PriceIntelligence from './PriceIntelligence.vue'

const BROKEN = /NaN|undefined|\bnull\b|Infinity/
const mountPage = () => mount(PriceIntelligence, { global: { stubs: { IntelligenceDrillDown: true, RouterLink: true, IntelligenceChart: true } } })

const full = (): Json => ({
  generated_at: '2026-12-12T08:00:00',
  company: 'Acme Ltd',
  currency: 'KES',
  lookback_days: 365,
  period: { start: '2025-12-12', end: '2026-12-12' },
  margin_by_item: [
    { item_code: 'DRILL', item_name: 'Drill rod', revenue: 9000, qty: 30, avg_rate: 300, unit_cost: 350, margin_per_unit: -50, margin_pct: -16.7 },
    { item_code: 'BIT', item_name: 'Drill bit', revenue: 6000, qty: 20, avg_rate: 300, unit_cost: 200, margin_per_unit: 100, margin_pct: 33.3 },
    { item_code: 'FREIGHT', item_name: 'Freight', revenue: 1000, qty: 5, avg_rate: 200, unit_cost: null, margin_per_unit: null, margin_pct: null },
  ],
  discount_pressure: [{ item_code: 'BIT', item_name: 'Drill bit', revenue: 6000, qty: 20, list_value: 6600, line_count: 4, discount_value: 600 }],
  discount_total: 600,
  floor_breaches: { status: 'available', rows: [] },
  approval_queue: { status: 'available', rows: [] },
  summary: {
    revenue: 16000,
    margin_pct: 8.5,
    items_costed: 2,
    prior: { revenue: 12000, margin_pct: 6.5, discount_total: 500 },
  },
})

describe('Price intelligence, mounted', () => {
  beforeEach(() => {
    payload.current = full()
  })

  it('opens with a verdict that counts the items sold below cost', () => {
    const text = mountPage().text()
    expect(text).toContain('1 of the 2 items with an invoiced cost sold below cost')
    expect(text).not.toMatch(BROKEN)
  })

  it('shows the three headline figures, each with its basis', () => {
    const text = mountPage().text()
    for (const label of ['Discount given', 'Invoiced revenue', 'Realised margin']) expect(text).toContain(label)
    expect(text).toContain('Against list price')
    expect(text).toContain('2 items with an invoiced cost')
    expect(text).toContain('vs prior year')
  })

  it('says an item with no invoiced cost has no margin, and keeps it out of the margin table', () => {
    const text = mountPage().text()
    expect(text).toContain('1 item has no invoiced cost')
    expect(text).toContain('No margin computed')
    expect(text).not.toMatch(BROKEN)
  })

  it('shows "-" with its basis for a headline the server did not measure, never 0', () => {
    const p = full()
    ;(p.summary as Json).margin_pct = null
    p.discount_pressure = [{ item_code: 'BIT', item_name: 'Drill bit', revenue: 6000, discount_value: 600 }]
    payload.current = p
    const w = mountPage()
    const dt = w.findAll('dt').find((d) => d.text().startsWith('Realised margin'))!
    const cell = dt.element.parentElement!.textContent!
    expect(cell).toContain('-')
    expect(cell).toContain('2 items with an invoiced cost')
    expect(cell).toContain('vs prior year')
    expect(cell).not.toMatch(/\b0(\.0)?%/)
    const row = w.find('[aria-label="Discount by item"]').text()
    expect(row).toContain('Drill bit')
    expect(row.match(/-/g)!.length).toBeGreaterThanOrEqual(3) // list value, lines and share of list value are absent
    expect(w.text()).not.toMatch(BROKEN)
  })

  it('reads "top N of M" only when the server sent the true total of a cut list', () => {
    expect(mountPage().text()).not.toMatch(/top \d+ of \d+ items/)
    const p = full()
    p.margin_by_item_total = 140
    p.discount_pressure_total = 52
    payload.current = p
    const text = mountPage().text()
    expect(text).toContain('top 3 of 140 items by revenue')
    expect(text).toContain('1 of 52 largest items')
  })

  it('says so on a site with no invoiced sales', () => {
    payload.current = { currency: 'KES', lookback_days: 365, margin_by_item: [], discount_pressure: [], floor_breaches: { status: 'unavailable', rows: [] }, approval_queue: { status: 'unavailable', rows: [] } }
    const text = mountPage().text()
    expect(text).toContain('No item sales to compare against cost')
    expect(text).toContain('No invoiced sales in this window.')
    expect(text).toContain('Quotation floors are not tracked on this site')
    expect(text).not.toMatch(BROKEN)
  })
})
