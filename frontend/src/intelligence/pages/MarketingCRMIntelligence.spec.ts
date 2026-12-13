import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  LOW_CONVERSION_PCT,
  MIN_RATE_LEADS,
  OWNER_GAP_PP,
  conversionRate,
  isLowConversion,
  lowSample,
  monthSeries,
  ownerGap,
  recentMonths,
  shiftMonth,
} from './marketingLogic'
import { capRows, rankingHint } from '../components/financial/ranking'

// jsdom has no ResizeObserver; ScrollX (the wide-table wrapper) needs one to mount.
vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })

const payload = vi.hoisted(() => ({ current: null as Record<string, unknown> | null }))

vi.mock('vue-router', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  useRoute: () => ({ name: 'MarketingCRMIntelligence', query: {} }),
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

import MarketingCRMIntelligence from './MarketingCRMIntelligence.vue'
import LeadWinProbability from '../components/LeadWinProbability.vue'

// A full page mount compiles the whole page and is slow when the machine is busy.
vi.setConfig({ testTimeout: 20000 })

const mount_ = (component: object) =>
  mount(component, { global: { stubs: { IntelligenceDrillDown: true, RouterLink: true, IntelligenceChart: true } } })

const territories = (n: number) =>
  Array.from({ length: n }, (_, i) => ({ territory: `Territory ${i + 1}`, leads: 100 - i, converted: 10 }))

const POPULATED = {
  period: 'TTM',
  currency: 'INR',
  generated_at: '2026-12-12T10:00:00',
  data_freshness: { latest_activity: '2026-12-10 10:00:00', days_stale: 2 },
  kpis: {
    total_leads: 3763,
    new_leads: 611,
    period_label: '2025-12-12..2026-12-12',
    period_conversion_rate: 12.4,
    won_value: 7374669.69,
    period_won_count: 212,
    expired_value: 37090483.27,
    win_rate_by_value: 10.8,
  },
  kpi_deltas: { new_leads: -72.6, conversion_rate: 2.8, won_value: -26, win_rate_by_value: 8 },
  kpi_delta_units: { new_leads: '%', conversion_rate: 'pp', won_value: '%', win_rate_by_value: 'pp' },
  period_start: '2025-12-12',
  period_end: '2026-12-12',
  funnel: [
    { label: 'Leads', count: 611, value: null, conversion_from_prev: null },
    { label: 'Reached Opportunity', count: 589, value: null, conversion_from_prev: 96.4 },
    { label: 'Quoted', count: 440, value: 117755496.49, conversion_from_prev: 74.7 },
    { label: 'Ordered', count: 76, value: 7374669.69, conversion_from_prev: 17.3 },
  ],
  source_performance: [
    { source: 'IndiaMart', leads: 305, converted: 38, quotations: 360, quoted_value: 49173518.87, won_value: 1447958, conversion_rate: 12.5, value_per_lead: 4747.4 },
  ],
  lead_trend: [
    { month: '2026-07', leads: 40, converted: 4 },
    { month: '2026-09', leads: 20, converted: 2 },
  ],
  territory_performance: territories(12),
  owner_performance: [{ owner: 'Asha Rao', owner_id: 'a@x.com', leads: 484, converted: 59, conversion_rate: 12.2 }],
  alerts: [],
  tab_briefs: {},
}

const EMPTY_SITE = {
  period: 'TTM',
  currency: 'INR',
  kpis: { total_leads: 0, new_leads: 0, period_label: '2025-12-12..2026-12-12', period_conversion_rate: null, won_value: 0, expired_value: 0, win_rate_by_value: 0 },
  funnel: [],
  source_performance: [],
  lead_trend: [],
  territory_performance: [],
  owner_performance: [],
  alerts: [],
  tab_briefs: {},
}

describe('M5: a month with no leads is zero, not a gap', () => {
  const rows = [
    { month: '2026-01', leads: 10, converted: 1 },
    { month: '2026-03', leads: 30, converted: 3 },
  ]

  it('fills the quiet month with zero in the chart series', () => {
    expect(monthSeries(rows).map((r) => [r.month, r.leads])).toEqual([['2026-01', 10], ['2026-02', 0], ['2026-03', 30]])
  })

  it('shows the quiet month in the recent-months table, with its change on the month before', () => {
    const table = recentMonths(rows)
    expect(table.map((r) => [r.month, r.leads, r.mom])).toEqual([
      ['2026-01', 10, null],
      ['2026-02', 0, -100],
      ['2026-03', 30, null],
    ])
  })

  it('has no month-on-month change on a zero base, and no conversion rate on zero leads (never 0 or Infinity)', () => {
    const [, quiet, after] = recentMonths(rows)
    expect(quiet.rate).toBeNull()
    expect(after.mom).toBeNull()
  })

  it('crosses a year end and keeps the prior-year month beside it', () => {
    expect(shiftMonth('2026-01', -1)).toBe('2025-12')
    expect(shiftMonth('2025-12', 1)).toBe('2026-01')
    const year = [{ month: '2025-01', leads: 5, converted: 0 }, { month: '2026-01', leads: 7, converted: 0 }]
    expect(monthSeries(year).at(-1)).toMatchObject({ month: '2026-01', py: 5 })
  })

  it('returns nothing for no data', () => {
    expect(monthSeries([])).toEqual([])
    expect(recentMonths([])).toEqual([])
  })
})

describe('X4 and X8: rates and rankings', () => {
  it('a rate on no leads is null, not zero', () => {
    expect(conversionRate({ leads: 0, converted: 0 })).toBeNull()
    expect(conversionRate({ leads: 200, converted: 50 })).toBe(25)
  })

  it('a rate on fewer than the floor carries no verdict and no owner gap', () => {
    expect(lowSample(MIN_RATE_LEADS - 1)).toBe(true)
    expect(lowSample(MIN_RATE_LEADS)).toBe(false)
    expect(isLowConversion(1, MIN_RATE_LEADS - 1)).toBe(false)
    expect(isLowConversion(LOW_CONVERSION_PCT - 0.1, MIN_RATE_LEADS)).toBe(true)
    expect(isLowConversion(LOW_CONVERSION_PCT, MIN_RATE_LEADS)).toBe(false)
    expect(ownerGap({ leads: MIN_RATE_LEADS - 1, conversion_rate: 40 }, 12)).toBeNull()
    expect(ownerGap({ leads: 100, conversion_rate: 20 }, null)).toBeNull()
    expect(ownerGap({ leads: 100, conversion_rate: 20 }, 12)).toBe(8)
    expect(OWNER_GAP_PP).toBe(2)
  })

  it('a ranking shows ten rows and says "top 10 of 12" until expanded', () => {
    const rows = territories(12)
    expect(capRows(rows, false, 10)).toHaveLength(10)
    expect(capRows(rows, true, 10)).toHaveLength(12)
    expect(rankingHint('Base', 12, 10, false)).toBe('Base; top 10 of 12')
    expect(rankingHint('Base', 12, 10, true)).toBe('Base')
    expect(rankingHint('Base', 8, 10, false)).toBe('Base')
  })
})

describe('the page', () => {
  beforeEach(() => {
    payload.current = POPULATED
  })

  it('caps the territory ranking and offers the rest (X8)', () => {
    const w = mount_(MarketingCRMIntelligence)
    expect(w.text()).toContain('top 10 of 12')
    expect(w.text()).toContain('Show all 12')
    expect(w.findAll('[title^="Territory "]')).toHaveLength(10)
  })

  it('states the basis of each delta in the headline strip (X5)', () => {
    const text = mount_(MarketingCRMIntelligence).text()
    // TTM compares with the same months a year earlier, and says so under every figure.
    expect(text.match(/vs prior year/g)?.length).toBeGreaterThanOrEqual(4)
  })

  it('names its period and source (X10)', () => {
    const text = mount_(MarketingCRMIntelligence).text()
    expect(text).toContain('2025-12-12..2026-12-12')
    expect(text).toMatch(/Source: Lead; Quotation/)
  })

  it('lists the lead owner by full name, never by the user id', () => {
    const w = mount_(MarketingCRMIntelligence)
    expect(w.findAll('[title="Asha Rao"]')).toHaveLength(1)
    expect(w.text()).toContain('Asha Rao, n = 484')
    expect(w.text()).not.toContain('a@x.com')
  })

  it('never prints a broken value (X4)', async () => {
    const w = mount_(MarketingCRMIntelligence)
    await nextTick()
    expect(w.text()).not.toMatch(/NaN|undefined|\bnull\b|Infinity/)
  })
})

describe('X17: an empty site renders', () => {
  it('shows no broken value and no zero conversion rate', async () => {
    payload.current = EMPTY_SITE
    const w = mount_(MarketingCRMIntelligence)
    await nextTick()
    expect(w.text()).not.toMatch(/NaN|undefined|\bnull\b|Infinity/)
    expect(w.text()).not.toMatch(/\b0(\.0)?\s?%/)
  })
})

describe('M6: win probability says what it is and when it cannot', () => {
  it('says "Not enough history" below the minimum sample, with the counts', () => {
    payload.current = {
      status: 'insufficient_data',
      message: 'Not enough history to score: needs at least 50 won and 50 lost leads; this site has 12 won and 3 lost.',
    }
    const text = mount_(LeadWinProbability).text()
    expect(text).toContain('Not enough history')
    expect(text).toContain('12 won and 3 lost')
  })

  it('states the sample size it learned from and marks a small source grey', () => {
    payload.current = {
      status: 'success',
      generated_at: '2026-12-12T10:00:00',
      conversion_rate: 12.4,
      training: { won: 80, lost: 220, closed_total: 300, open_scored: 12, months_back: 24 },
      by_source: [
        { source: 'IndiaMart', closed: 200, won: 40, win_rate: 20 },
        { source: 'Referral', closed: 8, won: 4, win_rate: 50 },
      ],
      top_open_leads: [],
      brief: { severity: 'low', headline: 'Win probability is a weighted rule score on 300 closed leads, not a trained model.' },
    }
    const w = mount_(LeadWinProbability)
    expect(w.text()).toContain('Closed leads learned from')
    expect(w.text()).toContain('300')
    expect(w.text()).toContain('not a trained model')
    expect(w.html()).toContain('n = 8, below 50 closed leads: indicative')
    expect(w.html()).not.toContain('n = 200')
  })
})
